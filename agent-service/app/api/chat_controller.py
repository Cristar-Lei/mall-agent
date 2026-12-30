from __future__ import annotations

import asyncio
import logging
import uuid
from collections import defaultdict

from agents import Agent, SessionSettings, SQLiteSession
from fastapi import HTTPException, status

from ..agent_loop import AgentLoop
from ..config import Settings
from ..schemas import ChatRequest, ChatResponse, ProductRead
from ..tools import ShoppingContext

logger = logging.getLogger(__name__)


class ChatController:
    """Controls the chat request flow from FastAPI down to the Agent."""

    def __init__(
        self,
        *,
        agent: Agent[ShoppingContext],
        agent_loop: AgentLoop,
        settings: Settings,
    ) -> None:
        self._agent = agent
        self._agent_loop = agent_loop
        self._settings = settings
        self._db_path = settings.resolve_history_db_path()
        if self._db_path != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._sessions: dict[str, SQLiteSession] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _new_session(self, conversation_id: str) -> SQLiteSession:
        return SQLiteSession(
            conversation_id,
            db_path=self._db_path,
            session_settings=SessionSettings(
                limit=self._settings.runtime.max_history_items,
            ),
        )

    async def handle(self, payload: ChatRequest) -> ChatResponse:
        if not self._settings.model_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "DEEPSEEK_API_KEY 未配置；服务已启动，但暂时不能调用模型。"
                    "请在本地 .env 或进程环境中设置后重试。"
                ),
            )

        conversation_id = payload.conversation_id or uuid.uuid4().hex
        lock = self._locks[conversation_id]
        async with lock:
            # SQLiteSession owns history persistence. Keep one object per
            # conversation and load client-provided history only on first use.
            session = self._sessions.setdefault(
                conversation_id,
                self._new_session(conversation_id),
            )
            existing = await session.get_items()
            if not existing and payload.history:
                await session.add_items(
                    [
                        {"role": item.role, "content": item.content}
                        for item in payload.history
                    ]
                )

            try:
                loop_result = await self._agent_loop.run(
                    agent=self._agent,
                    message=payload.message.strip(),
                    session=session,
                    customer_id=payload.customer_id,
                )
            except Exception as exc:
                logger.exception("Agent loop run failed")
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=(
                        "模型调用失败，请检查 YAML 中的 Base URL、模型名称、"
                        "密钥或网络。"
                    ),
                ) from exc

        products = self._recommended_products(
            loop_result.answer,
            loop_result.context,
        )
        return ChatResponse(
            answer=loop_result.answer,
            conversation_id=conversation_id,
            agent=self._settings.agent.name,
            provider=self._settings.model.provider,
            model=self._settings.model.name,
            products=products,
            tool_calls=list(dict.fromkeys(loop_result.context.tool_calls)),
        )

    @staticmethod
    def _recommended_products(
        answer: str,
        context: ShoppingContext,
    ) -> list[ProductRead]:
        seen = list(context.seen_products.values())
        mentioned = [
            product
            for product in seen
            if str(product.get("name") or "") in answer
        ]
        if mentioned:
            mentioned.sort(key=lambda product: answer.find(str(product["name"])))
            selected = mentioned[:3]
        elif context.last_search_ids:
            by_id = {int(product["id"]): product for product in seen}
            selected = [
                by_id[product_id]
                for product_id in context.last_search_ids
                if product_id in by_id
            ][:3]
        else:
            selected = []

        products: list[ProductRead] = []
        for product in selected:
            try:
                products.append(ProductRead.model_validate(product))
            except ValueError:
                logger.warning(
                    "Mall product could not be validated id=%s",
                    product.get("id"),
                )
        return products
