"""协议 Embedding Provider：重试、维度校验与错误码映射测试。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pytest

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import ImportFailure
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.rag.embedding.provider import ProtocolEmbeddingProvider


class _FakeEmbeddingClient:
    """可配置返回向量或异常的 Embedding 客户端替身。"""

    def __init__(
        self,
        vectors: list[list[float]] | None = None,
        error: ModelCallError | None = None,
    ) -> None:
        self.vectors = vectors
        self.error = error
        self.closed = 0

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """返回预设向量或抛出预设异常。"""
        if self.error is not None:
            raise self.error
        return [list(vector) for vector in (self.vectors or [])]

    async def close(self) -> None:
        """记录关闭次数。"""
        self.closed += 1


class _FakeFactory:
    """按顺序返回预设客户端的工厂替身。"""

    def __init__(self, clients: list[_FakeEmbeddingClient]) -> None:
        self._clients = clients
        self.calls = 0
        self.configs: list[ServiceConfig] = []

    def embedding(self, config: ServiceConfig) -> _FakeEmbeddingClient:
        """记录配置并返回下一个客户端。"""
        self.configs.append(config)
        client = self._clients[min(self.calls, len(self._clients) - 1)]
        self.calls += 1
        return client

    def chat(self, config: ServiceConfig) -> Any:  # pragma: no cover - 不使用
        """本测试不创建对话客户端。"""
        raise AssertionError("不应创建 Chat 客户端")


def _config(
    dimension: int = 3, protocol: str = "openai_compatible"
) -> ServiceConfig:
    """构造固定维度配置。"""
    return ServiceConfig(
        provider=protocol,
        protocol=protocol,
        base_url="https://api.example.com/v1",
        model="embed-model",
        api_key="sk-test",
        dimension=dimension,
    )


async def test_returns_vectors_in_input_order() -> None:
    """成功时原样返回客户端向量并关闭客户端。"""
    client = _FakeEmbeddingClient(vectors=[[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]])
    provider = ProtocolEmbeddingProvider(_config(), _FakeFactory([client]))

    vectors = await provider.embed(["a", "b"])

    assert vectors == [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]]
    assert client.closed == 1


async def test_empty_input_skips_request() -> None:
    """空输入不创建客户端。"""
    factory = _FakeFactory([_FakeEmbeddingClient(vectors=[])])
    provider = ProtocolEmbeddingProvider(_config(), factory)

    assert await provider.embed([]) == []
    assert factory.calls == 0


async def test_count_mismatch_raises_failure() -> None:
    """返回数量不一致时映射为 EMBEDDING_FAILED。"""
    client = _FakeEmbeddingClient(vectors=[[0.0, 0.0, 0.0]])
    provider = ProtocolEmbeddingProvider(_config(), _FakeFactory([client]))

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a", "b"])

    assert info.value.code == "EMBEDDING_FAILED"


async def test_dimension_mismatch_raises_failure() -> None:
    """向量维度与配置不一致时映射为 EMBEDDING_DIMENSION_MISMATCH。"""
    client = _FakeEmbeddingClient(vectors=[[0.0, 0.0]])
    provider = ProtocolEmbeddingProvider(_config(), _FakeFactory([client]))

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a"])

    assert info.value.code == "EMBEDDING_DIMENSION_MISMATCH"


async def test_retryable_error_is_retried_then_succeeds() -> None:
    """限流等可恢复错误退避重试，成功后返回向量。"""
    failing = _FakeEmbeddingClient(
        error=ModelCallError(ModelFailureCategory.RATE_LIMITED)
    )
    failing_again = _FakeEmbeddingClient(
        error=ModelCallError(ModelFailureCategory.RATE_LIMITED)
    )
    success = _FakeEmbeddingClient(vectors=[[0.0, 0.0, 0.0]])
    factory = _FakeFactory([failing, failing_again, success])
    provider = ProtocolEmbeddingProvider(_config(), factory)

    vectors = await provider.embed(["a"])

    assert vectors == [[0.0, 0.0, 0.0]]
    assert factory.calls == 3
    assert failing.closed == 1


async def test_auth_error_is_not_retried() -> None:
    """鉴权错误直接映射为 EMBEDDING_AUTH，不重试。"""
    client = _FakeEmbeddingClient(error=ModelCallError(ModelFailureCategory.AUTH))
    factory = _FakeFactory([client])
    provider = ProtocolEmbeddingProvider(_config(), factory)

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a"])

    assert info.value.code == "EMBEDDING_AUTH"
    assert factory.calls == 1


async def test_model_not_found_maps_to_import_code() -> None:
    """模型不存在映射为 EMBEDDING_MODEL_NOT_FOUND。"""
    client = _FakeEmbeddingClient(
        error=ModelCallError(ModelFailureCategory.MODEL_NOT_FOUND)
    )
    provider = ProtocolEmbeddingProvider(_config(), _FakeFactory([client]))

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a"])

    assert info.value.code == "EMBEDDING_MODEL_NOT_FOUND"


class _RecordingFactory:
    """记录每个子批次条数，并返回可追踪长度顺序的向量。"""

    def __init__(self) -> None:
        self.batch_sizes: list[int] = []
        self.configs: list[ServiceConfig] = []

    def embedding(self, config: ServiceConfig) -> _RecordingFactory:
        """记录配置并返回自身作为客户端。"""
        self.configs.append(config)
        return self

    def chat(self, config: ServiceConfig) -> Any:  # pragma: no cover - 不使用
        """本测试不创建对话客户端。"""
        raise AssertionError("不应创建 Chat 客户端")

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """返回以文本长度编码的向量，便于校验顺序。"""
        self.batch_sizes.append(len(texts))
        return [[float(len(text))] * 3 for text in texts]

    async def close(self) -> None:
        """无需释放资源。"""


async def test_dashscope_batch_is_split_by_protocol_limit() -> None:
    """百炼原生单次最多 20 条：45 条输入拆成 20 + 20 + 5，顺序不变。"""
    factory = _RecordingFactory()
    provider = ProtocolEmbeddingProvider(
        _config(protocol="dashscope_native"), factory
    )
    texts = ["x" * index for index in range(1, 46)]

    vectors = await provider.embed(texts)

    assert factory.batch_sizes == [20, 20, 5]
    assert len(vectors) == 45
    assert vectors[0] == [1.0, 1.0, 1.0]
    assert vectors[-1] == [45.0, 45.0, 45.0]


async def test_openai_compatible_keeps_single_batch() -> None:
    """OpenAI 兼容协议在 64 条以内不拆分。"""
    factory = _RecordingFactory()
    provider = ProtocolEmbeddingProvider(_config(), factory)
    texts = ["x" * index for index in range(1, 46)]

    vectors = await provider.embed(texts)

    assert factory.batch_sizes == [45]
    assert len(vectors) == 45
