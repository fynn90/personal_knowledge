"""OpenAI 兼容 Embedding 适配器。

按批调用用户配置的 Embedding 服务，校验返回数量与维度，并把常见网络/
鉴权/限流错误映射为稳定的导入错误码。临时错误自动退避重试。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

import openai
from openai import AsyncOpenAI

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import ImportFailure, import_failure

logger = logging.getLogger(__name__)

_TEMPORARY_STATUS = {500, 502, 503, 504}
_MAX_ATTEMPTS = 3


class OpenAIEmbeddingProvider:
    """使用 OpenAI SDK 调用 Embedding 接口。"""

    def __init__(
        self,
        config: ServiceConfig,
        client: AsyncOpenAI | None = None,
    ) -> None:
        """绑定配置并创建/复用异步客户端。

        Args:
            config: Embedding 服务配置快照。
            client: 可注入的测试客户端；为空时按配置创建。
        """
        if config.dimension is None:
            raise ValueError("Embedding 维度未配置")
        self._config = config
        self._client = client or AsyncOpenAI(
            base_url=config.base_url,
            api_key=config.api_key,
            timeout=60.0,
        )

    @property
    def dimension(self) -> int:
        """配置声明的向量维度。"""
        assert self._config.dimension is not None
        return self._config.dimension

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """把一批文本转换为向量。

        Args:
            texts: 本批文本，顺序与返回向量一致。

        Returns:
            list[list[float]]: 与输入顺序一致的向量列表。

        Raises:
            ImportFailure: 鉴权、模型、限流、网络或维度错误。
        """
        if not texts:
            return []
        last_error: ImportFailure | None = None
        for attempt in range(_MAX_ATTEMPTS):
            try:
                response = await self._client.embeddings.create(
                    model=self._config.model,
                    input=list(texts),
                )
                return self._validate(response, len(texts))
            except ImportFailure:
                raise
            except Exception as exc:  # noqa: BLE001 - 统一映射 SDK 异常
                failure = _map_embedding_error(exc)
                if not _is_retryable(exc) or attempt == _MAX_ATTEMPTS - 1:
                    raise failure from exc
                last_error = failure
                logger.warning(
                    "Embedding 请求失败，第 %s 次重试：%s",
                    attempt + 1,
                    exc.__class__.__name__,
                )
                await asyncio.sleep(0.5 * (2**attempt))
        raise last_error or import_failure("EMBEDDING_FAILED")

    def _validate(self, response: Any, expected: int) -> list[list[float]]:
        """校验返回数量与每个向量维度。"""
        data = sorted(response.data or [], key=lambda item: item.index)
        if len(data) != expected:
            raise import_failure(
                "EMBEDDING_FAILED",
                message="Embedding 服务返回数量与请求不一致，请重试。",
            )
        vectors = [list(item.embedding) for item in data]
        if any(len(vector) != self.dimension for vector in vectors):
            raise import_failure("EMBEDDING_DIMENSION_MISMATCH")
        return vectors


class OpenAIEmbeddingProviderFactory:
    """按配置快照创建 Embedding Provider。"""

    def create(self, config: ServiceConfig) -> OpenAIEmbeddingProvider:
        """创建 Provider。

        Args:
            config: Embedding 服务配置快照。

        Returns:
            OpenAIEmbeddingProvider: 可直接使用的向量化客户端。
        """
        return OpenAIEmbeddingProvider(config)


def _is_retryable(exc: Exception) -> bool:
    """判断异常是否属于可自动重试的临时错误。"""
    if isinstance(
        exc,
        (
            openai.RateLimitError,
            openai.APIConnectionError,
            openai.APITimeoutError,
        ),
    ):
        return True
    if isinstance(exc, openai.APIStatusError):
        return exc.status_code in _TEMPORARY_STATUS
    return False


def _map_embedding_error(exc: Exception) -> ImportFailure:
    """把 OpenAI SDK 异常映射为导入错误码，不传递原始响应内容。"""
    if isinstance(exc, openai.AuthenticationError):
        return import_failure("EMBEDDING_AUTH")
    if isinstance(exc, openai.NotFoundError):
        return import_failure("EMBEDDING_MODEL_NOT_FOUND")
    if isinstance(exc, openai.RateLimitError):
        return import_failure("EMBEDDING_RATE_LIMITED")
    if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
        return import_failure("EMBEDDING_UNAVAILABLE")
    if isinstance(exc, openai.BadRequestError):
        message = str(getattr(exc, "message", "") or "").lower()
        if "dimension" in message:
            return import_failure("EMBEDDING_DIMENSION_MISMATCH")
        return import_failure("EMBEDDING_FAILED")
    if isinstance(exc, openai.APIStatusError) and exc.status_code in _TEMPORARY_STATUS:
        return import_failure("EMBEDDING_UNAVAILABLE")
    return import_failure("EMBEDDING_FAILED")
