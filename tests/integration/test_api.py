"""健康检查、配置读取与占位路由测试。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_reports_ok(client: TestClient) -> None:
    """健康检查返回数据库与版本信息，且不泄漏密钥。"""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["embedding_configured"] is False
    assert body["llm_configured"] is False
    assert "api_key" not in response.text


def test_documents_list_is_empty(client: TestClient) -> None:
    """文档列表在空库上返回真实空列表。"""
    response = client.get("/api/v1/documents")

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["active_import_id"] is None


def test_chat_and_conversations_are_placeholder(client: TestClient) -> None:
    """对话与会话接口在 v1 返回统一 501 错误。"""
    chat_response = client.post("/api/v1/documents/doc-1/chat")
    conversation_response = client.get("/api/v1/conversations")

    assert chat_response.status_code == 501
    assert chat_response.json()["error"]["code"] == "NOT_IMPLEMENTED"
    assert conversation_response.status_code == 501


def test_evaluations_are_placeholder(client: TestClient) -> None:
    """评估接口在 v1 返回统一 501 错误。"""
    response = client.post("/api/v1/evaluations/runs")

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"
