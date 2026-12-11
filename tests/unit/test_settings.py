"""模型配置读写、完整性校验、密钥脱敏与持久化测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from klg_agent.core.config import EmbeddingSettings, LLMSettings, Settings
from klg_agent.core.paths import AppPaths


def _payload(api_key: str | None = None) -> dict:
    """构造一份完整的配置更新请求。"""
    embedding = {
        "provider": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "text-embedding-3-small",
        "dimension": 1536,
    }
    llm = {
        "provider": "openai_compatible",
        "base_url": "https://api.example.com/v1",
        "model": "gpt-4.1-mini",
    }
    if api_key is not None:
        embedding["api_key"] = api_key
        llm["api_key"] = f"{api_key}-llm" if api_key else ""
    return {"embedding": embedding, "llm": llm}


def _build_settings() -> Settings:
    """构造一份完整配置，供完整性规则单元测试使用。"""
    return Settings(
        embedding=EmbeddingSettings(
            provider="openai_compatible",
            base_url="https://api.example.com/v1",
            model="text-embedding-3-small",
            dimension=1536,
            api_key="sk-embedding",
        ),
        llm=LLMSettings(
            provider="openai_compatible",
            base_url="https://api.example.com/v1",
            model="gpt-4.1-mini",
            api_key="sk-llm",
        ),
    )


def test_read_settings_masks_api_key(client: TestClient) -> None:
    """读取配置时不返回密钥。"""
    response = client.get("/api/v1/settings")

    assert response.status_code == 200
    body = response.json()
    assert body["embedding"]["dimension"] == 1536
    assert body["embedding"]["api_key_configured"] is False
    assert "api_key" not in body["embedding"]
    assert "api_key" not in body["llm"]


def test_update_settings_persists_key_and_masks_response(
    client: TestClient,
    paths: AppPaths,
) -> None:
    """保存密钥后本地文件包含密钥，但接口响应不回显。"""
    secret = "sk-test-123456"
    response = client.put("/api/v1/settings", json=_payload(secret))

    assert response.status_code == 200
    assert secret not in response.text
    assert response.json()["embedding"]["api_key_configured"] is True
    assert response.json()["llm"]["api_key_configured"] is True

    config_text = paths.config_file.read_text(encoding="utf-8")
    assert secret in config_text
    assert oct(paths.config_file.stat().st_mode & 0o777) == "0o600"

    read_response = client.get("/api/v1/settings")
    assert secret not in read_response.text
    assert read_response.json()["embedding"]["api_key_configured"] is True


def test_update_without_key_keeps_existing_key(client: TestClient) -> None:
    """请求中省略 API Key 时保留已有密钥。"""
    client.put("/api/v1/settings", json=_payload("sk-keep-me"))

    response = client.put("/api/v1/settings", json=_payload())

    assert response.status_code == 200
    assert response.json()["embedding"]["api_key_configured"] is True
    assert response.json()["llm"]["api_key_configured"] is True


def test_empty_key_is_rejected_and_keeps_existing_key(
    client: TestClient,
    paths: AppPaths,
) -> None:
    """显式清空密钥会使配置不完整，保存被拒绝且原密钥保留。"""
    client.put("/api/v1/settings", json=_payload("sk-keep-me"))

    response = client.put("/api/v1/settings", json=_payload(""))

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "CONFIG_INCOMPLETE"
    assert body["error"]["details"]["missing"]["embedding"] == ["api_key"]
    assert body["error"]["details"]["missing"]["llm"] == ["api_key"]

    read_response = client.get("/api/v1/settings")
    assert read_response.json()["embedding"]["api_key_configured"] is True
    assert read_response.json()["llm"]["api_key_configured"] is True

    config_text = paths.config_file.read_text(encoding="utf-8")
    assert "sk-keep-me" in config_text


def test_incomplete_config_is_rejected_on_first_save(
    client: TestClient,
    paths: AppPaths,
) -> None:
    """首次保存未提供 API Key 时拒绝，不写入配置文件。"""
    response = client.put("/api/v1/settings", json=_payload())

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "CONFIG_INCOMPLETE"
    assert body["error"]["details"]["missing"] == {
        "embedding": ["api_key"],
        "llm": ["api_key"],
    }

    config_text = paths.config_file.read_text(encoding="utf-8")
    assert "text-embedding-3-small" not in config_text
    assert "gpt-4.1-mini" not in config_text


def test_missing_model_is_rejected_and_previous_config_kept(
    client: TestClient,
) -> None:
    """模型名称为空时拒绝保存，原配置保持不变。"""
    client.put("/api/v1/settings", json=_payload("sk-test"))

    payload = _payload("sk-test")
    payload["llm"]["model"] = "   "
    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "CONFIG_INCOMPLETE"
    assert body["error"]["details"]["missing"]["llm"] == ["model"]

    read_response = client.get("/api/v1/settings")
    assert read_response.json()["llm"]["model"] == "gpt-4.1-mini"


def test_partial_service_update_is_not_persisted(client: TestClient) -> None:
    """任一服务不完整时整次保存拒绝，不做部分保存。"""
    client.put("/api/v1/settings", json=_payload("sk-test"))

    payload = _payload("sk-test")
    payload["embedding"]["model"] = "text-embedding-3-large"
    payload["llm"]["model"] = ""
    payload["llm"].pop("api_key", None)
    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422

    read_response = client.get("/api/v1/settings")
    body = read_response.json()
    assert body["embedding"]["model"] == "text-embedding-3-small"
    assert body["llm"]["model"] == "gpt-4.1-mini"


def test_incomplete_error_does_not_expose_secret(client: TestClient) -> None:
    """不完整配置错误只返回字段名，不返回密钥值。"""
    secret = "sk-secret-should-not-leak"
    payload = _payload(secret)
    payload["llm"]["model"] = ""

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    assert secret not in response.text
    assert f"{secret}-llm" not in response.text


def test_invalid_provider_and_base_url_are_rejected(client: TestClient) -> None:
    """非法的 provider 字符与 Base URL 协议仍被拒绝。"""
    payload = _payload("sk-test")
    payload["embedding"]["provider"] = "bad provider"
    response = client.put("/api/v1/settings", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    payload = _payload("sk-test")
    payload["llm"]["base_url"] = "ftp://api.example.com/v1"
    response = client.put("/api/v1/settings", json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_empty_provider_is_saved_as_protocol_value(
    client: TestClient,
    paths: AppPaths,
) -> None:
    """供应商留空可保存，落盘时补齐为协议值。"""
    payload = _payload("sk-test")
    payload["embedding"]["provider"] = ""
    payload["llm"]["provider"] = ""

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["embedding"]["protocol"] == "openai_compatible"
    assert body["llm"]["protocol"] == "openai_compatible"
    config_text = paths.config_file.read_text(encoding="utf-8")
    assert "protocol: openai_compatible" in config_text


def test_protocol_is_persisted(client: TestClient, paths: AppPaths) -> None:
    """显式选择的协议写入配置文件并在读取时返回。"""
    payload = _payload("sk-test")
    payload["embedding"].update(
        protocol="dashscope_native",
        provider="aliyun",
        base_url="https://dashscope.aliyuncs.com/api/v1",
        model="qwen3.7-text-embedding",
    )

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 200
    assert response.json()["embedding"]["protocol"] == "dashscope_native"
    config_text = paths.config_file.read_text(encoding="utf-8")
    assert "protocol: dashscope_native" in config_text
    assert "provider: aliyun" in config_text


def test_legacy_payload_without_protocol_is_inferred(client: TestClient) -> None:
    """请求省略 protocol 时按 provider 推断。"""
    payload = _payload("sk-test")
    payload["llm"]["provider"] = "cohere"
    payload["llm"]["base_url"] = "https://api.cohere.com"

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 200
    assert response.json()["llm"]["protocol"] == "cohere_native"


def test_azure_requires_api_version(client: TestClient) -> None:
    """Azure OpenAI 缺少 API 版本时拒绝保存。"""
    payload = _payload("sk-test")
    payload["llm"].update(
        protocol="azure_openai",
        base_url="https://res.openai.azure.com",
        model="deployment",
    )

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_anthropic_embedding_is_rejected(client: TestClient) -> None:
    """Embedding 选择 Anthropic 时拒绝保存。"""
    payload = _payload("sk-test")
    payload["embedding"].update(
        protocol="anthropic",
        provider="anthropic",
        base_url="https://api.anthropic.com",
        model="claude",
    )

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_missing_service_fields_returns_ordered_fields() -> None:
    """完整性规则按服务与固定字段顺序返回缺失项。"""
    settings = _build_settings()
    assert settings.missing_service_fields() == {}

    settings.embedding.base_url = ""
    settings.embedding.model = "   "
    settings.embedding.api_key = ""
    settings.llm.api_key = ""

    assert settings.missing_service_fields() == {
        "embedding": ["base_url", "model", "api_key"],
        "llm": ["api_key"],
    }


def test_missing_service_fields_treats_whitespace_as_missing() -> None:
    """模型名称与密钥的纯空白值视为缺失。"""
    settings = _build_settings()
    settings.embedding.model = "   "
    settings.embedding.api_key = "  "

    assert settings.missing_service_fields()["embedding"] == ["model", "api_key"]


def test_invalid_dimension_is_rejected(client: TestClient) -> None:
    """向量维度必须为正整数。"""
    payload = _payload("sk-test")
    payload["embedding"]["dimension"] = 0

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
