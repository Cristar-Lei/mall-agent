from fastapi.testclient import TestClient

from app.main import app


def test_health_reports_agent_runtime():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "agent-service"
    assert body["agent_runtime"] == "ready"
    assert body["checks"]["agents_sdk"] == "ok"


def test_chat_is_unavailable_without_openai_key(monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(main_module.settings, "openai_api_key", None)
    with TestClient(app) as client:
        response = client.post("/v1/chat", json={"message": "帮我挑一台笔记本"})

    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]

