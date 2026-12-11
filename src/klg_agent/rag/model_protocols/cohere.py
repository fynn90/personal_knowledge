"""Cohere 原生协议实现：``/v2/embed`` 与 ``/v2/chat``。"""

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
    join_content_parts,
)


class CohereClient(NativeProtocolClient):
    """Cohere Embedding 与对话客户端。"""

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
        """Cohere 使用 Bearer 鉴权。"""
        return {
            "Authorization": f"Bearer {self._config.api_key}",
            "Content-Type": "application/json",
        }

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """调用 ``/v2/embed``，返回 float 向量。"""
        self._require_embedding()
        if not texts:
            return []
        url = self._base_url() + "/v2/embed"
        body: dict[str, Any] = {
            "model": self._config.model,
            "texts": list(texts),
            "input_type": "search_document",
            "embedding_types": ["float"],
        }
        dimension = self._config.dimension
        if dimension is not None:
            body["output_dimension"] = dimension

        status, payload, text = await self._request("POST", url, body)
        if status == 400 and dimension is not None:
            message, _ = extract_error(payload, text)
            if "dimension" in message.lower():
                body.pop("output_dimension", None)
                status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_embeddings(payload, len(texts))

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """调用 ``/v2/chat``，拼接文本内容。"""
        self._require_chat()
        url = self._base_url() + "/v2/chat"
        body = {
            "model": self._config.model,
            "messages": [dict(message) for message in messages],
        }
        status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_chat(payload)


def _parse_embeddings(payload: Any, expected: int) -> list[list[float]]:
    """解析 ``embeddings.float``；兼容直接返回二维数组的情况。"""
    embeddings = payload.get("embeddings") if isinstance(payload, dict) else None
    if isinstance(embeddings, dict):
        embeddings = embeddings.get("float")
    if not isinstance(embeddings, list) or len(embeddings) != expected:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    vectors: list[list[float]] = []
    for item in embeddings:
        if not isinstance(item, list):
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        vectors.append(list(item))
    return vectors


def _parse_chat(payload: Any) -> ChatResult:
    """解析 ``message.content[].text``。"""
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, dict):
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    text = join_content_parts(message.get("content")).strip()
    return ChatResult(text=text, empty=not text)
