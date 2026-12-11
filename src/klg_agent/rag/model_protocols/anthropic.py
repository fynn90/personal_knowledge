"""Anthropic 原生协议实现（仅对话）。

使用 ``/v1/messages``；``max_tokens`` 为必填参数，``anthropic-version``
头固定为本期使用的版本。
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.ports.model_clients import ChatResult
from klg_agent.rag.model_protocols.base import NativeProtocolClient

_ANTHROPIC_VERSION = "2023-06-01"


class AnthropicClient(NativeProtocolClient):
    """Anthropic 对话客户端；不提供 Embedding。"""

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
        """Anthropic 使用 x-api-key 与固定版本头。"""
        return {
            "x-api-key": self._config.api_key,
            "anthropic-version": _ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """调用 ``/v1/messages``；系统消息放入顶层 system 字段。"""
        self._require_chat()
        system_texts: list[str] = []
        chat_messages: list[dict[str, str]] = []
        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")
            if role == "system":
                system_texts.append(content)
                continue
            chat_messages.append({"role": role, "content": content})
        body: dict[str, Any] = {
            "model": self._config.model,
            "max_tokens": max_tokens,
            "messages": chat_messages,
        }
        if system_texts:
            body["system"] = "\n".join(system_texts)
        url = self._base_url() + "/v1/messages"
        status, payload, text = await self._request("POST", url, body)
        self._ensure_success(status, payload, text)
        return _parse_chat(payload)


def _parse_chat(payload: Any) -> ChatResult:
    """解析 ``content[].text``。"""
    content = payload.get("content") if isinstance(payload, dict) else None
    if not isinstance(content, list):
        raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
    texts = [
        item.get("text", "")
        for item in content
        if isinstance(item, dict) and item.get("type", "text") == "text"
    ]
    text = "\n".join(value for value in texts if isinstance(value, str)).strip()
    return ChatResult(text=text, empty=not text)
