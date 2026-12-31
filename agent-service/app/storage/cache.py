from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

from redis import asyncio as redis_asyncio
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class SessionCacheUnavailable(RuntimeError):
    """Raised when the optional Redis cache cannot serve an operation."""


class CacheBackend(Protocol):
    async def get_text(self, key: str) -> str | None: ...

    async def set_text(
        self,
        key: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None: ...

    async def delete(self, key: str) -> None: ...

    async def ping(self) -> bool: ...

    async def close(self) -> None: ...


class RedisSessionCache:
    """Redis adapter used for rebuildable conversation and content cache."""

    def __init__(
        self,
        url: str,
        *,
        timeout_seconds: float,
    ) -> None:
        self._client = redis_asyncio.Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=timeout_seconds,
            socket_timeout=timeout_seconds,
            health_check_interval=30,
        )

    async def get_text(self, key: str) -> str | None:
        try:
            value = await self._client.get(key)
        except RedisError as exc:
            raise SessionCacheUnavailable("Redis cache read failed") from exc
        return value if isinstance(value, str) else None

    async def set_text(
        self,
        key: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        try:
            await self._client.set(key, value, ex=ttl_seconds)
        except RedisError as exc:
            raise SessionCacheUnavailable("Redis cache write failed") from exc

    async def delete(self, key: str) -> None:
        try:
            await self._client.delete(key)
        except RedisError as exc:
            raise SessionCacheUnavailable("Redis cache delete failed") from exc

    async def ping(self) -> bool:
        try:
            return bool(await self._client.ping())
        except RedisError as exc:
            raise SessionCacheUnavailable("Redis cache ping failed") from exc

    async def close(self) -> None:
        await self._client.aclose()


class ContentCache:
    """Expiry-aware cache for model-generated system content.

    Cache failures are deliberately non-fatal: a miss falls back to generating
    the content, which preserves function at the cost of one model request.
    """

    def __init__(self, backend: CacheBackend, prefix: str) -> None:
        self._backend = backend
        self._prefix = prefix.strip(":")

    def key(self, namespace: str, *parts: object) -> str:
        suffix = ":".join(str(part) for part in parts)
        return f"{self._prefix}:content:{namespace}:{suffix}"

    async def get(self, key: str) -> str | None:
        try:
            return await self._backend.get_text(key)
        except SessionCacheUnavailable:
            logger.warning("Content cache read unavailable; treating as a miss")
            return None

    async def set(self, key: str, value: str, *, ttl_seconds: int) -> None:
        try:
            await self._backend.set_text(
                key,
                value,
                ttl_seconds=ttl_seconds,
            )
        except SessionCacheUnavailable:
            logger.warning("Content cache write unavailable; response was not cached")

    async def get_or_create(
        self,
        key: str,
        loader: Callable[[], Awaitable[str]],
        *,
        ttl_seconds: int,
    ) -> str:
        cached = await self.get(key)
        if cached is not None:
            return cached
        value = await loader()
        await self.set(key, value, ttl_seconds=ttl_seconds)
        return value
