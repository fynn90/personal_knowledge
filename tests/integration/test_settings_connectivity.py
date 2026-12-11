"""连通测试接口：200/422、协议校验、结论载荷与密钥不泄漏。"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi.testclient import TestClient

from klg_agent.api.app import create_app
from klg_agent.container import ContainerOverrides, build_container
from klg_agent.core.paths import AppPaths
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from tests.support import FakeModelClientFactory, seed_settings


@contextmanager
def _client(
    paths: AppPaths,
    factory: FakeModelClientFactory,
    *,
    seed: bool = True,
) -> Iterator[TestClient]:
    """构建注入假协议工厂的测试客户端。"""
    if seed:
        seed_settings(paths)
    container = build_container(
        paths, ContainerOverrides(model_client_factory=factory)
    )
    app = create_app(container)
    with TestClient(app) as test_client:
        yield test_client


def _embedding_payload(**overrides: object) -> dict[str, object]:
    """构造 Embedding 测试请求。"""
    payload: dict[str, object] = {
        "service": "embedding",
        "protocol": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "test-embedding",
        "dimension": 8,
    }
    payload.update(overrides)
    return payload


def _llm_payload(**overrides: object) -> dict[str, object]:
    """构造 LLM 测试请求。"""
    payload: dict[str, object] = {
        "service": "llm",
        "protocol": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "test-llm",
    }
    payload.update(overrides)
    return payload


def test_embedding_test_uses_saved_key_and_returns_success(paths: AppPaths) -> None:
    """省略密钥时使用已保存密钥，结论为 success。"""
    factory = FakeModelClientFactory()
    with _client(paths, factory) as client:
        response = client.post("/api/v1/settings/connectivity-test", json=_embedding_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["failure"] is None
    assert body["configured_dimension"] is None
    assert body["actual_dimension"] is None
    assert factory.embedding_configs[-1].api_key == "sk-embedding"
    assert factory.embedding_configs[-1].protocol == "openai_compatible"


def test_missing_key_returns_422_without_creating_client(paths: AppPaths) -> None:
    """请求与已保存配置都没有密钥时返回 422，且不创建客户端。"""
    factory = FakeModelClientFactory()
    with _client(paths, factory, seed=False) as client:
        response = client.post("/api/v1/settings/connectivity-test", json=_embedding_payload())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONFIG_INCOMPLETE"
    assert factory.embedding_configs == []


def test_protocol_field_validation(paths: AppPaths) -> None:
    """缺维度、LLM 带维度、Anthropic Embedding、Azure 缺版本、非法 URL 均返回 422。"""
    factory = FakeModelClientFactory()
    with _client(paths, factory) as client:
        cases = [
            _embedding_payload(dimension=None),
            _llm_payload(dimension=8),
            _embedding_payload(protocol="anthropic", provider="anthropic"),
            _embedding_payload(protocol="azure_openai", base_url="https://r.openai.azure.com"),
            _embedding_payload(base_url="ftp://api.example.com"),
        ]
        responses = [
            client.post("/api/v1/settings/connectivity-test", json=payload)
            for payload in cases
        ]

    assert [response.status_code for response in responses] == [422] * 5
    assert all(
        response.json()["error"]["code"] == "VALIDATION_ERROR" for response in responses
    )


def test_failure_outcome_is_returned_with_200(paths: AppPaths) -> None:
    """失败结论仍返回 200，并携带分类与脱敏详情。"""
    factory = FakeModelClientFactory()
    factory.embedding_error = ModelCallError(
        ModelFailureCategory.AUTH, "Invalid API-key provided."
    )
    with _client(paths, factory) as client:
        response = client.post("/api/v1/settings/connectivity-test", json=_embedding_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "failure"
    assert body["failure"] == "auth"
    assert body["error_detail"] == "Invalid API-key provided."


def test_dimension_mismatch_reports_both_values(paths: AppPaths) -> None:
    """配置维度与假客户端返回维度不一致时返回两个值。"""
    factory = FakeModelClientFactory()
    factory.embedding_dimension = 8
    with _client(paths, factory) as client:
        response = client.post(
            "/api/v1/settings/connectivity-test",
            json=_embedding_payload(dimension=16),
        )

    body = response.json()
    assert body["status"] == "failure"
    assert body["failure"] == "dimension_mismatch"
    assert body["actual_dimension"] == 8
    assert body["configured_dimension"] == 16


def test_response_does_not_leak_keys(paths: AppPaths) -> None:
    """响应不包含请求密钥或已保存密钥。"""
    factory = FakeModelClientFactory()
    with _client(paths, factory) as client:
        response = client.post(
            "/api/v1/settings/connectivity-test",
            json=_embedding_payload(api_key="sk-request-secret"),
        )

    assert response.status_code == 200
    assert "sk-request-secret" not in response.text
    assert "sk-embedding" not in response.text


def test_test_does_not_modify_config_file(paths: AppPaths) -> None:
    """测试前后配置文件内容不变。"""
    factory = FakeModelClientFactory()
    with _client(paths, factory) as client:
        before = paths.config_file.read_text(encoding="utf-8")
        client.post("/api/v1/settings/connectivity-test", json=_embedding_payload())
        after = paths.config_file.read_text(encoding="utf-8")

    assert after == before


def test_all_protocols_create_matching_client(paths: AppPaths) -> None:
    """六种协议都能通过校验并按 protocol 创建客户端。"""
    factory = FakeModelClientFactory()
    embedding_protocols = [
        "openai_compatible",
        "azure_openai",
        "dashscope_native",
        "cohere_native",
        "gemini_native",
    ]
    llm_protocols = [*embedding_protocols, "anthropic"]
    with _client(paths, factory) as client:
        for protocol in embedding_protocols:
            response = client.post(
                "/api/v1/settings/connectivity-test",
                json=_embedding_payload(
                    protocol=protocol,
                    base_url=(
                        "https://r.openai.azure.com"
                        if protocol == "azure_openai"
                        else "https://api.example.com/v1"
                    ),
                    api_version="2024-10-21" if protocol == "azure_openai" else "",
                    provider="",
                ),
            )
            assert response.status_code == 200, response.text
            assert factory.embedding_configs[-1].protocol == protocol
        for protocol in llm_protocols:
            response = client.post(
                "/api/v1/settings/connectivity-test",
                json=_llm_payload(
                    protocol=protocol,
                    base_url=(
                        "https://r.openai.azure.com"
                        if protocol == "azure_openai"
                        else "https://api.example.com/v1"
                    ),
                    api_version="2024-10-21" if protocol == "azure_openai" else "",
                    provider="",
                ),
            )
            assert response.status_code == 200, response.text
            assert factory.chat_configs[-1].protocol == protocol
