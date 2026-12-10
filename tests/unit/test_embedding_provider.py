"""OpenAI 兼容 Embedding：顺序、维度与错误映射测试。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import ImportFailure
from klg_agent.rag.embedding.openai_provider import OpenAIEmbeddingProvider


class _FakeEmbeddings:
    """可配置返回顺序/数量/维度的 Embeddings 资源替身。"""

    def __init__(
        self,
        *,
        reorder: bool = False,
        wrong_count: bool = False,
        wrong_dim: bool = False,
    ) -> None:
        self.reorder = reorder
        self.wrong_count = wrong_count
        self.wrong_dim = wrong_dim
        self.calls: list[list[str]] = []

    async def create(self, *, model: str, input: list[str]) -> Any:
        """模拟 SDK 响应。"""
        self.calls.append(list(input))
        data = [
            SimpleNamespace(
                index=index,
                embedding=[float(index)] * (2 if self.wrong_dim else 3),
            )
            for index in range(len(input))
        ]
        if self.wrong_count:
            data = data[:-1]
        if self.reorder:
            data.reverse()
        return SimpleNamespace(data=data)


class _FakeClient:
    """带 embeddings 资源的客户端替身。"""

    def __init__(self, embeddings: _FakeEmbeddings) -> None:
        self.embeddings = embeddings


def _config() -> ServiceConfig:
    """构造固定维度配置。"""
    return ServiceConfig(
        provider="openai_compatible",
        base_url="https://api.example.com/v1",
        model="embed-model",
        api_key="sk-test",
        dimension=3,
    )


async def test_embeddings_are_sorted_by_index() -> None:
    """返回向量按原始输入顺序排列。"""
    fake = _FakeEmbeddings(reorder=True)
    provider = OpenAIEmbeddingProvider(_config(), client=_FakeClient(fake))

    vectors = await provider.embed(["a", "b", "c"])

    assert vectors == [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 2.0, 2.0]]
    assert fake.calls == [["a", "b", "c"]]


async def test_empty_input_skips_request() -> None:
    """空输入不发起请求。"""
    fake = _FakeEmbeddings()
    provider = OpenAIEmbeddingProvider(_config(), client=_FakeClient(fake))

    assert await provider.embed([]) == []
    assert fake.calls == []


async def test_count_mismatch_raises_failure() -> None:
    """返回数量不一致时映射为 EMBEDDING_FAILED。"""
    provider = OpenAIEmbeddingProvider(
        _config(), client=_FakeClient(_FakeEmbeddings(wrong_count=True))
    )

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a", "b"])

    assert info.value.code == "EMBEDDING_FAILED"


async def test_dimension_mismatch_raises_failure() -> None:
    """向量维度与配置不一致时映射为 EMBEDDING_DIMENSION_MISMATCH。"""
    provider = OpenAIEmbeddingProvider(
        _config(), client=_FakeClient(_FakeEmbeddings(wrong_dim=True))
    )

    with pytest.raises(ImportFailure) as info:
        await provider.embed(["a"])

    assert info.value.code == "EMBEDDING_DIMENSION_MISMATCH"
