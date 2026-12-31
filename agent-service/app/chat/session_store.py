from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

from ..config import Settings
from ..storage import (
    CachedPersistentSession,
    MongoConversationArchive,
    RedisSessionCache,
    SessionArchiveUnavailable,
    SessionCacheUnavailable,
)
from .errors import ChatServiceError

logger = logging.getLogger(__name__)


class ConversationStore:
    """Owns per-conversation locks, hot sessions and deletion ordering."""

    def __init__(
        self,
        *,
        settings: Settings,
        cache: RedisSessionCache,
        archive: MongoConversationArchive,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._archive = archive
        self._cache_prefix = settings.session_cache.key_prefix.strip(":")
        self._sessions: dict[str, CachedPersistentSession] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def lock(self, conversation_id: str) -> asyncio.Lock:
        return self._locks[conversation_id]

    def session(
        self,
        conversation_id: str,
        *,
        customer_id: int,
    ) -> CachedPersistentSession:
        existing = self._sessions.get(conversation_id)
        if existing is not None:
            return existing
        session = CachedPersistentSession(
            conversation_id,
            cache=self._cache,
            archive=self._archive,
            cache_key=self._session_cache_key(conversation_id),
            metadata={
                "customer_id": customer_id,
                "agent": self._settings.agent.name,
                "provider": self._settings.model.provider,
                "model": self._settings.model.name,
            },
            history_limit=self._settings.runtime.max_history_items,
        )
        self._sessions[conversation_id] = session
        return session

    def forget(self, conversation_id: str) -> None:
        self._sessions.pop(conversation_id, None)

    async def delete(self, conversation_id: str) -> None:
        async with self.lock(conversation_id):
            try:
                await self._archive.delete_conversation(conversation_id)
            except SessionArchiveUnavailable as exc:
                raise ChatServiceError(
                    "会话永久存储暂时不可用，未能删除会话。",
                    status_code=503,
                ) from exc
            self.forget(conversation_id)
            try:
                await self._cache.delete(
                    self._session_cache_key(conversation_id)
                )
            except SessionCacheUnavailable:
                logger.warning(
                    "Conversation archived deletion succeeded but cache cleanup "
                    "failed conv=%s",
                    conversation_id,
                )

    def _session_cache_key(self, conversation_id: str) -> str:
        return f"{self._cache_prefix}:session:{conversation_id}"
