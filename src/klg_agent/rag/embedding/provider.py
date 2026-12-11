"""按协议执行 Embedding 的导入适配器。

保留分批调用方的重试策略：协议客户端本身不重试，本适配器只对可恢复
错误退避重试 3 次；返回后统一校验数量、非空与配置维度。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import ImportFailure, import_failure
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.domain.model_protocols import embedding_batch_limit
from klg_agent.ports.model_clients import EmbeddingClient, ModelClientFactory

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3
_RETRYABLE = {
    ModelFailureCategory.RATE_LIMITED,
    ModelFailureCategory.UNREACHABLE,
    ModelFailureCategory.TIMEOUT,
    ModelFailureCategory.SERVER_ERROR,
}
_CATEGORY_CODES: dict[ModelFailureCategory, str] = {
    ModelFailureCategory.AUTH: "EMBEDDING_AUTH",
    ModelFailureCategory.MODEL_NOT_FOUND: "EMBEDDING_MODEL_NOT_FOUND",
    ModelFailureCategory.RATE_LIMITED: "EMBEDDING_RATE_LIMITED",
    ModelFailureCategory.UNREACHABLE: "EMBEDDING_UNAVAILABLE",
    ModelFailureCategory.TIMEOUT: "EMBEDDING_UNAVAILABLE",
    ModelFailureCategory.SERVER_ERROR: "EMBEDDING_UNAVAILABLE",
    ModelFailureCategory.DIMENSION_MISMATCH: "EMBEDDING_DIMENSION_MISMATCH",
    ModelFailureCategory.PATH_OR_ROUTE: "EMBEDDING_FAILED",
    ModelFailureCategory.INVALID_RESPONSE: "EMBEDDING_FAILED",
    ModelFailureCategory.UNKNOWN: "EMBEDDING_FAILED",
}


class ProtocolEmbeddingProvider:
    """通过协议客户端完成批量向量化。"""

    def __init__(self, config: ServiceConfig, factory: ModelClientFactory) -> None:
        """绑定配置与客户端工厂。

        Args:
            config: Embedding 服务配置快照；必须包含维度。
            factory: 按协议创建客户端的工厂。

        Raises:
            ValueError: 配置缺少向量维度。
        """
        if config.dimension is None:
            raise ValueError("Embedding 维度未配置")
        self._config = config
        self._factory = factory

    @property
    def dimension(self) -> int:
        """配置声明的向量维度。"""
        assert self._config.dimension is not None
        return self._config.dimension

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """把一批文本转换为向量。

        不同协议的单次请求条数上限不同（百炼原生最多 20 条），这里按协议
        自动拆分为多个子批次，结果按原顺序拼接；调用方仍可传较大批次。

        Args:
            texts: 本批文本，顺序与返回向量一致。

        Returns:
            list[list[float]]: 与输入顺序一致的向量列表。

        Raises:
            ImportFailure: 鉴权、模型、限流、网络或维度错误。
        """
        if not texts:
            return []
        limit = embedding_batch_limit(self._config.protocol)
        if limit <= 0:
            # 协议不支持 Embedding 时保持整批请求，由客户端返回能力错误。
            limit = len(texts)
        if len(texts) <= limit:
            return await self._embed_request(list(texts))

        vectors: list[list[float]] = []
        for start in range(0, len(texts), limit):
            vectors.extend(await self._embed_request(list(texts[start : start + limit])))
        return vectors

    async def _embed_request(self, texts: list[str]) -> list[list[float]]:
        """对已符合协议批次上限的文本执行带重试的向量化。

        Raises:
            ImportFailure: 重试耗尽或不可重试的模型调用错误。
        """
        last_failure: ImportFailure | None = None
        for attempt in range(_MAX_ATTEMPTS):
            client: EmbeddingClient = self._factory.embedding(self._config)
            try:
                vectors = await client.embed(texts)
            except ModelCallError as exc:
                last_failure = _to_import_failure(exc)
                if exc.category not in _RETRYABLE or attempt == _MAX_ATTEMPTS - 1:
                    raise last_failure from exc
                logger.warning(
                    "Embedding 请求失败，第 %s 次重试：%s",
                    attempt + 1,
                    exc.category.value,
                )
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            finally:
                await _close(client)
            self._validate(vectors, len(texts))
            return vectors
        raise last_failure or import_failure("EMBEDDING_FAILED")

    def _validate(self, vectors: list[list[float]], expected: int) -> None:
        """校验返回数量、非空与配置维度。

        Raises:
            ImportFailure: 任一项不满足。
        """
        if len(vectors) != expected:
            raise import_failure(
                "EMBEDDING_FAILED",
                message="Embedding 服务返回数量与请求不一致，请重试。",
            )
        if any(not vector for vector in vectors):
            raise import_failure(
                "EMBEDDING_FAILED",
                message="Embedding 服务返回了空向量，请重试。",
            )
        if any(len(vector) != self.dimension for vector in vectors):
            raise import_failure("EMBEDDING_DIMENSION_MISMATCH")


class ProtocolEmbeddingProviderFactory:
    """按配置快照创建使用协议客户端的 Embedding Provider。"""

    def __init__(self, model_client_factory: ModelClientFactory) -> None:
        """绑定协议客户端工厂。

        Args:
            model_client_factory: 导入、相似检测与测试共用的工厂。
        """
        self._model_client_factory = model_client_factory

    def create(self, config: ServiceConfig) -> ProtocolEmbeddingProvider:
        """创建 Provider。"""
        return ProtocolEmbeddingProvider(config, self._model_client_factory)


def _to_import_failure(exc: ModelCallError) -> ImportFailure:
    """把统一失败分类映射为既有导入错误码。"""
    return import_failure(_CATEGORY_CODES.get(exc.category, "EMBEDDING_FAILED"))


async def _close(client: EmbeddingClient) -> None:
    """尽力关闭客户端，关闭失败不影响向量化结果。"""
    try:
        await client.close()
    except Exception:  # noqa: BLE001 - 释放资源失败不应覆盖业务结果
        logger.debug("关闭 Embedding 客户端失败", exc_info=True)
