from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from agents import Agent

from ..agent_loop import AgentLoop
from ..config import Settings
from ..schemas import (
    ChatRequest,
    ChatResponse,
    ConversationRead,
    ConversationMetadataRead,
    ConversationMetadataUpdate,
    ConversationFolderCreate,
    ConversationSummaryRead,
    WelcomeRequest,
    WelcomeResponse,
)
from ..storage import MongoConversationArchive, RedisSessionCache
from ..tools import ShoppingContext
from .conversation import ConversationService, ensure_model_configured
from .history import ConversationHistoryService
from .session_store import ConversationStore
from .welcome import WelcomeService


class ChatService:
    """Application facade consumed by the FastAPI chat routes."""

    def __init__(
        self,
        *,
        agent: Agent[ShoppingContext],
        welcome_agent: Agent[None],
        agent_loop: AgentLoop,
        settings: Settings,
        cache: RedisSessionCache,
        archive: MongoConversationArchive,
    ) -> None:
        self._settings = settings
        self._store = ConversationStore(
            settings=settings,
            cache=cache,
            archive=archive,
        )
        self._conversations = ConversationService(
            agent=agent,
            agent_loop=agent_loop,
            settings=settings,
            store=self._store,
            archive=archive,
        )
        self._welcome = WelcomeService(
            welcome_agent=welcome_agent,
            agent_loop=agent_loop,
            settings=settings,
            cache=cache,
        )
        self._history = ConversationHistoryService(archive, settings)

    def ensure_model_configured(self) -> None:
        ensure_model_configured(self._settings)

    async def handle(self, payload: ChatRequest) -> ChatResponse:
        return await self._conversations.handle(payload)

    async def stream(
        self,
        payload: ChatRequest,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        async for event in self._conversations.stream(payload):
            yield event

    async def generate_welcome(
        self,
        payload: WelcomeRequest,
    ) -> WelcomeResponse:
        return await self._welcome.generate(payload)

    async def delete_conversation(self, conversation_id: str) -> None:
        await self._store.delete(conversation_id)

    async def list_conversations(
        self,
        customer_id: int,
    ) -> list[ConversationSummaryRead]:
        return await self._history.list_for_customer(customer_id)

    async def get_conversation(
        self,
        conversation_id: str,
        *,
        customer_id: int,
    ) -> ConversationRead:
        return await self._history.get(
            conversation_id,
            customer_id=customer_id,
        )

    async def update_conversation_metadata(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        payload: ConversationMetadataUpdate,
    ) -> ConversationMetadataRead:
        return await self._history.update_metadata(
            conversation_id,
            customer_id=customer_id,
            payload=payload,
        )

    async def ensure_conversation(
        self,
        conversation_id: str,
        *,
        customer_id: int,
        payload: ConversationMetadataUpdate,
    ) -> ConversationMetadataRead:
        return await self._history.ensure(
            conversation_id,
            customer_id=customer_id,
            payload=payload,
        )

    async def list_conversation_folders(self, customer_id: int) -> list[str]:
        return await self._history.list_folders(customer_id)

    async def create_conversation_folder(
        self,
        customer_id: int,
        payload: ConversationFolderCreate,
    ) -> str:
        return await self._history.create_folder(customer_id, payload)

    async def delete_conversation_folder(
        self,
        customer_id: int,
        name: str,
    ) -> None:
        await self._history.delete_folder(customer_id, name)
