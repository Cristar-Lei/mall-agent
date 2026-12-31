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
    CollectionInvalid,
    DuplicateKeyError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

logger = logging.getLogger(__name__)

TURN_STATUSES = (
    "pending",
    "streaming",
    "completed",
    "failed",
    "cancelled",
)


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
            await self._ensure_conversation_state_schema()
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB schema initialization failed"
            ) from exc

    async def _ensure_conversation_state_schema(self) -> None:
        await self._database.command(
            "collMod",
            "conversations",
            validator={
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": [
                        "_id",
                        "customer_id",
                        "agent",
                        "provider",
                        "model",
                        "status",
                        "next_seq",
                        "item_count",
                        "revision",
                        "created_at",
                        "updated_at",
                    ],
                    "properties": {
                        "_id": {"bsonType": "string"},
                        "customer_id": {"bsonType": "int"},
                        "agent": {"bsonType": "string"},
                        "provider": {"bsonType": "string"},
                        "model": {"bsonType": "string"},
                        "status": {"enum": ["active"]},
                        "title": {"bsonType": ["string", "null"]},
                        "folder": {"bsonType": ["string", "null"]},
                        "pinned_at": {"bsonType": ["date", "null"]},
                        "archived_at": {"bsonType": ["date", "null"]},
                        "next_seq": {
                            "bsonType": ["int", "long"],
                            "minimum": 0,
                        },
                        "item_count": {
                            "bsonType": ["int", "long"],
                            "minimum": 0,
                        },
                        "revision": {
                            "bsonType": ["int", "long"],
                            "minimum": 1,
                        },
                        "created_at": {"bsonType": "date"},
                        "updated_at": {"bsonType": "date"},
                    },
                }
            },
        )
        try:
            await self._database.create_collection(
                "conversation_turns",
                validator={
                    "$jsonSchema": {
                        "bsonType": "object",
                        "required": [
                            "_id",
                            "conversation_id",
                            "customer_id",
                            "status",
                            "question",
                            "analysis",
                            "answer",
                            "products",
                            "next_questions",
                            "tool_calls",
                            "error_detail",
                            "created_at",
                            "updated_at",
                        ],
                        "properties": {
                            "_id": {"bsonType": "string"},
                            "conversation_id": {"bsonType": "string"},
                            "customer_id": {"bsonType": "int"},
                            "status": {"enum": list(TURN_STATUSES)},
                            "question": {"bsonType": "string"},
                            "analysis": {"bsonType": "string"},
                            "answer": {"bsonType": "string"},
                            "products": {"bsonType": "array"},
                            "next_questions": {"bsonType": "array"},
                            "tool_calls": {"bsonType": "array"},
                            "error_detail": {
                                "bsonType": ["string", "null"]
                            },
                            "created_at": {"bsonType": "date"},
                            "updated_at": {"bsonType": "date"},
                        },
                    }
                },
            )
        except CollectionInvalid:
            pass
        try:
            await self._database.create_collection(
                "conversation_folders",
                validator={
                    "$jsonSchema": {
                        "bsonType": "object",
                        "required": [
                            "_id",
                            "customer_id",
                            "name",
                            "created_at",
                            "updated_at",
                        ],
                        "properties": {
                            "_id": {"bsonType": "string"},
                            "customer_id": {"bsonType": "int"},
                            "name": {
                                "bsonType": "string",
                                "maxLength": 100,
                            },
                            "created_at": {"bsonType": "date"},
                            "updated_at": {"bsonType": "date"},
                        },
                    }
                },
            )
        except CollectionInvalid:
            pass
        turns = self._database.get_collection("conversation_turns")
        await turns.create_index(
            [("conversation_id", 1), ("created_at", 1)],
            name="idx_turns_conversation_created",
        )
        await turns.create_index(
            [("status", 1), ("updated_at", 1)],
            name="idx_turns_status_updated",
        )
        await self._database.get_collection(
            "conversation_folders"
        ).create_index(
            [("customer_id", 1), ("name", 1)],
            name="uq_folders_customer_name",
            unique=True,
        )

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
        initial_title = next(
            (
                str(item.get("content") or "").strip()[:4000]
                for item in items
                if item.get("role") == "user" and item.get("content")
            ),
            "",
        )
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
                                    "title": initial_title or None,
                                    "folder": None,
                                    "pinned_at": None,
                                    "archived_at": None,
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

    async def get_conversation(
        self,
        conversation_id: str,
    ) -> dict[str, Any] | None:
        try:
            conversation = await self._conversations.find_one(
                {"_id": conversation_id},
                {
                    "customer_id": 1,
                    "title": 1,
                    "folder": 1,
                    "pinned_at": 1,
                    "archived_at": 1,
                    "item_count": 1,
                    "updated_at": 1,
                },
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation metadata read failed"
            ) from exc
        if conversation is None:
            return None
        return {
            "conversation_id": str(conversation["_id"]),
            "customer_id": int(conversation.get("customer_id", 0)),
            "item_count": int(conversation.get("item_count", 0)),
            "updated_at": conversation.get("updated_at"),
            "title": conversation.get("title"),
            "folder": conversation.get("folder"),
            "pinned_at": conversation.get("pinned_at"),
            "archived_at": conversation.get("archived_at"),
        }

    async def list_conversations(
        self,
        customer_id: int,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        try:
            cursor = self._conversations.find(
                {"customer_id": customer_id},
                {
                    "customer_id": 1,
                    "title": 1,
                    "folder": 1,
                    "pinned_at": 1,
                    "archived_at": 1,
                    "item_count": 1,
                    "updated_at": 1,
                },
            ).sort("updated_at", -1).limit(limit)
            conversations = await cursor.to_list(length=limit)
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation metadata listing failed"
            ) from exc
        return [
            {
                "conversation_id": str(conversation["_id"]),
                "customer_id": int(conversation.get("customer_id", 0)),
                "item_count": int(conversation.get("item_count", 0)),
                "updated_at": conversation.get("updated_at"),
                "title": conversation.get("title"),
                "folder": conversation.get("folder"),
                "pinned_at": conversation.get("pinned_at"),
                "archived_at": conversation.get("archived_at"),
            }
            for conversation in conversations
        ]

    async def update_conversation_metadata(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        changes: dict[str, Any],
    ) -> dict[str, Any] | None:
        now = datetime.now(UTC)
        updates: dict[str, Any] = {"updated_at": now}
        if "title" in changes:
            title = changes["title"]
            updates["title"] = (
                str(title).strip()[:4000] if title is not None else None
            )
        if "folder" in changes:
            folder = changes["folder"]
            updates["folder"] = (
                str(folder).strip()[:100]
                if folder is not None and str(folder).strip()
                else None
            )
        if "pinned" in changes:
            updates["pinned_at"] = now if changes["pinned"] else None
        if "archived" in changes:
            updates["archived_at"] = now if changes["archived"] else None
        try:
            conversation = await self._conversations.find_one_and_update(
                {
                    "_id": conversation_id,
                    "customer_id": customer_id,
                },
                {"$set": updates},
                return_document=ReturnDocument.AFTER,
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation metadata update failed"
            ) from exc
        if conversation is None:
            return None
        return {
            "conversation_id": str(conversation["_id"]),
            "customer_id": int(conversation["customer_id"]),
            "title": str(
                conversation.get("title")
                or conversation.get("initial_title")
                or ""
            ),
            "folder": conversation.get("folder"),
            "pinned": conversation.get("pinned_at") is not None,
            "archived": conversation.get("archived_at") is not None,
        }

    async def ensure_conversation(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        metadata: dict[str, Any],
        title: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        try:
            await self._conversations.update_one(
                {"_id": conversation_id},
                {
                    "$setOnInsert": {
                        "customer_id": customer_id,
                        "agent": str(metadata.get("agent") or ""),
                        "provider": str(metadata.get("provider") or ""),
                        "model": str(metadata.get("model") or ""),
                        "status": "active",
                        "title": (
                            title.strip()[:4000]
                            if title and title.strip()
                            else None
                        ),
                        "folder": None,
                        "pinned_at": None,
                        "archived_at": None,
                        "next_seq": 0,
                        "item_count": 0,
                        "revision": 1,
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                upsert=True,
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation create failed"
            ) from exc

    async def begin_turn(
        self,
        *,
        turn_id: str,
        conversation_id: str,
        customer_id: int,
        question: str,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        document = {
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
            "created_at": now,
            "updated_at": now,
        }
        try:
            existing = await self._database.get_collection(
                "conversation_turns"
            ).find_one({"_id": turn_id})
            if existing is not None:
                return existing
            await self._database.get_collection(
                "conversation_turns"
            ).insert_one(document)
            return document
        except DuplicateKeyError:
            existing = await self._database.get_collection(
                "conversation_turns"
            ).find_one({"_id": turn_id})
            if existing is None:
                raise SessionArchiveUnavailable(
                    "MongoDB turn claim failed"
                )
            return existing
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB turn claim failed"
            ) from exc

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
        try:
            await self._database.get_collection("conversation_turns").update_one(
                {"_id": turn_id},
                {
                    "$set": {
                        "status": status,
                        "analysis": analysis,
                        "answer": answer,
                        "products": products or [],
                        "next_questions": next_questions or [],
                        "tool_calls": tool_calls or [],
                        "error_detail": error_detail,
                        "updated_at": datetime.now(UTC),
                    }
                },
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB turn update failed"
            ) from exc

    async def list_turns(
        self,
        conversation_id: str,
    ) -> list[dict[str, Any]]:
        try:
            cursor = self._database.get_collection(
                "conversation_turns"
            ).find({"conversation_id": conversation_id}).sort(
                "created_at",
                1,
            )
            return await cursor.to_list(length=None)
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB turn listing failed"
            ) from exc

    async def mark_interrupted_turns(self) -> int:
        now = datetime.now(UTC)
        try:
            result = await self._database.get_collection(
                "conversation_turns"
            ).update_many(
                {"status": {"$in": ["pending", "streaming"]}},
                {
                    "$set": {
                        "status": "failed",
                        "error_detail": "服务重启导致回复中断，请重新发送。",
                        "updated_at": now,
                    }
                },
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB interrupted turn recovery failed"
            ) from exc
        return int(result.modified_count)

    async def list_folders(self, customer_id: int) -> list[str]:
        try:
            cursor = self._database.get_collection(
                "conversation_folders"
            ).find({"customer_id": customer_id}).sort("name", 1)
            documents = await cursor.to_list(length=None)
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB folder listing failed"
            ) from exc
        return [str(document["name"]) for document in documents]

    async def create_folder(self, customer_id: int, name: str) -> None:
        now = datetime.now(UTC)
        folder_id = f"{customer_id}:{name}"
        try:
            await self._database.get_collection(
                "conversation_folders"
            ).update_one(
                {"_id": folder_id},
                {
                    "$setOnInsert": {
                        "customer_id": customer_id,
                        "name": name,
                        "created_at": now,
                    },
                    "$set": {"updated_at": now},
                },
                upsert=True,
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB folder create failed"
            ) from exc

    async def delete_folder(self, customer_id: int, name: str) -> None:
        try:
            await self._database.get_collection(
                "conversation_folders"
            ).delete_one(
                {
                    "customer_id": customer_id,
                    "name": name,
                }
            )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB folder delete failed"
            ) from exc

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
                    await self._database.get_collection(
                        "conversation_turns"
                    ).delete_many(
                        {"conversation_id": conversation_id},
                        session=session,
                    )
        except PyMongoError as exc:
            raise SessionArchiveUnavailable(
                "MongoDB conversation delete failed"
            ) from exc

    async def close(self) -> None:
        await self._client.close()
