"""Google Gemini 原生协议实现。

Embedding 使用 ``:embedContent`` / ``:batchEmbedContents``，对话使用
``:generateContent``；密钥通过 ``x-goog-api-key`` 头传递，不拼进 URL。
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


class GeminiClient(NativeProtocolClient):
    """Gemini Embedding 与对话客户端。"""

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
        """Gemini 使用 x-goog-api-key 鉴权。"""
        return {
            "x-goog-api-key": self._config.api_key,
            "Content-Type": "application/json",
        }

    def _model_name(self) -> str:
        """返回不带 ``models/`` 前缀的模型名。"""
        return self._config.model.removeprefix("models/")

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """单条使用 ``:embedContent``，批量使用 ``:batchEmbedContents``。"""
        self._require_embedding()
        if not texts:
            return []
        model = self._model_name()
        base = self._base_url() + f"/v1beta/models/{model}"
        dimension = self._config.dimension

        if len(texts) == 1:
            url = base + ":embedContent"
            body: dict[str, Any] = {
                "model": f"models/{model}",
                "content": {"parts": [{"text": texts[0]}]},
            }
            if dimension is not None:
                body["outputDimensionality"] = dimension
            status, payload, text = await self._request("POST", url, body)
            if status == 400 and dimension is not None and _mentions_dimension(payload, text):
                body.pop("outputDimensionality", None)
                status, payload, text = await self._request("POST", url, body)
            self._ensure_success(status, payload, text)
            return _parse_single_embeddings(payload)

        requests = []
        for value in texts:
            request: dict[str, Any] = {
                "model": f"models/{model}",
                "content": {"parts": [{"text": value}]},
            }
            if dimension is not None:
                request["outputDimensionality"] = dimension
            requests.append(request)
        url = base + ":batchEmbedContents"
        status, payload, text = await self._request("POST", url, {"requests": requests})
        if status == 400 and dimension is not None and _mentions_dimension(payload, text):
            for request in requests:
                request.pop("outputDimensionality", None)
            status, payload, text = await self._request("POST", url, {"requests": requests})
        self._ensure_success(status, payload, text)
        return _parse_batch_embeddings(payload, len(texts))

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """调用 ``:generateContent``；系统消息转为 systemInstruction。"""
        self._require_chat()
        contents: list[dict[str, Any]] = []
        system_texts: list[str] = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            if role == "system":
                system_texts.append(content)
                continue
            contents.append(
                {
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": content}],
                }
            )
        body: dict[str, Any] = {"contents": contents}
        if system_texts:
            body["systemInstruction"] = {
                "parts": [{"text": "\n".join(system_texts)}]
            }
        url = (
            self._base_url()
            + f"/v1beta/models/{self._model_name()}:generateContent"
        )
        status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_chat(payload)


def _mentions_dimension(payload: Any, text: str) -> bool:
    """判断 400 错误是否与维度参数有关。"""
    message, _ = extract_error(payload, text)
    return "dimension" in message.lower()


def _parse_single_embeddings(payload: Any) -> list[list[float]]:
    """解析 ``embedding.values``。"""
    embedding = payload.get("embedding") if isinstance(payload, dict) else None
    values = embedding.get("values") if isinstance(embedding, dict) else None
    if not isinstance(values, list):
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    return [list(values)]


def _parse_batch_embeddings(payload: Any, expected: int) -> list[list[float]]:
    """解析 ``embeddings[].values``。"""
    embeddings = payload.get("embeddings") if isinstance(payload, dict) else None
    if not isinstance(embeddings, list) or len(embeddings) != expected:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    vectors: list[list[float]] = []
    for item in embeddings:
        values = item.get("values") if isinstance(item, dict) else None
        if not isinstance(values, list):
            raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
        vectors.append(list(values))
    return vectors


def _parse_chat(payload: Any) -> ChatResult:
    """解析 ``candidates[0].content.parts[].text``。"""
    candidates = payload.get("candidates") if isinstance(payload, dict) else None
    if not isinstance(candidates, list) or not candidates:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    if not isinstance(content, dict):
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    parts = content.get("parts")
    if parts is None:
        text = ""
    elif isinstance(parts, list):
        text = "\n".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()
    else:
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    return ChatResult(text=text, empty=not text)
