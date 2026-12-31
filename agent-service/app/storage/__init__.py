"""Persistent archive and expiry-aware cache adapters."""

from .archive import (
    MongoConversationArchive,
    SessionArchiveUnavailable,
)
from .cache import (
    ContentCache,
    RedisSessionCache,
    SessionCacheUnavailable,
)
from .session import CachedPersistentSession
from .legacy_migration import (
    LegacyMigrationError,
    LegacyMigrationResult,
    migrate_legacy_sqlite,
)

__all__ = [
    "CachedPersistentSession",
    "ContentCache",
    "MongoConversationArchive",
    "LegacyMigrationError",
    "LegacyMigrationResult",
    "RedisSessionCache",
    "SessionArchiveUnavailable",
    "SessionCacheUnavailable",
    "migrate_legacy_sqlite",
]
