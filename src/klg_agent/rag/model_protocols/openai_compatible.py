"""OpenAI 兼容协议实现：Embedding 与 Chat Completions。

使用官方 SDK；测试要求不自动重试（``max_retries=0``）。维度参数只在
模型支持时发送，被服务商 400 拒绝时降级一次。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import openai
from openai import AsyncOpenAI

from klg_agent.core.limits import CONNECTIVITY_SDK_TIMEOUT_SECONDS
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.ports.model_clients import ChatResult
from klg_agent.rag.model_protocols.base import (
    BaseProtocolClient,
    close_quietly,
    join_content_parts,
    map_openai_error,
)


class OpenAICompatibleClient(BaseProtocolClient):
    """使用 OpenAI SDK 调用兼容接口。"""

    # 仅 text-embedding-3-* 支持 dimensions 参数。
    _send_dimensions_for_all_models = False

    def __init__(
        self,
        config: ServiceConfig,
        client: Any | None = None,
    ) -> None:
        """创建或复用 SDK 客户端。

        Args:
            config: 服务连接参数快照。
            client: 测试可注入的 SDK 替身；为空时按配置创建。
        """
        super().__init__(config)
        self._client = client or self._create_client()

    def _create_client(self) -> Any:
        """按配置创建 OpenAI 兼容客户端。"""
        return AsyncOpenAI(
            base_url=self._config.base_url,
            api_key=self._config.api_key,
            timeout=CONNECTIVITY_SDK_TIMEOUT_SECONDS,
            max_retries=0,
        )

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """批量向量化；返回顺序与输入一致。"""
        self._require_embedding()
        if not texts:
            return []
        dimension = self._config.dimension
        use_dimensions = bool(dimension) and (
            self._send_dimensions_for_all_models
            or self._config.model.startswith("text-embedding-3-")
        )
        kwargs: dict[str, Any] = {
            "model": self._config.model,
            "input": list(texts),
        }
        if use_dimensions:
            kwargs["dimensions"] = dimension
        try:
            response = await self._client.embeddings.create(**kwargs)
        except openai.BadRequestError as exc:
            if not use_dimensions or not _mentions_dimension(exc):
                raise map_openai_error(exc) from exc
            # 维度参数被拒绝时去掉参数重试一次，读取模型默认维度。
            try:
                response = await self._client.embeddings.create(
                    model=self._config.model, input=list(texts)
                )
            except Exception as retry_exc:  # noqa: BLE001 - 统一映射 SDK 异常
                raise map_openai_error(retry_exc) from retry_exc
        except Exception as exc:  # noqa: BLE001 - 统一映射 SDK 异常
            raise map_openai_error(exc) from exc
        return _parse_embeddings(response, len(texts))

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """执行一次对话补全；不发送 temperature / max_tokens。"""
        self._require_chat()
        try:
            response = await self._client.chat.completions.create(
                model=self._config.model,
                messages=[dict(message) for message in messages],
            )
        except Exception as exc:  # noqa: BLE001 - 统一映射 SDK 异常
            raise map_openai_error(exc) from exc

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        message = getattr(choices[0], "message", None)
        if message is None or not hasattr(message, "role") or not hasattr(message, "content"):
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        content = getattr(message, "content", None)
        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            text = join_content_parts(content).strip()
        elif content is None:
            text = ""
        else:
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        return ChatResult(text=text, empty=not text)

    async def close(self) -> None:
        """关闭 SDK 客户端。"""
        await close_quietly(self._client)


def _mentions_dimension(exc: Exception) -> bool:
    """判断 400 错误是否与维度参数有关。"""
    message = (getattr(exc, "message", None) or str(exc)).lower()
    return "dimension" in message


def _parse_embeddings(response: Any, expected: int) -> list[list[float]]:
    """按 index 排序并校验数量与向量结构。

    Raises:
        ModelCallError: 数量不一致或向量结构异常。
    """
    data = getattr(response, "data", None) or []
    try:
        ordered = sorted(data, key=lambda item: getattr(item, "index", 0))
    except TypeError as exc:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE) from exc
    if len(ordered) != expected:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    vectors: list[list[float]] = []
    for item in ordered:
        embedding = getattr(item, "embedding", None)
        if not isinstance(embedding, (list, tuple)):
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        vectors.append(list(embedding))
    return vectors
