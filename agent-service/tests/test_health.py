from types import SimpleNamespace
from typing import Any

from agents import (
    OpenAIChatCompletionsModel,
    RawResponsesStreamEvent,
    RunItemStreamEvent,
)
from fastapi.testclient import TestClient

from app.agent import build_agent, build_welcome_agent
from app.chat.products import recommended_products
from app.config import load_settings
from app.llm import build_chat_model
from app.main import app, settings as runtime_settings
from app.tools import ShoppingContext


class MemoryCache:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.ttl_by_key: dict[str, int | None] = {}

    async def get_text(self, key: str) -> str | None:
        return self.values.get(key)

    async def set_text(
        self,
        key: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        self.values[key] = value
        self.ttl_by_key[key] = ttl_seconds

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)

    async def close(self) -> None:
        return None


class MemoryArchive:
    def __init__(self) -> None:
        self.items: dict[str, list[dict[str, Any]]] = {}
        self.metadata: dict[str, list[dict[str, Any]]] = {}
        self.revisions: dict[str, int] = {}
        self.turns: dict[str, dict[str, Any]] = {}
        self.folders: dict[int, set[str]] = {}

    async def ensure_schema(self) -> None:
        return None

    async def append_items(
        self,
        conversation_id: str,
        items: list[dict[str, Any]],
        *,
        metadata: dict[str, Any],
    ) -> int:
        self.items.setdefault(conversation_id, []).extend(items)
        histories = self.metadata.setdefault(conversation_id, [])
        merged = dict(histories[-1]) if histories else {}
        merged.update(metadata)
        histories.append(merged)
        self.revisions[conversation_id] = (
            self.revisions.get(conversation_id, 0) + 1
        )
        return self.revisions[conversation_id]

    async def get_revision(self, conversation_id: str) -> int:
        return self.revisions.get(conversation_id, 0)

    async def load_items(self, conversation_id: str) -> list[dict[str, Any]]:
        return list(self.items.get(conversation_id, []))

    async def pop_item(self, conversation_id: str) -> dict[str, Any] | None:
        values = self.items.get(conversation_id, [])
        return values.pop() if values else None

    async def get_conversation(
        self,
        conversation_id: str,
    ) -> dict[str, Any] | None:
        items = self.items.get(conversation_id)
        if items is None:
            return None
        histories = self.metadata.get(conversation_id, [])
        metadata = histories[-1] if histories else {}
        return {
            "conversation_id": conversation_id,
            "customer_id": int(metadata.get("customer_id", 0)),
            "item_count": len(items),
            "updated_at": None,
            "title": metadata.get("title"),
            "folder": metadata.get("folder"),
            "pinned_at": metadata.get("pinned_at"),
            "archived_at": metadata.get("archived_at"),
        }

    async def list_conversations(
        self,
        customer_id: int,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        conversations: list[dict[str, Any]] = []
        for conversation_id, items in self.items.items():
            histories = self.metadata.get(conversation_id, [])
            metadata = histories[-1] if histories else {}
            if int(metadata.get("customer_id", 0)) != customer_id:
                continue
            conversations.append(
                {
                    "conversation_id": conversation_id,
                    "customer_id": customer_id,
                    "item_count": len(items),
                    "updated_at": None,
                    "title": metadata.get("title"),
                    "folder": metadata.get("folder"),
                    "pinned_at": metadata.get("pinned_at"),
                    "archived_at": metadata.get("archived_at"),
                }
            )
        return conversations[:limit]

    async def update_conversation_metadata(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        conversation = await self.get_conversation(conversation_id)
        if (
            conversation is None
            or int(conversation.get("customer_id", 0)) != customer_id
        ):
            return None
        metadata = dict(self.metadata.get(conversation_id, [{}])[-1])
        if "title" in changes:
            metadata["title"] = changes["title"]
        if "folder" in changes:
            metadata["folder"] = changes["folder"]
        if "pinned" in changes:
            metadata["pinned_at"] = object() if changes["pinned"] else None
        if "archived" in changes:
            metadata["archived_at"] = object() if changes["archived"] else None
        self.metadata.setdefault(conversation_id, []).append(metadata)
        return {
            "conversation_id": conversation_id,
            "customer_id": customer_id,
            "title": str(metadata.get("title") or ""),
            "folder": metadata.get("folder"),
            "pinned": metadata.get("pinned_at") is not None,
            "archived": metadata.get("archived_at") is not None,
        }

    async def ensure_conversation(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        metadata: dict[str, Any],
        title: str | None = None,
    ) -> None:
        self.items.setdefault(conversation_id, [])
        histories = self.metadata.setdefault(conversation_id, [])
        if histories:
            return
        histories.append(
            {
                "customer_id": customer_id,
                "agent": metadata.get("agent", ""),
                "provider": metadata.get("provider", ""),
                "model": metadata.get("model", ""),
                "title": title,
            }
        )
        self.revisions.setdefault(conversation_id, 1)

    async def begin_turn(
        self,
        *,
        turn_id: str,
        conversation_id: str,
        customer_id: int,
        question: str,
    ) -> dict[str, Any]:
        existing = self.turns.get(turn_id)
        if existing is not None:
            return dict(existing)
        turn = {
            "_id": turn_id,
            "conversation_id": conversation_id,
            "customer_id": customer_id,
            "status": "pending",
            "question": question,
            "analysis": "",
            "answer": "",
            "products": [],
            "next_questions": [],
            "tool_calls": [],
            "error_detail": None,
        }
        self.turns[turn_id] = turn
        return dict(turn)

    async def update_turn(
        self,
        turn_id: str,
        *,
        status: str,
        analysis: str = "",
        answer: str = "",
        products: list[dict[str, Any]] | None = None,
        next_questions: list[str] | None = None,
        tool_calls: list[str] | None = None,
        error_detail: str | None = None,
    ) -> None:
        turn = self.turns[turn_id]
        turn.update(
            {
                "status": status,
                "analysis": analysis,
                "answer": answer,
                "products": products or [],
                "next_questions": next_questions or [],
                "tool_calls": tool_calls or [],
                "error_detail": error_detail,
            }
        )

    async def list_turns(
        self,
        conversation_id: str,
    ) -> list[dict[str, Any]]:
        return [
            dict(turn)
            for turn in self.turns.values()
            if turn["conversation_id"] == conversation_id
        ]

    async def mark_interrupted_turns(self) -> int:
        count = 0
        for turn in self.turns.values():
            if turn["status"] in {"pending", "streaming"}:
                turn["status"] = "failed"
                count += 1
        return count

    async def list_folders(self, customer_id: int) -> list[str]:
        return sorted(self.folders.get(customer_id, set()))

    async def create_folder(self, customer_id: int, name: str) -> None:
        self.folders.setdefault(customer_id, set()).add(name)

    async def delete_folder(self, customer_id: int, name: str) -> None:
        self.folders.get(customer_id, set()).discard(name)

    async def delete_conversation(self, conversation_id: str) -> None:
        self.items.pop(conversation_id, None)
        self.metadata.pop(conversation_id, None)
        self.revisions.pop(conversation_id, None)
        for turn_id in [
            key
            for key, turn in self.turns.items()
            if turn["conversation_id"] == conversation_id
        ]:
            self.turns.pop(turn_id, None)

    async def close(self) -> None:
        return None


def install_memory_storage(main_module, monkeypatch):
    cache = MemoryCache()
    archive = MemoryArchive()
    monkeypatch.setattr(
        main_module,
        "build_session_cache",
        lambda _settings: cache,
    )
    monkeypatch.setattr(
        main_module,
        "build_session_archive",
        lambda _settings: archive,
    )
    return cache, archive


def test_health_reports_agent_runtime(monkeypatch):
    import app.main as main_module

    install_memory_storage(main_module, monkeypatch)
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
session_cache:
  redis_url: redis://127.0.0.1:6379/0
session_archive:
  mongodb_url: mongodb://127.0.0.1:27017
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

    install_memory_storage(main_module, monkeypatch)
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
    install_memory_storage(main_module, monkeypatch)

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
    install_memory_storage(main_module, monkeypatch)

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


def test_delete_conversation_removes_archive_and_cache(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    cache, archive = install_memory_storage(main_module, monkeypatch)
    conversation_id = "test-delete-session"

    async def fake_run(
        starting_agent,
        input,
        *,
        context,
        session,
        run_config,
        max_turns,
    ):
        del starting_agent, context, run_config, max_turns
        await session.add_items(
            [
                {"role": "user", "content": input},
                {"role": "assistant", "content": "可删除回复"},
            ]
        )
        return SimpleNamespace(final_output="可删除回复")

    monkeypatch.setattr(
        agent_loop_module.Runner,
        "run",
        staticmethod(fake_run),
    )

    with TestClient(app) as client:
        chat_response = client.post(
            "/v1/chat",
            json={
                "message": "创建一条待删除会话",
                "conversation_id": conversation_id,
            },
        )
        delete_response = client.delete(
            f"/v1/conversations/{conversation_id}"
        )

    assert chat_response.status_code == 200
    assert conversation_id not in archive.items
    assert all(
        not key.endswith(f":session:{conversation_id}")
        for key in cache.values
    )
    assert delete_response.status_code == 204
    assert delete_response.content == b""


def test_conversation_history_restores_saved_turns(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(
        main_module.settings.model,
        "base_url",
        "https://example.test",
    )
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    install_memory_storage(main_module, monkeypatch)
    raw = (
        "<analysis>先比较性能和预算。</analysis>"
        "<result>推荐 **拯救者 Y7000P**。</result>"
        "<next_questions>- 哪款更便宜？</next_questions>"
    )

    async def fake_run(
        starting_agent,
        input,
        *,
        context,
        session,
        run_config,
        max_turns,
    ):
        del starting_agent, context, run_config, max_turns
        await session.add_items(
            [
                {"role": "user", "content": input},
                {
                    "role": "assistant",
                    "type": "message",
                    "id": "assistant-restored-1",
                    "content": [{"type": "output_text", "text": raw}],
                },
            ]
        )
        return SimpleNamespace(final_output=raw)

    monkeypatch.setattr(
        agent_loop_module.Runner,
        "run",
        staticmethod(fake_run),
    )
    conversation_id = "test-restore-history"

    with TestClient(app) as client:
        chat_response = client.post(
            "/v1/chat",
            json={
                "message": "预算 8000 元，主要写代码",
                "conversation_id": conversation_id,
                "turn_id": "turn-restore-1",
            },
        )
        list_response = client.get(
            "/v1/conversations",
            params={"customer_id": 1},
        )
        history_response = client.get(
            f"/v1/conversations/{conversation_id}",
            params={"customer_id": 1},
        )

    assert chat_response.status_code == 200
    assert list_response.status_code == 200
    assert list_response.json() == [
        {
            "conversation_id": conversation_id,
            "customer_id": 1,
            "first_message": "预算 8000 元，主要写代码",
            "turn_count": 1,
            "updated_at": "",
            "title": "预算 8000 元，主要写代码",
            "folder": None,
            "pinned": False,
            "archived": False,
        }
    ]
    assert history_response.status_code == 200
    body = history_response.json()
    assert body["conversation_id"] == conversation_id
    assert body["turns"] == [
        {
            "id": "turn-restore-1",
            "question": "预算 8000 元，主要写代码",
            "analysis": "先比较性能和预算。",
            "answer": "推荐 **拯救者 Y7000P**。",
            "products": [],
            "next_questions": ["哪款更便宜？"],
            "status": "completed",
            "error_detail": None,
        }
    ]


def test_completed_turn_retry_is_idempotent(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(
        main_module.settings.model,
        "base_url",
        "https://example.test",
    )
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    install_memory_storage(main_module, monkeypatch)
    calls = 0

    async def fake_run(
        starting_agent,
        input,
        *,
        context,
        session,
        run_config,
        max_turns,
    ):
        nonlocal calls
        del starting_agent, context, run_config, max_turns
        calls += 1
        answer = f"第 {calls} 次执行"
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
    payload = {
        "message": "网络重试不应该重复调用模型",
        "conversation_id": "test-idempotent-turn",
        "turn_id": "turn-idempotent-1",
    }

    with TestClient(app) as client:
        first = client.post("/v1/chat", json=payload)
        second = client.post("/v1/chat", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["answer"] == "第 1 次执行"
    assert second.json() == first.json()
    assert calls == 1


def test_conversation_metadata_is_persisted(monkeypatch):
    import app.main as main_module

    _cache, archive = install_memory_storage(main_module, monkeypatch)
    conversation_id = "metadata-test-1"
    archive.items[conversation_id] = [
        {"role": "user", "content": "原始问题"},
        {"role": "assistant", "content": "原始答案"},
    ]
    archive.metadata[conversation_id] = [
        {
            "customer_id": 1,
            "agent": "恩静",
            "provider": "test",
            "model": "test-model",
        }
    ]
    archive.revisions[conversation_id] = 1

    with TestClient(app) as client:
        update = client.patch(
            f"/v1/conversations/{conversation_id}",
            params={"customer_id": 1},
            json={
                "title": "重命名后的会话",
                "folder": "工作",
                "pinned": True,
                "archived": True,
            },
        )
        listing = client.get(
            "/v1/conversations",
            params={"customer_id": 1},
        )

    assert update.status_code == 200
    assert update.json() == {
        "conversation_id": conversation_id,
        "customer_id": 1,
        "title": "重命名后的会话",
        "folder": "工作",
        "pinned": True,
        "archived": True,
    }
    summary = next(
        item
        for item in listing.json()
        if item["conversation_id"] == conversation_id
    )
    assert summary["title"] == "重命名后的会话"
    assert summary["folder"] == "工作"
    assert summary["pinned"] is True
    assert summary["archived"] is True


def test_conversation_folders_are_persisted(monkeypatch):
    import app.main as main_module

    install_memory_storage(main_module, monkeypatch)

    with TestClient(app) as client:
        created = client.post(
            "/v1/conversation-folders",
            params={"customer_id": 1},
            json={"name": "工作"},
        )
        listed = client.get(
            "/v1/conversation-folders",
            params={"customer_id": 1},
        )
        deleted = client.delete(
            "/v1/conversation-folders",
            params={"customer_id": 1, "name": "工作"},
        )
        after_delete = client.get(
            "/v1/conversation-folders",
            params={"customer_id": 1},
        )

    assert created.status_code == 201
    assert created.json() == {"name": "工作"}
    assert listed.json() == ["工作"]
    assert deleted.status_code == 204
    assert after_delete.json() == []


def test_empty_conversation_metadata_can_be_created(monkeypatch):
    import app.main as main_module

    install_memory_storage(main_module, monkeypatch)
    conversation_id = "empty-chat-1"

    with TestClient(app) as client:
        created = client.put(
            f"/v1/conversations/{conversation_id}",
            params={"customer_id": 1},
            json={
                "title": "稍后再聊",
                "folder": "计划",
                "pinned": True,
            },
        )
        updated = client.patch(
            f"/v1/conversations/{conversation_id}",
            params={"customer_id": 1},
            json={"archived": True},
        )
        deleted = client.delete(
            f"/v1/conversations/{conversation_id}"
        )

    assert created.status_code == 200
    assert created.json()["title"] == "稍后再聊"
    assert created.json()["folder"] == "计划"
    assert created.json()["pinned"] is True
    assert updated.status_code == 200
    assert updated.json()["archived"] is True
    assert deleted.status_code == 204


def test_welcome_endpoint_generates_model_greeting(monkeypatch):
    import json

    import app.main as main_module
    from app import agent_loop as agent_loop_module

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    cache, _archive = install_memory_storage(main_module, monkeypatch)

    captured = {}
    call_count = 0

    async def fake_run(starting_agent, input, *, run_config, max_turns):
        nonlocal call_count
        call_count += 1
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
        cached_response = client.post(
            "/v1/welcome",
            json={"variation": "variation-12345678", "conversation_id": "welcome-test"},
        )

    assert response.status_code == 200
    assert response.json()["greeting"] == "嗨，我是恩静。今天想从哪个需求开始聊？"
    assert response.json()["cold_start_questions"] == [
        "帮我挑一台适合写代码的笔记本",
        "预算 8000 元，偶尔玩 3A 游戏，怎么选？",
    ]
    assert response.json()["agent"] == runtime_settings.agent.name
    assert captured["agent"] == "恩静 · 开场白"
    assert captured["max_turns"] == 1
    assert cached_response.status_code == 200
    assert cached_response.json() == response.json()
    assert call_count == 1
    assert cache.ttl_by_key
    assert all(
        ttl == main_module.settings.session_cache.welcome_ttl_seconds
        for ttl in cache.ttl_by_key.values()
    )
    cached_payload = json.loads(next(iter(cache.values.values())))
    assert cached_payload["cold_start_questions"] == response.json()[
        "cold_start_questions"
    ]
    assert "切入角度" in captured["prompt"]
    assert "variation-12345678" not in captured["prompt"]


def test_welcome_retries_empty_model_response_with_larger_budget(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module
    from agents.exceptions import ModelBehaviorError

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    install_memory_storage(main_module, monkeypatch)

    calls = []

    async def fake_run(starting_agent, input, *, run_config, max_turns):
        del starting_agent, input, max_turns
        settings = run_config.model_settings
        calls.append((settings.max_tokens, settings.temperature))
        if len(calls) == 1:
            raise ModelBehaviorError(
                "finish_reason='length' but produced no assistant text"
            )
        return SimpleNamespace(final_output="你好，我是恩静。想先聊预算还是用途？")

    monkeypatch.setattr(agent_loop_module.Runner, "run", staticmethod(fake_run))

    with TestClient(app) as client:
        response = client.post(
            "/v1/welcome",
            json={
                "variation": "variation-retry-12345678",
                "conversation_id": "welcome-retry-test",
            },
        )

    assert response.status_code == 200
    assert response.json()["greeting"] == "你好，我是恩静。想先聊预算还是用途？"
    assert len(response.json()["cold_start_questions"]) == 2
    assert len(calls) == 2
    assert all(512 <= max_tokens <= 1024 for max_tokens, _ in calls)
    assert calls[0][1] == 0.95
    assert calls[1][1] == 0.4


def test_welcome_uses_positive_fallback_after_model_failures(monkeypatch):
    import app.main as main_module
    from app import agent_loop as agent_loop_module
    from agents.exceptions import ModelBehaviorError

    monkeypatch.setattr(main_module.settings.model, "api_key", "test-key")
    monkeypatch.setattr(main_module.settings.model, "base_url", "https://example.test")
    monkeypatch.setattr(main_module.settings.model, "name", "test-model")
    install_memory_storage(main_module, monkeypatch)

    calls = 0

    async def fake_run(starting_agent, input, *, run_config, max_turns):
        nonlocal calls
        del starting_agent, input, run_config, max_turns
        calls += 1
        raise ModelBehaviorError(
            "finish_reason='length' but produced no assistant text"
        )

    monkeypatch.setattr(agent_loop_module.Runner, "run", staticmethod(fake_run))

    with TestClient(app) as client:
        response = client.post(
            "/v1/welcome",
            json={
                "variation": "variation-fallback-12345678",
                "conversation_id": "welcome-fallback-test",
            },
        )

    assert response.status_code == 200
    assert "恩静" in response.json()["greeting"]
    assert "失败" not in response.json()["greeting"]
    assert "没有生成成功" not in response.json()["greeting"]
    assert len(response.json()["cold_start_questions"]) == 2
    assert calls == 2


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

    products = recommended_products(answer, context)

    assert [product.name for product in products] == list(reversed(names))

