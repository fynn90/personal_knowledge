"""协议客户端基类：能力检查、HTTP 请求、错误分类与资源释放。

所有协议实现只抛 ``ModelCallError``；错误详情统一经
``core.security.sanitize_error_detail`` 脱敏后再抛出。
"""

from __future__ import annotations

import inspect
from collections.abc import Sequence
from typing import Any

import httpx
import openai

from klg_agent.core.limits import CONNECTIVITY_SDK_TIMEOUT_SECONDS
from klg_agent.core.security import sanitize_error_detail
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.domain.model_protocols import (
    PROTOCOL_CAPABILITIES,
    ModelProtocol,
    ProtocolCapabilities,
)
from klg_agent.ports.model_clients import ChatResult

_AUTH_CODES = {
    "invalid_api_key",
    "invalidapikey",
    "unauthorized",
    "unauthenticated",
    "authentication_error",
    "permission_error",
    "permission_denied",
}
_MODEL_CODES = {"model_not_found", "modelnotfound", "not_found_error", "not_found"}
_RATE_CODES = {
    "throttling",
    "too_many_requests",
    "rate_limit_error",
    "resource_exhausted",
    "rate_limited",
}
_SERVER_CODES = {"internal", "internal_error", "unavailable", "overloaded_error"}
_PATH_KEYWORDS = (
    "path",
    "route",
    "endpoint",
    "url",
    "api not found",
    "no such api",
    "invalid url",
    "api-version",
    "api_version",
)
_NATIVE_TIMEOUT = httpx.Timeout(CONNECTIVITY_SDK_TIMEOUT_SECONDS)


def classify_http_error(
    status_code: int,
    message: str | None = None,
    code: str | None = None,
) -> ModelFailureCategory:
    """按 HTTP 状态、错误码与文本分类。

    Args:
        status_code: HTTP 状态码。
        message: 服务商返回的错误描述。
        code: 服务商错误码或状态标识。

    Returns:
        ModelFailureCategory: 统一失败分类。
    """
    lowered = (message or "").lower()
    normalized_code = (code or "").strip().lower()

    if status_code in {401, 403} or normalized_code in _AUTH_CODES:
        return ModelFailureCategory.AUTH
    if status_code == 429 or normalized_code in _RATE_CODES:
        return ModelFailureCategory.RATE_LIMITED
    if status_code >= 500 or normalized_code in _SERVER_CODES:
        return ModelFailureCategory.SERVER_ERROR
    if normalized_code in _MODEL_CODES:
        return ModelFailureCategory.MODEL_NOT_FOUND
    if "model" in lowered and (
        "not exist" in lowered or "not found" in lowered or "不存在" in lowered
    ):
        return ModelFailureCategory.MODEL_NOT_FOUND
    if status_code == 404 and "model" in lowered:
        return ModelFailureCategory.MODEL_NOT_FOUND
    if any(keyword in lowered for keyword in _PATH_KEYWORDS):
        return ModelFailureCategory.PATH_OR_ROUTE
    if status_code == 404:
        return ModelFailureCategory.PATH_OR_ROUTE
    return ModelFailureCategory.UNKNOWN


def extract_error(payload: Any, fallback: str = "") -> tuple[str, str | None]:
    """从各协议常见的错误结构中提取描述与错误码。

    supports OpenAI、DashScope、Cohere、Gemini 与 Anthropic 的错误形状。

    Args:
        payload: 已解析的响应 JSON；可能不是字典。
        fallback: 无法提取时使用的文本。

    Returns:
        tuple[str, str | None]: 错误描述与错误码。
    """
    message: str | None = None
    code: str | None = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            code = error.get("code") or error.get("type") or error.get("status")
        elif isinstance(error, str):
            message = error
        if not message:
            message = payload.get("message")
        if not code:
            code = payload.get("code")
    if not message:
        message = fallback
    return (message or "", str(code) if code is not None else None)


def map_openai_error(exc: Exception) -> ModelCallError:
    """把 OpenAI SDK 异常映射为统一失败分类。

    Args:
        exc: SDK 抛出的异常。

    Returns:
        ModelCallError: 已脱敏的分类异常。
    """
    message = getattr(exc, "message", None) or str(exc)
    if isinstance(exc, (openai.AuthenticationError, openai.PermissionDeniedError)):
        category = ModelFailureCategory.AUTH
    elif isinstance(exc, openai.APITimeoutError):
        category = ModelFailureCategory.TIMEOUT
    elif isinstance(exc, openai.RateLimitError):
        category = ModelFailureCategory.RATE_LIMITED
    elif isinstance(exc, openai.APIConnectionError):
        category = ModelFailureCategory.UNREACHABLE
    elif isinstance(exc, openai.APIStatusError):
        code = getattr(exc, "code", None)
        category = classify_http_error(
            exc.status_code, message, str(code) if code else None
        )
    else:
        category = ModelFailureCategory.UNKNOWN
    return ModelCallError(category, sanitize_error_detail(message))


def join_content_parts(parts: Any) -> str:
    """拼接文本片段列表，忽略非文本片段。

    Args:
        parts: 各协议返回的内容列表。

    Returns:
        str: 用换行拼接后的文本；无文本时为空字符串。
    """
    if not isinstance(parts, list):
        return ""
    texts: list[str] = []
    for item in parts:
        if isinstance(item, str):
            texts.append(item)
        elif isinstance(item, dict):
            text = item.get("text")
            if isinstance(text, str):
                texts.append(text)
    return "\n".join(texts)


class BaseProtocolClient:
    """协议客户端基类：能力检查与默认不支持分支。"""

    capabilities: ProtocolCapabilities

    def __init__(self, config: ServiceConfig) -> None:
        """保存配置并解析协议能力。

        Args:
            config: 服务连接参数快照。
        """
        self._config = config
        self.protocol = ModelProtocol(config.protocol)
        self.capabilities = PROTOCOL_CAPABILITIES[self.protocol]

    @property
    def config(self) -> ServiceConfig:
        """返回只读配置快照。"""
        return self._config

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """默认不支持 Embedding。"""
        raise ModelCallError(
            ModelFailureCategory.INVALID_RESPONSE, "当前协议不支持 Embedding"
        )

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """默认不支持对话。"""
        raise ModelCallError(
            ModelFailureCategory.INVALID_RESPONSE, "当前协议不支持对话"
        )

    async def close(self) -> None:
        """释放网络资源；无资源的实现保持空操作。"""

    def _require_embedding(self) -> None:
        """校验协议支持 Embedding。

        Raises:
            ModelCallError: 协议不支持时抛出。
        """
        if not self.capabilities.supports_embedding:
            raise ModelCallError(
                ModelFailureCategory.INVALID_RESPONSE, "当前协议不支持 Embedding"
            )

    def _require_chat(self) -> None:
        """校验协议支持对话。

        Raises:
            ModelCallError: 协议不支持时抛出。
        """
        if not self.capabilities.supports_chat:
            raise ModelCallError(
                ModelFailureCategory.INVALID_RESPONSE, "当前协议不支持对话"
            )


class NativeProtocolClient(BaseProtocolClient):
    """基于 httpx 的原生协议基类，负责超时、错误解析与连接释放。"""

    def __init__(
        self,
        config: ServiceConfig,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """创建带超时的 httpx 客户端。

        Args:
            config: 服务连接参数快照。
            transport: 测试可注入的传输层；为空时使用默认实现。
        """
        super().__init__(config)
        self._client = httpx.AsyncClient(
            timeout=_NATIVE_TIMEOUT,
            transport=transport,
            headers=self._headers(),
        )

    def _headers(self) -> dict[str, str]:
        """返回协议默认请求头。"""
        return {"Content-Type": "application/json"}

    def _base_url(self) -> str:
        """返回去除尾部斜杠的 Base URL。"""
        return self._config.base_url.rstrip("/")

    async def _request(
        self,
        method: str,
        url: str,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, Any, str]:
        """发送一次 JSON 请求，不在此处抛业务异常。

        Returns:
            tuple[int, Any, str]: 状态码、解析后的 JSON 与原始文本。

        Raises:
            ModelCallError: 网络错误、超时。
        """
        try:
            response = await self._client.request(method, url, json=body)
        except httpx.TimeoutException as exc:
            raise ModelCallError(ModelFailureCategory.TIMEOUT) from exc
        except httpx.HTTPError as exc:
            raise ModelCallError(ModelFailureCategory.UNREACHABLE) from exc
        text = response.text
        try:
            payload = response.json() if text else None
        except ValueError:
            payload = None
        return response.status_code, payload, text

    def _ensure_success(self, status: int, payload: Any, text: str) -> None:
        """非 2xx 时按协议错误结构抛出统一异常。

        Raises:
            ModelCallError: 请求失败。
        """
        if status < 400:
            return
        message, code = extract_error(payload, text)
        raise ModelCallError(
            classify_http_error(status, message, code),
            sanitize_error_detail(message),
        )

    async def close(self) -> None:
        """关闭底层 httpx 客户端。"""
        await self._client.aclose()


async def close_quietly(client: Any) -> None:
    """尽力关闭客户端，忽略缺少 close 或关闭失败。

    仅用于协议实现内部的资源释放辅助。
    """
    close = getattr(client, "close", None)
    if close is None:
        return
    result = close()
    if inspect.isawaitable(result):
        await result
