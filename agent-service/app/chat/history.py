from __future__ import annotations

from datetime import datetime

from ..config import Settings
from ..schemas import (
    ConversationRead,
    ConversationMetadataRead,
    ConversationMetadataUpdate,
    ConversationFolderCreate,
    ConversationSummaryRead,
    ConversationTurnRead,
)
from ..storage import (
    MongoConversationArchive,
    SessionArchiveUnavailable,
)
from .errors import ChatServiceError
from .transcript import restore_transcript


def _turn_from_document(document: dict) -> ConversationTurnRead:
    return ConversationTurnRead(
        id=str(document["_id"]),
        question=str(document.get("question") or ""),
        analysis=str(document.get("analysis") or ""),
        answer=str(document.get("answer") or ""),
        products=list(document.get("products") or []),
        next_questions=list(document.get("next_questions") or [])[:3],
        status=document.get("status") or "completed",
        error_detail=document.get("error_detail"),
    )


def _merge_turns(
    restored: list[ConversationTurnRead],
    turn_documents: list[dict],
) -> list[ConversationTurnRead]:
    stored = [_turn_from_document(document) for document in turn_documents]
    used: set[int] = set()
    merged: list[ConversationTurnRead] = []
    for turn in restored:
        match_index = next(
            (
                index
                for index, candidate in enumerate(stored)
                if index not in used and candidate.question == turn.question
            ),
            None,
        )
        if match_index is None:
            merged.append(turn)
            continue
        used.add(match_index)
        candidate = stored[match_index]
        merged.append(
            candidate
            if candidate.status == "completed"
            else turn
        )
    for index, turn in enumerate(stored):
        if index not in used:
            merged.append(turn)
    return merged


class ConversationHistoryService:
    """Reads public conversation history from the durable archive."""

    def __init__(
        self,
        archive: MongoConversationArchive,
        settings: Settings,
    ) -> None:
        self._archive = archive
        self._settings = settings

    async def list_for_customer(
        self,
        customer_id: int,
    ) -> list[ConversationSummaryRead]:
        try:
            conversations = await self._archive.list_conversations(customer_id)
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话记录暂时无法读取，请稍后重试。",
                status_code=503,
            ) from exc

        summaries: list[ConversationSummaryRead] = []
        for conversation in conversations:
            conversation_id = str(conversation["conversation_id"])
            try:
                items = await self._archive.load_items(conversation_id)
                turn_documents = await self._archive.list_turns(
                    conversation_id
                )
            except SessionArchiveUnavailable as exc:
                raise ChatServiceError(
                    "会话记录暂时无法读取，请稍后重试。",
                    status_code=503,
                ) from exc
            first_message, restored_turns = restore_transcript(
                conversation_id,
                items,
            )
            turns = _merge_turns(restored_turns, turn_documents)
            if not first_message and turns:
                first_message = turns[0].question
            if not first_message:
                continue
            updated_at = conversation.get("updated_at")
            summaries.append(
                ConversationSummaryRead(
                    conversation_id=conversation_id,
                    customer_id=int(conversation.get("customer_id", 0)),
                    first_message=first_message,
                    turn_count=len(turns),
                    updated_at=(
                        updated_at.isoformat()
                        if isinstance(updated_at, datetime)
                        else str(updated_at or "")
                    ),
                    title=str(
                        conversation.get("title") or first_message
                    ),
                    folder=conversation.get("folder"),
                    pinned=conversation.get("pinned_at") is not None,
                    archived=conversation.get("archived_at") is not None,
                )
            )
        return summaries

    async def get(
        self,
        conversation_id: str,
        *,
        customer_id: int,
    ) -> ConversationRead:
        try:
            conversation = await self._archive.get_conversation(
                conversation_id
            )
            if (
                conversation is None
                or int(conversation.get("customer_id", 0)) != customer_id
            ):
                raise ChatServiceError(
                    "会话不存在或已被删除。",
                    status_code=404,
                )
            items = await self._archive.load_items(conversation_id)
            turn_documents = await self._archive.list_turns(
                conversation_id
            )
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话记录暂时无法读取，请稍后重试。",
                status_code=503,
            ) from exc

        _first_message, restored_turns = restore_transcript(
            conversation_id,
            items,
        )
        turns = _merge_turns(restored_turns, turn_documents)
        return ConversationRead(
            conversation_id=conversation_id,
            customer_id=customer_id,
            turns=turns,
        )

    async def update_metadata(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        payload: ConversationMetadataUpdate,
    ) -> ConversationMetadataRead:
        try:
            conversation = await self._archive.update_conversation_metadata(
                conversation_id,
                customer_id=customer_id,
                changes=payload.model_dump(exclude_unset=True),
            )
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话信息暂时无法保存，请稍后重试。",
                status_code=503,
            ) from exc
        if conversation is None:
            raise ChatServiceError(
                "会话不存在或已被删除。",
                status_code=404,
            )
        return ConversationMetadataRead(**conversation)

    async def ensure(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        payload: ConversationMetadataUpdate,
    ) -> ConversationMetadataRead:
        try:
            await self._archive.ensure_conversation(
                conversation_id,
                customer_id=customer_id,
                metadata={
                    "agent": self._settings.agent.name,
                    "provider": self._settings.model.provider,
                    "model": self._settings.model.name,
                },
                title=payload.title,
            )
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话暂时无法创建，请稍后重试。",
                status_code=503,
            ) from exc
        changes = payload.model_dump(exclude_unset=True)
        changes.pop("title", None)
        if changes:
            return await self.update_metadata(
                conversation_id,
                customer_id=customer_id,
                payload=ConversationMetadataUpdate(**changes),
            )
        try:
            conversation = await self._archive.get_conversation(
                conversation_id
            )
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话暂时无法读取，请稍后重试。",
                status_code=503,
            ) from exc
        if conversation is None:
            raise ChatServiceError(
                "会话不存在或已被删除。",
                status_code=404,
            )
        return ConversationMetadataRead(
            conversation_id=conversation_id,
            customer_id=customer_id,
            title=str(conversation.get("title") or ""),
            folder=conversation.get("folder"),
            pinned=conversation.get("pinned_at") is not None,
            archived=conversation.get("archived_at") is not None,
        )

    async def list_folders(self, customer_id: int) -> list[str]:
        try:
            return await self._archive.list_folders(customer_id)
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话分组暂时无法读取，请稍后重试。",
                status_code=503,
            ) from exc

    async def create_folder(
        self,
        customer_id: int,
        payload: ConversationFolderCreate,
    ) -> str:
        name = payload.name.strip()
        if not name:
            raise ChatServiceError("分组名称不能为空。", status_code=422)
        try:
            await self._archive.create_folder(customer_id, name)
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话分组暂时无法保存，请稍后重试。",
                status_code=503,
            ) from exc
        return name

    async def delete_folder(
        self,
        customer_id: int,
        name: str,
    ) -> None:
        normalized = name.strip()
        if not normalized:
            return
        try:
            await self._archive.delete_folder(customer_id, normalized)
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "会话分组暂时无法删除，请稍后重试。",
                status_code=503,
            ) from exc
