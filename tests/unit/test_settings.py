"""模型配置读写、密钥脱敏与持久化测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient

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


def test_empty_key_clears_existing_key(client: TestClient) -> None:
    """显式提交空字符串时清空密钥。"""
    client.put("/api/v1/settings", json=_payload("sk-clear-me"))

    response = client.put("/api/v1/settings", json=_payload(""))

    assert response.status_code == 200
    assert response.json()["embedding"]["api_key_configured"] is False
    assert response.json()["llm"]["api_key_configured"] is False


def test_invalid_dimension_is_rejected(client: TestClient) -> None:
    """向量维度必须为正整数。"""
    payload = _payload()
    payload["embedding"]["dimension"] = 0

    response = client.put("/api/v1/settings", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
