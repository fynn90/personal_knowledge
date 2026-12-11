"""Agent 相似文档检测：一次结构化 LLM 分类调用。

只发送主标题、目录与摘要片段，不发送全文；通过协议客户端调用 LLM，
调用失败或返回不可解析时降级放行，不阻塞导入流程。
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence

from klg_agent.core.limits import SIMILARITY_MAX_MATCHES
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import (
    SimilarityDocument,
    SimilarityMatch,
    SimilarityResult,
)
from klg_agent.ports.model_clients import ChatClient, ModelClientFactory

logger = logging.getLogger(__name__)

_FAILURE_NOTE = "相似文档检查未完成，已按内容指纹查重结果继续导入。"
_FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
# 需要返回一条结构化 JSON，给足输出空间；Anthropic 等协议要求必须传。
_SIMILARITY_MAX_TOKENS = 512

_SYSTEM_PROMPT = (
    "你是个人知识库的重复文档检测助手。判断新文档是否与候选文档高度相似，"
    "可能属于同一份内容的重复导入。判断依据仅限主标题、目录和内容摘要片段。"
    "只使用候选列表中出现的 document_id，不得编造。"
    "只输出严格 JSON，格式为："
    '{"matches":[{"document_id":"...","reason":"一句中文说明","confidence":"high|medium"}]}。'
    "没有相似文档时输出 {\"matches\":[]}。"
)


class ProtocolSimilarityChecker:
    """基于协议客户端的相似检测器。"""

    def __init__(self, config: ServiceConfig, factory: ModelClientFactory) -> None:
        """绑定 LLM 配置与客户端工厂。

        Args:
            config: LLM 服务配置快照。
            factory: 按协议创建客户端的工厂。
        """
        self._config = config
        self._factory = factory

    async def check(
        self,
        new_document: SimilarityDocument,
        candidates: Sequence[SimilarityDocument],
    ) -> SimilarityResult:
        """比较新文档与候选文档。

        Args:
            new_document: 本次文档的标题、目录与摘要。
            candidates: 已完成文档候选，最多由服务层限制数量。

        Returns:
            SimilarityResult: 命中的相似文档；失败时状态为 failed 并附说明。
        """
        if not candidates:
            return SimilarityResult(matches=[], status="completed")
        client: ChatClient | None = None
        try:
            client = self._factory.chat(self._config)
            result = await client.complete(
                [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": _build_payload(new_document, candidates),
                    },
                ],
                max_tokens=_SIMILARITY_MAX_TOKENS,
            )
            if not result.text:
                raise ValueError("LLM 响应内容为空")
            matches = _parse_matches(result.text, {item.id for item in candidates})
            return SimilarityResult(matches=matches, status="completed")
        except Exception as exc:  # noqa: BLE001 - 相似检测失败必须降级
            logger.warning("相似文档检测失败：%s", exc.__class__.__name__)
            return SimilarityResult(matches=[], status="failed", note=_FAILURE_NOTE)
        finally:
            if client is not None:
                await _close(client)


class ProtocolSimilarityCheckerFactory:
    """按 LLM 配置创建相似检测器。"""

    def __init__(self, model_client_factory: ModelClientFactory) -> None:
        """绑定协议客户端工厂。

        Args:
            model_client_factory: 与导入、连通测试共用的工厂。
        """
        self._model_client_factory = model_client_factory

    def create(self, config: ServiceConfig) -> ProtocolSimilarityChecker:
        """创建检测器。"""
        return ProtocolSimilarityChecker(config, self._model_client_factory)


async def _close(client: ChatClient) -> None:
    """尽力关闭客户端，失败不影响降级结果。"""
    try:
        await client.close()
    except Exception:  # noqa: BLE001 - 释放资源失败不应覆盖业务结果
        logger.debug("关闭 LLM 客户端失败", exc_info=True)


def _build_payload(
    new_document: SimilarityDocument,
    candidates: Sequence[SimilarityDocument],
) -> str:
    """构造只包含标题、目录与摘要的请求 JSON。"""
    payload = {
        "new_document": {
            "name": new_document.name,
            "page_count": new_document.page_count,
            "outline": new_document.outline,
            "excerpt": new_document.excerpt,
        },
        "candidates": [
            {
                "document_id": item.id,
                "name": item.name,
                "page_count": item.page_count,
                "excerpt": item.excerpt,
            }
            for item in candidates
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


def _parse_matches(content: str, valid_ids: set[str]) -> list[SimilarityMatch]:
    """解析严格 JSON，过滤无效 ID 并按置信度取前 N 个。"""
    cleaned = _FENCE_PATTERN.sub("", content.strip()).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("LLM 响应不是 JSON 对象")
    raw = json.loads(cleaned[start : end + 1])
    items = raw.get("matches") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise ValueError("LLM 响应缺少 matches")

    matches: list[SimilarityMatch] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        document_id = item.get("document_id")
        if not isinstance(document_id, str) or document_id not in valid_ids:
            continue
        if document_id in seen:
            continue
        seen.add(document_id)
        matches.append(
            SimilarityMatch(
                document_id=document_id,
                reason=str(item.get("reason") or "主标题、目录与内容摘要高度相似"),
                confidence=str(item.get("confidence") or "medium"),
            )
        )

    # high 优先，其次保持模型输出顺序；最多返回 3 条。
    matches.sort(key=lambda item: 0 if item.confidence == "high" else 1)
    return matches[:SIMILARITY_MAX_MATCHES]
