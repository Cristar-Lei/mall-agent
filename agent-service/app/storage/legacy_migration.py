from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .archive import MongoConversationArchive

logger = logging.getLogger(__name__)


class LegacyMigrationError(RuntimeError):
    """Raised when the legacy SQLite source cannot be read safely."""


@dataclass(frozen=True)
class LegacyMigrationResult:
    imported_conversations: int = 0
    imported_items: int = 0
    skipped_conversations: int = 0
    invalid_items: int = 0


async def migrate_legacy_sqlite(
    path: Path,
    archive: MongoConversationArchive,
    *,
    metadata: dict[str, Any],
) -> LegacyMigrationResult:
    """Import legacy Agents SDK SQLite sessions idempotently.

    Each conversation is written inside the same MongoDB transaction used by
    normal appends. Existing destination conversations are skipped, making
    repeated container starts safe.
    """
    if not path.is_file():
        return LegacyMigrationResult()

    sessions = await asyncio.to_thread(_read_legacy_sessions, path)
    imported_conversations = 0
    imported_items = 0
    skipped_conversations = 0
    invalid_items = 0

    for session_id, raw_items in sessions.items():
        if await archive.get_revision(session_id) > 0:
            skipped_conversations += 1
            continue

        items: list[dict[str, Any]] = []
        for raw_item in raw_items:
            try:
                item = json.loads(raw_item)
            except (TypeError, ValueError):
                invalid_items += 1
                continue
            if isinstance(item, dict):
                items.append(item)
            else:
                invalid_items += 1

        if not items:
            continue
        await archive.append_items(
            session_id,
            items,
            metadata={
                **metadata,
                "customer_id": 0,
            },
        )
        imported_conversations += 1
        imported_items += len(items)
        logger.info(
            "Imported legacy SQLite conversation id=%s items=%s",
            session_id,
            len(items),
        )

    if invalid_items:
        logger.warning(
            "Skipped %s invalid legacy SQLite conversation items",
            invalid_items,
        )
    return LegacyMigrationResult(
        imported_conversations=imported_conversations,
        imported_items=imported_items,
        skipped_conversations=skipped_conversations,
        invalid_items=invalid_items,
    )


def _read_legacy_sessions(path: Path) -> dict[str, list[str]]:
    try:
        connection = sqlite3.connect(
            f"{path.as_uri()}?mode=ro",
            uri=True,
        )
        with connection:
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if "agent_messages" not in tables:
                return {}
            rows = connection.execute(
                """
                SELECT session_id, message_data
                FROM agent_messages
                ORDER BY id ASC
                """
            ).fetchall()
    except sqlite3.Error as exc:
        raise LegacyMigrationError(
            f"Could not read legacy SQLite database: {path}"
        ) from exc
    finally:
        if "connection" in locals():
            connection.close()

    sessions: dict[str, list[str]] = {}
    for session_id, message_data in rows:
        if not isinstance(session_id, str) or not session_id:
            continue
        sessions.setdefault(session_id, []).append(message_data)
    return sessions
