from __future__ import annotations

import json
import logging
import uuid
from asyncio import sleep
from time import monotonic
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from pymongo import AsyncMongoClient, ReturnDocument
from pymongo.errors import (
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

logger = logging.getLogger(__name__)


class SessionArchiveUnavailable(RuntimeError):
    """Raised when durable conversation storage cannot complete an operation."""


class MongoConversationArchive:
    """Durable, non-relational source of truth for complete Agent sessions."""

    def __init__(
        self,
        url: str,
        database: str,
        *,
        timeout_seconds: float,
        replica_set_name: str = "rs0",
    ) -> None:
        self._client = AsyncMongoClient(
            url,
            serverSelectionTimeoutMS=int(timeout_seconds * 1000),
            connectTimeoutMS=int(timeout_seconds * 1000),
            socketTimeoutMS=int(timeout_seconds * 1000),
            tz_aware=True,
        )
        self._database = self._client.get_database(database)
        self._conversations = self._database.get_collection("conversations")
        self._items = self._database.get_collection("conversation_items")
        self._replica_set_name = replica_set_name.strip()
        self._mongodb_url = url
        self._timeout_seconds = timeout_seconds

    async def ensure_schema(self) -> None:
        try:
            if self._replica_set_name:
                await self._ensure_replica_set()
            await self._conversations.create_index(
                [("customer_id", 1), ("updated_at", -1)],
                name="idx_conversations_customer_updated",
            )
            await self._conversations.create_index(
                [("updated_at", -1)],
                name="idx_conversations_updated",
            )
            await self._items.create_index(
                [("conversation_id", 1), ("seq", 1)],
                name="uq_items_conversation_seq",
                unique=True,
            )
            await self._items.create_index(
                [("created_at", 1)],
                name="idx_items_created",
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB schema initialization failed"
            ) from exc

    async def _ensure_replica_set(self) -> None:
        """Bootstrap the local Compose replica set required by transactions."""
        needs_bootstrap = False
        try:
            await self._client.admin.command("replSetGetStatus")
        except OperationFailure as exc:
            if exc.code != 94:
                hello = await self._client.admin.command("hello")
                if hello.get("setName") != self._replica_set_name:
                    raise
                return
            needs_bootstrap = True
        except ServerSelectionTimeoutError:
            # An uninitialized member reports RSGhost, so the normal primary
            # selector cannot run admin commands against it.
            needs_bootstrap = True

        if needs_bootstrap:
            await self._bootstrap_replica_set()

        deadline = monotonic() + self._timeout_seconds
        while monotonic() < deadline:
            hello = await self._client.admin.command("hello")
            if (
                hello.get("setName") == self._replica_set_name
                and hello.get("isWritablePrimary")
            ):
                return
            await sleep(0.1)
        raise SessionArchiveUnavailable(
            "MongoDB replica set did not become writable before timeout"
        )

    async def _bootstrap_replica_set(self) -> None:
        parsed = urlsplit(self._mongodb_url)
        if not parsed.hostname:
            raise SessionArchiveUnavailable(
                "MongoDB URL does not contain a bootstrap host"
            )
        port = parsed.port or 27017
        bootstrap_client = AsyncMongoClient(
            self._mongodb_url,
            serverSelectionTimeoutMS=int(self._timeout_seconds * 1000),
            connectTimeoutMS=int(self._timeout_seconds * 1000),
            socketTimeoutMS=int(self._timeout_seconds * 1000),
            tz_aware=True,
            directConnection=True,
        )
        try:
            try:
                await bootstrap_client.admin.command("replSetGetStatus")
            except OperationFailure as exc:
                if exc.code != 94:
                    raise
                await bootstrap_client.admin.command(
                    "replSetInitiate",
                    {
                        "_id": self._replica_set_name,
                        "members": [
                            {
                                "_id": 0,
                                "host": f"{parsed.hostname}:{port}",
                            }
                        ],
                    },
                )

            deadline = monotonic() + self._timeout_seconds
            while monotonic() < deadline:
                hello = await bootstrap_client.admin.command("hello")
                if (
                    hello.get("setName") == self._replica_set_name
                    and hello.get("isWritablePrimary")
                ):
                    return
                await sleep(0.1)
            raise SessionArchiveUnavailable(
                "MongoDB replica set did not become writable before timeout"
            )
        finally:
            await bootstrap_client.close()

    async def ping(self) -> bool:
        try:
            await self._client.admin.command("ping")
        except PyMongoError as exc:
            raise SessionArchiveUnavailable("MongoDB ping failed") from exc
        return True

    async def append_items(
        self,
        conversation_id: str,
        items: list[dict[str, Any]],
        *,
        metadata: dict[str, Any],
    ) -> int:
        if not items:
            return await self.get_revision(conversation_id)

        now = datetime.now(UTC)
        try:
            async with self._client.start_session() as session:
                async with await session.start_transaction():
                    conversation = (
                        await self._conversations.find_one_and_update(
                            {"_id": conversation_id},
                            {
                                "$setOnInsert": {
                                    "created_at": now,
                                    "status": "active",
                                },
                                "$set": {
                                    **metadata,
                                    "updated_at": now,
                                },
                                "$inc": {
                                    "next_seq": len(items),
                                    "item_count": len(items),
                                    "revision": 1,
                                },
                            },
                            upsert=True,
                            return_document=ReturnDocument.AFTER,
                            session=session,
                        )
                    )
                    next_seq = int(conversation["next_seq"])
                    first_seq = next_seq - len(items)
                    documents = [
                        {
                            "_id": uuid.uuid4().hex,
                            "conversation_id": conversation_id,
                            "seq": first_seq + index,
                            "item_type": str(
                                item.get("type")
                                or item.get("role")
                                or "unknown"
                            ),
                            "payload_json": json.dumps(
                                item,
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ),
                            "created_at": now,
                        }
                        for index, item in enumerate(items)
                    ]
                    await self._items.insert_many(
                        documents,
                        ordered=True,
                        session=session,
                    )
                    return int(conversation["revision"])
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation append failed"
            ) from exc

    async def get_revision(self, conversation_id: str) -> int:
        """Return the durable revision without reading the item payloads."""
        try:
            conversation = await self._conversations.find_one(
                {"_id": conversation_id},
                {"revision": 1},
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation revision read failed"
            ) from exc
        if conversation is None:
            return 0
        return int(conversation.get("revision", 0))

    async def load_items(
        self,
        conversation_id: str,
    ) -> list[dict[str, Any]]:
        try:
            cursor = self._items.find(
                {"conversation_id": conversation_id},
                {"payload_json": 1},
            ).sort("seq", 1)
            documents = await cursor.to_list(length=None)
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation read failed"
            ) from exc

        items: list[dict[str, Any]] = []
        for document in documents:
            try:
                item = json.loads(document["payload_json"])
            except (KeyError, TypeError, ValueError):
                logger.warning(
                    "Skipping malformed archived session item id=%s",
                    document.get("_id"),
                )
                continue
            if isinstance(item, dict):
                items.append(item)
        return items

    async def pop_item(self, conversation_id: str) -> dict[str, Any] | None:
        try:
            async with self._client.start_session() as session:
                async with await session.start_transaction():
                    document = await self._items.find_one_and_delete(
                        {"conversation_id": conversation_id},
                        sort=[("seq", -1)],
                        session=session,
                    )
                    if document is None:
                        return None
                    await self._conversations.update_one(
                        {"_id": conversation_id},
                        {
                            "$inc": {"item_count": -1},
                            "$set": {
                                "updated_at": datetime.now(UTC)
                            },
                        },
                        session=session,
                    )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation pop failed"
            ) from exc

        try:
            item = json.loads(document["payload_json"])
        except (KeyError, TypeError, ValueError):
            return None
        return item if isinstance(item, dict) else None

    async def delete_conversation(self, conversation_id: str) -> None:
        try:
            async with self._client.start_session() as session:
                async with await session.start_transaction():
                    await self._conversations.delete_one(
                        {"_id": conversation_id},
                        session=session,
                    )
                    await self._items.delete_many(
                        {"conversation_id": conversation_id},
                        session=session,
                    )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation delete failed"
            ) from exc

    async def close(self) -> None:
        await self._client.close()
