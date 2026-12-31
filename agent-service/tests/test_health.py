from types import SimpleNamespace

from agents import (
    OpenAIChatCompletionsModel,
    RawResponsesStreamEvent,
    RunItemStreamEvent,
)
from fastapi.testclient import TestClient

from app.agent import build_agent, build_welcome_agent
from app.api.chat_controller import ChatController
from app.config import load_settings
from app.llm import build_chat_model
from app.main import app, settings as runtime_settings
from app.tools import ShoppingContext


def test_health_reports_agent_runtime():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "agent-service"
    assert body["agent_runtime"] == "ready"
    assert body["checks"]["agents_sdk"] == "ok"
    assert body["provider"] == runtime_settings.model.provider
    assert body["model"] == runtime_settings.model.name


def test_yaml_configuration_loads_model_key_from_file(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(
        """
model:
  provider: custom-provider
  name: custom-chat
  base_url: https://example.test
  api_key: test-secret-from-yaml
runtime:
  history_db_path: ":memory:"
""".strip(),
        encoding="utf-8",
    )

    settings = load_settings(config)

    assert settings.model.provider == "custom-provider"
    assert settings.model.name == "custom-chat"
    assert settings.model.base_url == "https://example.test"
    assert settings.model.api_key == "test-secret-from-yaml"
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


def test_welcome_agent_uses_markdown_prompt_without_tools():
    settings = load_settings()
    prompt = settings.resolve_welcome_prompt_path().read_text(encoding="utf-8").strip()

    agent = build_welcome_agent(settings)

    assert agent.instructions == prompt
    assert agent.name == "恩静 · 开场白"
    assert agent.tools == []


def test_llm_http_model_is_built_in_api_adapter():
    settings = load_settings()

    model = build_chat_model(settings.model)

    assert isinstance(model, OpenAIChatCompletionsModel)


def test_chat_is_unavailable_without_model_key(monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(main_module.settings.model, "api_key", None)
    with TestClient(app) as client:
        response = client.post("/v1/chat", json={"message": "帮我挑一台笔记本"})
        stream_response = client.post(
            "/v1/chat/stream",
            json={"message": "帮我挑一台笔记本"},
        )

    assert response.status_code == 503
    assert "make config-ui" in response.json()["detail"]
    assert stream_response.status_code == 503
    assert "make config-ui" in stream_response.json()["detail"]


def test_chat_reuses_conversation_history(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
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
    assert second.json()["provider"] == main_module.settings.model.provider


def test_chat_stream_emits_sse_deltas_before_done(monkeypatch):
    import json

    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    monkeypatch.setattr(main_module.settings.runtime, "history_db_path", ":memory:")

    raw = (
        "<analysis>我会重点比较性能。</analysis>"
        "<result>推荐 **拯救者 Y7000P**。</result>"
        "<next_questions>- 哪款更便宜？</next_questions>"
    )
    chunks = [raw[index : index + 7] for index in range(0, len(raw), 7)]

    class FakeStreamedResult:
        final_output = raw
        is_complete = False

        async def stream_events(self):
            yield RawResponsesStreamEvent(
                data=SimpleNamespace(type="response.created")
            )
            yield RawResponsesStreamEvent(
                data=SimpleNamespace(type="response.completed")
            )
            yield RunItemStreamEvent(
                name="tool_called",
                item=SimpleNamespace(
                    tool_name="search_products",
                    call_id="call-search-1",
                ),
            )
            yield RunItemStreamEvent(
                name="tool_output",
                item=SimpleNamespace(
                    call_id="call-search-1",
                    output='{"count":4,"products":[]}',
                ),
            )
            yield RawResponsesStreamEvent(
                data=SimpleNamespace(type="response.created")
            )
            for chunk in chunks:
                yield RawResponsesStreamEvent(
                    data=SimpleNamespace(
                        type="response.output_text.delta",
                        delta=chunk,
                    )
                )
            yield RawResponsesStreamEvent(
                data=SimpleNamespace(type="response.completed")
            )
            self.is_complete = True

    def fake_run_streamed(
        starting_agent,
        input,
        *,
        context,
        session,
        run_config,
        max_turns,
    ):
        return FakeStreamedResult()

    monkeypatch.setattr(
        agent_loop_module.Runner,
        "run_streamed",
        staticmethod(fake_run_streamed),
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/stream",
            json={
                "message": "预算 8000 元，主要写代码",
                "conversation_id": "test-stream-chat",
            },
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"

    events = []
    event_name = ""
    for line in response.text.splitlines():
        if line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            events.append((event_name, json.loads(line.split(":", 1)[1].strip())))

    assert events[0][0] == "meta"
    assert events[0][1]["conversation_id"] == "test-stream-chat"
    assert any(name == "delta" for name, _ in events)
    assert events[-1][0] == "done"

    step_events = [
        (name, data)
        for name, data in events
        if name in {"step.started", "step.completed", "step.failed"}
    ]
    assert step_events == [
        ("step.started", {"id": "model-1", "label": "正在理解你的需求"}),
        ("step.completed", {"id": "model-1", "label": "已完成需求理解"}),
        ("step.started", {"id": "tool-1", "label": "正在检索商品"}),
        ("step.completed", {"id": "tool-1", "label": "已完成商品检索"}),
        ("step.started", {"id": "model-2", "label": "正在综合查询结果"}),
        ("step.completed", {"id": "model-2", "label": "已完成查询结果综合"}),
    ]
    assert all(
        "search_products" not in data["label"]
        for _, data in step_events
    )

    analysis = "".join(
        data["delta"]
        for name, data in events
        if name == "delta" and data["channel"] == "analysis"
    )
    answer = "".join(
        data["delta"]
        for name, data in events
        if name == "delta" and data["channel"] == "answer"
    )
    assert analysis == "我会重点比较性能。"
    assert answer == "推荐 **拯救者 Y7000P**。"
    assert events[-1][1]["answer"] == "推荐 **拯救者 Y7000P**。"
    assert events[-1][1]["next_questions"] == ["哪款更便宜？"]
    assert events[-1][1]["tool_calls"] == ["search_products"]


def test_welcome_endpoint_generates_model_greeting(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")

    captured = {}

    async def fake_run(starting_agent, input, *, run_config, max_turns):
        captured["agent"] = starting_agent.name
        captured["prompt"] = input
        captured["max_turns"] = max_turns
        return SimpleNamespace(final_output="嗨，我是恩静。今天想从哪个需求开始聊？")

    monkeypatch.setattr(agent_loop_module.Runner, "run", staticmethod(fake_run))

    with TestClient(app) as client:
        response = client.post(
            "/v1/welcome",
            json={"variation": "variation-12345678", "conversation_id": "welcome-test"},
        )

    assert response.status_code == 200
    assert response.json()["greeting"] == "嗨，我是恩静。今天想从哪个需求开始聊？"
    assert response.json()["agent"] == runtime_settings.agent.name
    assert captured["agent"] == "恩静 · 开场白"
    assert captured["max_turns"] == 1
    assert "variation-12345678" in captured["prompt"]


def test_recommended_products_are_not_capped_at_three():
    context = ShoppingContext(customer_id=1)
    names = [f"测试电脑 {index}" for index in range(1, 7)]
    for index, name in enumerate(names, start=1):
        context.remember_product(
            {
                "id": index,
                "category_id": 1,
                "sku": f"TEST-{index}",
                "name": name,
                "brand": "测试品牌",
                "summary": None,
                "price": "6999.00",
                "currency": "CNY",
                "cpu": "i7",
                "gpu": "RTX 4060",
                "memory_gb": 16,
                "storage_gb": 1024,
                "screen_description": "16 英寸 2.5K",
                "recommendation_label": "测试",
                "recommendation_reason": "测试推荐",
                "status": "active",
                "images": [],
            }
        )
    answer = "、".join(reversed(names))

    products = ChatController._recommended_products(answer, context)

    assert [product.name for product in products] == list(reversed(names))

