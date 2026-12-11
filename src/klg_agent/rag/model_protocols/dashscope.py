"""阿里云百炼原生协议实现。

与 OpenAI 兼容模式不同：请求路径位于 ``/api/v1/services/...``，维度参数
使用 ``parameters.dimension``，响应结构为 ``output.*``。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.ports.model_clients import ChatResult
from klg_agent.rag.model_protocols.base import (
    NativeProtocolClient,
    extract_error,
)

_EMBEDDING_PATH = "/services/embeddings/text-embedding/text-embedding"
_CHAT_PATH = "/services/aigc/text-generation/generation"


class DashScopeNativeClient(NativeProtocolClient):
    """百炼原生 Embedding 与对话客户端。"""

    def __init__(
        self,
        config: ServiceConfig,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """创建客户端。

        Args:
            config: 服务连接参数快照。
            transport: 测试可注入的传输层。
        """
        super().__init__(config, transport)

    def _headers(self) -> dict[str, str]:
        """百炼使用 Bearer 鉴权。"""
        return {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
        }

    def _api_base(self) -> str:
        """返回以 ``/api/v1`` 结尾的 Base URL。

        Raises:
            ModelCallError: Base URL 不包含原生协议前缀。
        """
        base = self._base_url()
        if not base.endswith("/api/v1"):
            raise ModelCallError(
                ModelFailureCategory.PATH_OR_ROUTE,
                "百炼原生 Base URL 需以 /api/v1 结尾",
            )
        return base

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """调用原生 Embedding 接口。"""
        self._require_embedding()
        if not texts:
            return []
        url = self._api_base() + _EMBEDDING_PATH
        body: dict[str, Any] = {
            "model": self._config.model,
            "input": {"texts": list(texts)},
        }
        dimension = self._config.dimension
        if dimension is not None:
            body["parameters"] = {"dimension": dimension}

        status, payload, text = await self._request("POST", url, body)
        if status == 400 and dimension is not None:
            message, _ = extract_error(payload, text)
            if "dimension" in message.lower():
                # 服务商拒绝维度参数时去掉参数重试一次，读取默认维度。
                body.pop("parameters", None)
                status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_embeddings(payload, len(texts))

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """调用原生对话接口；结果格式固定为 message。"""
        self._require_chat()
        url = self._api_base() + _CHAT_PATH
        body = {
            "model": self._config.model,
            "input": {"messages": [dict(message) for message in messages]},
            "parameters": {"result_format": "message"},
        }
        status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_chat(payload)


def _parse_embeddings(payload: Any, expected: int) -> list[list[float]]:
    """解析 ``output.embeddings`` 并按 ``text_index`` 排序。"""
    output = payload.get("output") if isinstance(payload, dict) else None
    items = output.get("embeddings") if isinstance(output, dict) else None
    if not isinstance(items, list) or len(items) != expected:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    try:
        ordered = sorted(items, key=lambda item: item.get("text_index", 0))
    except AttributeError as exc:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE) from exc
    vectors: list[list[float]] = []
    for item in ordered:
        embedding = item.get("embedding") if isinstance(item, dict) else None
        if not isinstance(embedding, list):
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        vectors.append(list(embedding))
    return vectors


def _parse_chat(payload: Any) -> ChatResult:
    """解析 ``output.choices[0].message.content``。"""
    output = payload.get("output") if isinstance(payload, dict) else None
    choices = output.get("choices") if isinstance(output, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    if not isinstance(message, dict):
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    content = message.get("content")
    if content is None:
        text = ""
    elif isinstance(content, str):
        text = content.strip()
    else:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    return ChatResult(text=text, empty=not text)
