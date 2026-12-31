from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest

from app.storage import (
    CachedPersistentSession,
    ContentCache,
    SessionCacheUnavailable,
    migrate_legacy_sqlite,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class FakeCache:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.ttl_by_key: dict[str, int | None] = {}
        self.unavailable = False

    async def get_text(self, key: str) -> str | None:
        if self.unavailable:
            raise SessionCacheUnavailable("test outage")
        return self.values.get(key)

    async def set_text(
        self,
        key: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        if self.unavailable:
            raise SessionCacheUnavailable("test outage")
        self.values[key] = value
        self.ttl_by_key[key] = ttl_seconds

    async def delete(self, key: str) -> None:
        if self.unavailable:
            raise SessionCacheUnavailable("test outage")
        self.values.pop(key, None)


class FakeArchive:
    def __init__(self) -> None:
        self.items: dict[str, list[dict[str, Any]]] = {}
        self.writes: list[tuple[str, list[dict[str, Any]]]] = []
        self.revisions: dict[str, int] = {}
        self.metadata: list[dict[str, Any]] = []

    async def append_items(
        self,
        conversation_id: str,
        items: list[dict[str, Any]],
        *,
        metadata: dict[str, Any],
    ) -> int:
        copied = [dict(item) for item in items]
        self.items.setdefault(conversation_id, []).extend(copied)
        self.writes.append((conversation_id, copied))
        self.metadata.append(dict(metadata))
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

    async def delete_conversation(self, conversation_id: str) -> None:
        self.items.pop(conversation_id, None)
        self.revisions.pop(conversation_id, None)


def build_session(cache: FakeCache, archive: FakeArchive):
    return CachedPersistentSession(
        "conversation-1",
        cache=cache,
        archive=archive,  # type: ignore[arg-type]
        cache_key="test:session:conversation-1",
        metadata={
            "customer_id": 1,
            "agent": "恩静",
            "provider": "test",
            "model": "test-model",
        },
        history_limit=2,
    )


@pytest.mark.anyio
async def test_session_cache_is_rebuilt_from_archive_without_ttl():
    cache = FakeCache()
    archive = FakeArchive()
    session = build_session(cache, archive)

    await session.add_items(
        [
            {"role": "user", "content": "第一条"},
            {"role": "assistant", "content": "第二条"},
        ]
    )

    assert archive.items["conversation-1"] == [
        {"role": "user", "content": "第一条"},
        {"role": "assistant", "content": "第二条"},
    ]
    assert cache.ttl_by_key["test:session:conversation-1"] is None

    cache.values.clear()
    restored = await session.get_items()

    assert restored == archive.items["conversation-1"]
    cached = json.loads(cache.values["test:session:conversation-1"])
    assert cached == {
        "revision": 1,
        "items": archive.items["conversation-1"],
    }


@pytest.mark.anyio
async def test_session_rebuilds_stale_cache_after_incomplete_write():
    cache = FakeCache()
    archive = FakeArchive()
    session = build_session(cache, archive)
    await session.add_items([{"role": "user", "content": "缓存中的第一条"}])

    # Simulate a crash after MongoDB accepted the next batch but before Redis
    # was refreshed. The next reader must notice the revision gap.
    await archive.append_items(
        "conversation-1",
        [{"role": "assistant", "content": "只在永久归档中的第二条"}],
        metadata={},
    )
    restored = await session.get_items()

    assert restored == [
        {"role": "user", "content": "缓存中的第一条"},
        {"role": "assistant", "content": "只在永久归档中的第二条"},
    ]
    cached = json.loads(cache.values["test:session:conversation-1"])
    assert cached["revision"] == 2
    assert cached["items"] == restored


@pytest.mark.anyio
async def test_session_remains_available_during_redis_outage():
    cache = FakeCache()
    archive = FakeArchive()
    archive.items["conversation-1"] = [
        {"role": "user", "content": "已经永久保存"}
    ]
    cache.unavailable = True
    session = build_session(cache, archive)

    loaded = await session.get_items()
    await session.add_items(
        [{"role": "assistant", "content": "不依赖 Redis 的回复"}]
    )

    assert loaded == [{"role": "user", "content": "已经永久保存"}]
    assert len(archive.items["conversation-1"]) == 2


@pytest.mark.anyio
async def test_content_cache_reuses_value_for_configured_ttl():
    cache = FakeCache()
    content_cache = ContentCache(cache, "my-mall:agent")  # type: ignore[arg-type]
    calls = 0

    async def loader() -> str:
        nonlocal calls
        calls += 1
        return "你好，想先聊哪类商品？"

    key = content_cache.key("welcome", "fingerprint", 0)
    first = await content_cache.get_or_create(
        key,
        loader,
        ttl_seconds=3600,
    )
    second = await content_cache.get_or_create(
        key,
        loader,
        ttl_seconds=3600,
    )

    assert first == second
    assert calls == 1
    assert cache.ttl_by_key[key] == 3600


@pytest.mark.anyio
async def test_legacy_sqlite_migration_is_idempotent(tmp_path):
    legacy_path = tmp_path / "conversations.sqlite3"
    connection = sqlite3.connect(legacy_path)
    connection.execute(
        """
        CREATE TABLE agent_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            message_data TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    connection.executemany(
        "INSERT INTO agent_messages(session_id, message_data) VALUES (?, ?)",
        [
            (
                "legacy-session",
                json.dumps(
                    {"role": "user", "content": "旧会话问题"},
                    ensure_ascii=False,
                ),
            ),
            (
                "legacy-session",
                json.dumps(
                    {"role": "assistant", "content": "旧会话回答"},
                    ensure_ascii=False,
                ),
            ),
            ("legacy-session", "{invalid json"),
        ],
    )
    connection.commit()
    connection.close()
    archive = FakeArchive()
    metadata = {
        "agent": "恩静",
        "provider": "test",
        "model": "test-model",
    }

    first = await migrate_legacy_sqlite(
        legacy_path,
        archive,  # type: ignore[arg-type]
        metadata=metadata,
    )
    second = await migrate_legacy_sqlite(
        legacy_path,
        archive,  # type: ignore[arg-type]
        metadata=metadata,
    )

    assert first.imported_conversations == 1
    assert first.imported_items == 2
    assert first.invalid_items == 1
    assert second.imported_conversations == 0
    assert second.skipped_conversations == 1
    assert len(archive.items["legacy-session"]) == 2
    assert archive.metadata == [
        {
            **metadata,
            "customer_id": 0,
        }
    ]
