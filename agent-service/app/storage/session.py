from __future__ import annotations

import json
import logging
from typing import Any

from agents import SessionSettings

from .archive import MongoConversationArchive
from .cache import SessionCacheUnavailable

logger = logging.getLogger(__name__)


class CachedPersistentSession:
    """Agents SDK session with Redis read-through and MongoDB durable writes.

    MongoDB is written before the hot cache is updated. A cache miss always
    rebuilds from MongoDB, so eviction, restart, or Redis loss cannot remove
    user history or send an incomplete context to the model.
    """

    def __init__(
        self,
        session_id: str,
        *,
        cache: Any,
        archive: MongoConversationArchive,
        cache_key: str,
        metadata: dict[str, Any],
        history_limit: int,
    ) -> None:
        self.session_id = session_id
        self.session_settings = SessionSettings(limit=history_limit)
        self._cache = cache
        self._archive = archive
        self._cache_key = cache_key
        self._metadata = metadata

    async def _read_cache(
        self,
    ) -> tuple[bool, int, list[dict[str, Any]]]:
        try:
            payload = await self._cache.get_text(self._cache_key)
        except SessionCacheUnavailable:
            logger.warning(
                "Session cache read unavailable; loading from MongoDB conv=%s",
                self.session_id,
            )
            return False, 0, []
        if payload is None:
            return False, 0, []
        try:
            cached = json.loads(payload)
        except (TypeError, ValueError):
            logger.warning(
                "Session cache payload was invalid; rebuilding conv=%s",
                self.session_id,
            )
            return False, 0, []
        if not isinstance(cached, dict):
            return False, 0, []
        revision = cached.get("revision")
        items = cached.get("items")
        if (
            not isinstance(revision, int)
            or revision < 1
            or not isinstance(items, list)
            or not all(
                isinstance(item, dict) for item in items
            )
        ):
            return False, 0, []
        return True, revision, items

    async def _write_cache(
        self,
        revision: int,
        items: list[dict[str, Any]],
    ) -> None:
        try:
            await self._cache.set_text(
                self._cache_key,
                json.dumps(
                    {"revision": revision, "items": items},
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            )
        except SessionCacheUnavailable:
            logger.warning(
                "Session cache write unavailable; MongoDB remains authoritative conv=%s",
                self.session_id,
            )

    async def get_items(
        self,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        archive_revision = await self._archive.get_revision(self.session_id)
        cache_hit, cached_revision, items = await self._read_cache()
        if (
            not cache_hit
            or archive_revision == 0
            or cached_revision != archive_revision
        ):
            items = await self._archive.load_items(self.session_id)
            if archive_revision > 0:
                await self._write_cache(archive_revision, items)
            else:
                await self._delete_cache()

        effective_limit = (
            limit
            if limit is not None
            else self.session_settings.limit
        )
        if effective_limit is None:
            return items
        if effective_limit <= 0:
            return []
        return items[-effective_limit:]

    async def add_items(self, items: list[dict[str, Any]]) -> None:
        normalized = [
            json.loads(
                json.dumps(
                    item,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
            for item in items
        ]
        if not normalized:
            return

        archive_revision = await self._archive.append_items(
            self.session_id,
            normalized,
            metadata=self._metadata,
        )

        cache_hit, cached_revision, cached = await self._read_cache()
        if cache_hit and cached_revision == archive_revision - 1:
            cached.extend(normalized)
        else:
            cached = await self._archive.load_items(self.session_id)
        await self._write_cache(archive_revision, cached)

    async def pop_item(self) -> dict[str, Any] | None:
        item = await self._archive.pop_item(self.session_id)
        await self._delete_cache()
        return item

    async def clear_session(self) -> None:
        await self._archive.delete_conversation(self.session_id)
        await self._delete_cache()

    async def _delete_cache(self) -> None:
        try:
            await self._cache.delete(self._cache_key)
        except SessionCacheUnavailable:
            logger.warning(
                "Session cache delete unavailable conv=%s",
                self.session_id,
            )
