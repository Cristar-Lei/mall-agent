from types import SimpleNamespace

from agents import OpenAIChatCompletionsModel
from fastapi.testclient import TestClient

from app.agent import build_agent
from app.config import load_settings
from app.llm import build_chat_model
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
    assert body["provider"] == "deepseek"
    assert body["model"] == "deepseek-chat"


def test_yaml_configuration_expands_secret_placeholder(monkeypatch, tmp_path):
    config = tmp_path / "agent.yaml"
    config.write_text(
        """
model:
  provider: deepseek
  name: deepseek-test
  base_url: https://example.test
  api_key: ${TEST_DEEPSEEK_KEY}
runtime:
  history_db_path: ":memory:"
""".strip(),
        encoding="utf-8",
    )
    monkeypatch.setenv("TEST_DEEPSEEK_KEY", "test-secret")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    settings = load_settings(config)

    assert settings.model.provider == "deepseek"
    assert settings.model.name == "deepseek-test"
    assert settings.model.base_url == "https://example.test"
    assert settings.model.api_key == "test-secret"
    assert settings.model_configured is True


def test_agent_uses_markdown_prompt_and_registered_tools():
    settings = load_settings()
    prompt = settings.resolve_prompt_path().read_text(encoding="utf-8").strip()

    agent = build_agent(settings)

    assert agent.instructions == prompt
    assert [tool.name for tool in agent.tools] == [
        "search_products",
        "get_product_details",
        "list_orders",
    ]


def test_llm_http_model_is_built_in_api_adapter():
    settings = load_settings()

    model = build_chat_model(settings.model)

    assert isinstance(model, OpenAIChatCompletionsModel)


def test_chat_is_unavailable_without_model_key(monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(main_module.settings.model, "api_key", None)
    with TestClient(app) as client:
        response = client.post("/v1/chat", json={"message": "帮我挑一台笔记本"})

    assert response.status_code == 503
    assert "DEEPSEEK_API_KEY" in response.json()["detail"]


def test_chat_reuses_conversation_history(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.runtime, "history_db_path", ":memory:")

    async def fake_run(
        starting_agent,
        input,
        *,
        context,
        session,
        run_config,
        max_turns,
    ):
        previous = await session.get_items()
        answer = f"history={len(previous)}; message={input}"
        await session.add_items(
            [
                {"role": "user", "content": input},
                {"role": "assistant", "content": answer},
            ]
        )
        return SimpleNamespace(final_output=answer)

    monkeypatch.setattr(
        agent_loop_module.Runner,
        "run",
        staticmethod(fake_run),
    )
    conversation_id = "test-multi-turn"

    with TestClient(app) as client:
        first = client.post(
            "/v1/chat",
            json={
                "message": "预算 8000 元，主要写代码",
                "conversation_id": conversation_id,
            },
        )
        second = client.post(
            "/v1/chat",
            json={
                "message": "再给我便宜一点的",
                "conversation_id": conversation_id,
            },
        )

    assert first.status_code == 200
    assert first.json()["conversation_id"] == conversation_id
    assert "history=0" in first.json()["answer"]
    assert second.status_code == 200
    assert "history=2" in second.json()["answer"]
    assert second.json()["provider"] == "deepseek"

