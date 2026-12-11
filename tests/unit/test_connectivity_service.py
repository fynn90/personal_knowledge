"""连通测试服务层：密钥优先级、协议字段校验、超时与结果映射测试。"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest

import klg_agent.services.connectivity_service as connectivity_module
from klg_agent.core.config import EmbeddingSettings, LLMSettings, Settings
from klg_agent.core.errors import ConnectivityConfigIncompleteError
from klg_agent.domain.connectivity import ConnectivityServiceKind
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.domain.model_protocols import ModelProtocol
from klg_agent.ports.model_clients import ChatResult
from klg_agent.services.connectivity_service import (
    ConnectivityService,
    ConnectivityTestInput,
)


class _FakeSettingsService:
    """只实现 get() 的配置服务替身。"""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get(self) -> Settings:
        """返回固定配置。"""
        return self._settings


class _FakeEmbeddingClient:
    """可配置向量、异常与延迟的 Embedding 客户端。"""

    def __init__(
        self,
        vectors: list[list[float]] | None = None,
        error: ModelCallError | None = None,
        delay: float = 0.0,
    ) -> None:
        self.vectors = vectors if vectors is not None else [[0.0, 0.0, 0.0]]
        self.error = error
        self.delay = delay
        self.closed = 0

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """按配置延迟后返回向量或抛异常。"""
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.vectors

    async def close(self) -> None:
        """记录关闭。"""
        self.closed += 1


class _FakeChatClient:
    """可配置结果或异常的对话客户端。"""

    def __init__(
        self,
        result: ChatResult | None = None,
        error: ModelCallError | None = None,
    ) -> None:
        self.result = result or ChatResult(text="你好", empty=False)
        self.error = error
        self.closed = 0

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """返回预设结果或抛异常。"""
        if self.error is not None:
            raise self.error
        return self.result

    async def close(self) -> None:
        """记录关闭。"""
        self.closed += 1


class _FakeFactory:
    """记录创建参数并返回固定客户端的工厂。"""

    def __init__(
        self,
        embedding_client: _FakeEmbeddingClient | None = None,
        chat_client: _FakeChatClient | None = None,
    ) -> None:
        self.embedding_client = embedding_client or _FakeEmbeddingClient()
        self.chat_client = chat_client or _FakeChatClient()
        self.embedding_configs: list[ServiceConfig] = []
        self.chat_configs: list[ServiceConfig] = []

    def embedding(self, config: ServiceConfig) -> _FakeEmbeddingClient:
        """记录配置并返回 Embedding 客户端。"""
        self.embedding_configs.append(config)
        return self.embedding_client

    def chat(self, config: ServiceConfig) -> _FakeChatClient:
        """记录配置并返回对话客户端。"""
        self.chat_configs.append(config)
        return self.chat_client


def _settings(
    *, embedding_key: str = "sk-saved-embedding", llm_key: str = "sk-saved-llm"
) -> Settings:
    """构造已保存密钥的配置。"""
    return Settings(
        embedding=EmbeddingSettings(
            base_url="https://api.example.com/v1",
            model="test-embedding",
            api_key=embedding_key,
            dimension=3,
        ),
        llm=LLMSettings(
            base_url="https://api.example.com/v1",
            model="test-llm",
            api_key=llm_key,
        ),
    )


def _embedding_input(**overrides: Any) -> ConnectivityTestInput:
    """构造 Embedding 测试参数。"""
    values: dict[str, Any] = {
        "service": ConnectivityServiceKind.EMBEDDING,
        "protocol": ModelProtocol.OPENAI_COMPATIBLE,
        "provider": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "test-embedding",
        "dimension": 3,
    }
    values.update(overrides)
    return ConnectivityTestInput(**values)


def _llm_input(**overrides: Any) -> ConnectivityTestInput:
    """构造 LLM 测试参数。"""
    values: dict[str, Any] = {
        "service": ConnectivityServiceKind.LLM,
        "protocol": ModelProtocol.OPENAI_COMPATIBLE,
        "provider": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "test-llm",
    }
    values.update(overrides)
    return ConnectivityTestInput(**values)


async def test_request_key_takes_priority_over_saved_key() -> None:
    """请求带密钥时使用请求值，不读取已保存密钥。"""
    factory = _FakeFactory()
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_embedding_input(api_key="sk-request"))

    assert outcome.status == "success"
    assert factory.embedding_configs[0].api_key == "sk-request"
    assert factory.embedding_client.closed == 1


async def test_empty_request_key_uses_saved_key() -> None:
    """请求密钥为空时使用已保存密钥。"""
    factory = _FakeFactory()
    service = ConnectivityService(
        _FakeSettingsService(_settings(embedding_key="sk-saved")), factory
    )

    outcome = await service.test(_embedding_input(api_key="   "))

    assert outcome.status == "success"
    assert factory.embedding_configs[0].api_key == "sk-saved"


async def test_missing_key_raises_and_does_not_create_client() -> None:
    """请求与已保存密钥都为空时抛配置不完整错误。"""
    factory = _FakeFactory()
    service = ConnectivityService(_FakeSettingsService(_settings(embedding_key="")), factory)

    with pytest.raises(ConnectivityConfigIncompleteError) as info:
        await service.test(_embedding_input())

    assert info.value.details["missing"] == {"embedding": ["api_key"]}
    assert factory.embedding_configs == []


async def test_azure_requires_api_version() -> None:
    """Azure 缺少 API 版本时抛配置不完整错误。"""
    factory = _FakeFactory()
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    with pytest.raises(ConnectivityConfigIncompleteError) as info:
        await service.test(
            _embedding_input(
                protocol=ModelProtocol.AZURE_OPENAI,
                provider="azure",
                api_key="sk",
            )
        )

    assert info.value.details["missing"] == {"embedding": ["api_version"]}
    assert factory.embedding_configs == []


async def test_embedding_rejects_anthropic_protocol() -> None:
    """Embedding 选择 Anthropic 时拒绝。"""
    factory = _FakeFactory()
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    with pytest.raises(ConnectivityConfigIncompleteError):
        await service.test(
            _embedding_input(protocol=ModelProtocol.ANTHROPIC, provider="anthropic")
        )

    assert factory.embedding_configs == []


async def test_dimension_mismatch_reports_both_values() -> None:
    """返回维度与配置不一致时携带实际值与配置值。"""
    factory = _FakeFactory(
        embedding_client=_FakeEmbeddingClient(vectors=[[0.0, 0.0]])
    )
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_embedding_input(dimension=3, api_key="sk"))

    assert outcome.status == "failure"
    assert outcome.failure is ModelFailureCategory.DIMENSION_MISMATCH
    assert outcome.actual_dimension == 2
    assert outcome.configured_dimension == 3


async def test_model_call_error_detail_is_passed_through() -> None:
    """适配器异常的分类与脱敏详情原样透传。"""
    factory = _FakeFactory(
        embedding_client=_FakeEmbeddingClient(
            error=ModelCallError(ModelFailureCategory.AUTH, "Invalid API-key")
        )
    )
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_embedding_input(api_key="sk"))

    assert outcome.failure is ModelFailureCategory.AUTH
    assert outcome.error_detail == "Invalid API-key"


async def test_timeout_returns_timeout_outcome(monkeypatch: pytest.MonkeyPatch) -> None:
    """客户端超过测试窗口时返回 timeout。"""
    monkeypatch.setattr(connectivity_module, "CONNECTIVITY_TIMEOUT_SECONDS", 0.01)
    factory = _FakeFactory(embedding_client=_FakeEmbeddingClient(delay=0.2))
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_embedding_input(api_key="sk"))

    assert outcome.status == "failure"
    assert outcome.failure is ModelFailureCategory.TIMEOUT


async def test_embedding_target_carries_dimension_and_llm_does_not() -> None:
    """Embedding 目标带维度，LLM 目标不含维度。"""
    factory = _FakeFactory()
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    await service.test(_embedding_input(api_key="sk"))
    await service.test(_llm_input(api_key="sk"))

    assert factory.embedding_configs[0].dimension == 3
    assert factory.chat_configs[0].dimension is None


async def test_target_repr_does_not_expose_api_key() -> None:
    """测试目标的 repr 不包含密钥。"""
    service = ConnectivityService(_FakeSettingsService(_settings()), _FakeFactory())

    target = service._build_target(_embedding_input())  # noqa: SLF001 - 直接校验快照

    assert "sk-saved-embedding" not in repr(target)
    assert target.api_key == "sk-saved-embedding"


async def test_llm_empty_content_is_success() -> None:
    """LLM 空文本仍判定成功并携带 empty_content。"""
    factory = _FakeFactory(
        chat_client=_FakeChatClient(result=ChatResult(text="", empty=True))
    )
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_llm_input(api_key="sk"))

    assert outcome.status == "success"
    assert outcome.empty_content is True


async def test_llm_failure_maps_error() -> None:
    """LLM 调用失败映射分类与详情。"""
    factory = _FakeFactory(
        chat_client=_FakeChatClient(
            error=ModelCallError(ModelFailureCategory.UNREACHABLE)
        )
    )
    service = ConnectivityService(_FakeSettingsService(_settings()), factory)

    outcome = await service.test(_llm_input(api_key="sk"))

    assert outcome.status == "failure"
    assert outcome.failure is ModelFailureCategory.UNREACHABLE
