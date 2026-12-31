from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any

from agents import Agent

from ..agent_loop import (
    AgentLoop,
    AgentLoopCompleted,
    AgentLoopDelta,
    AgentLoopStepCompleted,
    AgentLoopStepFailed,
    AgentLoopStepStarted,
    AgentLoopToolCall,
)
from ..config import Settings
from ..response_parser import parse_agent_response
from ..schemas import ChatRequest, ChatResponse, ProductRead
from ..stream_parser import AgentStreamParser
from ..storage import (
    CachedPersistentSession,
    MongoConversationArchive,
    SessionArchiveUnavailable,
)
from ..tools import ShoppingContext
from .errors import ChatServiceError
from .products import recommended_products
from .session_store import ConversationStore

logger = logging.getLogger(__name__)


class ConversationService:
    """Executes synchronous and streaming chat use cases."""

    def __init__(
        self,
        *,
        agent: Agent[ShoppingContext],
        agent_loop: AgentLoop,
        settings: Settings,
        store: ConversationStore,
        archive: MongoConversationArchive,
    ) -> None:
        self._agent = agent
        self._agent_loop = agent_loop
        self._settings = settings
        self._store = store
        self._archive = archive

    async def handle(self, payload: ChatRequest) -> ChatResponse:
        ensure_model_configured(self._settings)
        conversation_id = payload.conversation_id or uuid.uuid4().hex
        turn_id = payload.turn_id or uuid.uuid4().hex
        question = payload.message.strip()

        async with self._store.lock(conversation_id):
            try:
                await self._archive.ensure_conversation(
                    conversation_id,
                    customer_id=payload.customer_id,
                    metadata={
                        "agent": self._settings.agent.name,
                        "provider": self._settings.model.provider,
                        "model": self._settings.model.name,
                    },
                )
                existing_turn = await self._archive.begin_turn(
                    turn_id=turn_id,
                    conversation_id=conversation_id,
                    customer_id=payload.customer_id,
                    question=question,
                )
                if (
                    existing_turn["conversation_id"] != conversation_id
                    or int(existing_turn["customer_id"])
                    != payload.customer_id
                ):
                    raise ChatServiceError(
                        "该消息编号已被其他会话使用。",
                        status_code=409,
                    )
                if existing_turn["status"] == "completed":
                    return self._response_from_turn(existing_turn)
                await self._archive.update_turn(
                    turn_id,
                    status="streaming",
                )
                session = await self._prepare_session(
                    conversation_id,
                    payload,
                )
                loop_result = await self._agent_loop.run(
                    agent=self._agent,
                    message=question,
                    session=session,
                    customer_id=payload.customer_id,
                )
            except SessionArchiveUnavailable as exc:
                logger.exception("Durable session archive is unavailable")
                raise ChatServiceError(
                    "会话永久存储暂时不可用，当前消息没有发送给模型，"
                    "请稍后重试。",
                    status_code=503,
                ) from exc
            except asyncio.CancelledError:
                await self._mark_turn_safely(
                    turn_id,
                    status="cancelled",
                    error_detail="客户端中断了本次回复。",
                )
                raise
            except ChatServiceError:
                raise
            except Exception as exc:
                logger.exception("Agent loop run failed")
                await self._mark_turn_safely(
                    turn_id,
                    status="failed",
                    error_detail="模型调用失败，请检查模型配置或网络。",
                )
                raise ChatServiceError(
                    "模型调用失败，请检查 YAML 中的 Base URL、模型名称、"
                    "密钥或网络。",
                    status_code=502,
                ) from exc

        tool_calls = list(dict.fromkeys(loop_result.context.tool_calls))
        response = self._response(
            turn_id=turn_id,
            conversation_id=conversation_id,
            answer=loop_result.answer,
            context=loop_result.context,
            tool_calls=tool_calls,
        )
        try:
            await self._archive.update_turn(
                turn_id,
                status="completed",
                analysis=response.analysis,
                answer=response.answer,
                products=[
                    product.model_dump(mode="json")
                    for product in response.products
                ],
                next_questions=response.next_questions,
                tool_calls=response.tool_calls,
            )
        except SessionArchiveUnavailable as exc:
            raise ChatServiceError(
                "回复已完成，但会话状态保存失败，请稍后刷新。",
                status_code=503,
            ) from exc
        return response

    async def stream(
        self,
        payload: ChatRequest,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        conversation_id = payload.conversation_id or uuid.uuid4().hex
        turn_id = payload.turn_id or uuid.uuid4().hex
        question = payload.message.strip()

        async with self._store.lock(conversation_id):
            yield (
                "meta",
                {
                    "conversation_id": conversation_id,
                    "turn_id": turn_id,
                    "agent": self._settings.agent.name,
                    "provider": self._settings.model.provider,
                    "model": self._settings.model.name,
                },
            )

            try:
                await self._archive.ensure_conversation(
                    conversation_id,
                    customer_id=payload.customer_id,
                    metadata={
                        "agent": self._settings.agent.name,
                        "provider": self._settings.model.provider,
                        "model": self._settings.model.name,
                    },
                )
                existing_turn = await self._archive.begin_turn(
                    turn_id=turn_id,
                    conversation_id=conversation_id,
                    customer_id=payload.customer_id,
                    question=question,
                )
                if (
                    existing_turn["conversation_id"] != conversation_id
                    or int(existing_turn["customer_id"])
                    != payload.customer_id
                ):
                    yield (
                        "error",
                        {"detail": "该消息编号已被其他会话使用。"},
                    )
                    return
                if existing_turn["status"] == "completed":
                    response = self._response_from_turn(existing_turn)
                    yield ("done", response.model_dump(mode="json"))
                    return
                await self._archive.update_turn(
                    turn_id,
                    status="streaming",
                )
                session = await self._prepare_session(
                    conversation_id,
                    payload,
                )
                parser = AgentStreamParser()
                raw_chunks: list[str] = []
                seen_tools: list[str] = []
                loop_result = None
                agent_events = self._agent_loop.stream(
                    agent=self._agent,
                    message=question,
                    session=session,
                    customer_id=payload.customer_id,
                )
                try:
                    async for event in agent_events:
                        if isinstance(event, AgentLoopDelta):
                            raw_chunks.append(event.delta)
                            for delta in parser.feed(event.delta):
                                yield (
                                    "delta",
                                    {
                                        "channel": delta.channel,
                                        "delta": delta.content,
                                    },
                                )
                        elif isinstance(event, AgentLoopToolCall):
                            if event.name not in seen_tools:
                                seen_tools.append(event.name)
                        elif isinstance(event, AgentLoopStepStarted):
                            yield (
                                "step.started",
                                {
                                    "id": event.step_id,
                                    "label": event.label,
                                },
                            )
                        elif isinstance(event, AgentLoopStepCompleted):
                            yield (
                                "step.completed",
                                {
                                    "id": event.step_id,
                                    "label": event.label,
                                },
                            )
                        elif isinstance(event, AgentLoopStepFailed):
                            yield (
                                "step.failed",
                                {
                                    "id": event.step_id,
                                    "label": event.label,
                                },
                            )
                        elif isinstance(event, AgentLoopCompleted):
                            loop_result = event.result
                finally:
                    await agent_events.aclose()

                for delta in parser.finish():
                    yield (
                        "delta",
                        {
                            "channel": delta.channel,
                            "delta": delta.content,
                        },
                    )

                if loop_result is None:
                    raise RuntimeError(
                        "Agent stream completed without a final result"
                    )

                answer = loop_result.answer or "".join(raw_chunks).strip()
                tool_calls = list(
                    dict.fromkeys(
                        [*loop_result.context.tool_calls, *seen_tools]
                    )
                )
                response = self._response(
                    turn_id=turn_id,
                    conversation_id=conversation_id,
                    answer=answer,
                    context=loop_result.context,
                    tool_calls=tool_calls,
                )
                await self._archive.update_turn(
                    turn_id,
                    status="completed",
                    analysis=response.analysis,
                    answer=response.answer,
                    products=[
                        product.model_dump(mode="json")
                        for product in response.products
                    ],
                    next_questions=response.next_questions,
                    tool_calls=response.tool_calls,
                )
                yield ("done", response.model_dump(mode="json"))
            except asyncio.CancelledError:
                await self._mark_turn_safely(
                    turn_id,
                    status="cancelled",
                    error_detail="客户端中断了本次回复。",
                )
                raise
            except SessionArchiveUnavailable:
                logger.exception("Durable session archive is unavailable")
                await self._mark_turn_safely(
                    turn_id,
                    status="failed",
                    error_detail="会话永久存储暂时不可用。",
                )
                yield (
                    "error",
                    {"detail": "会话永久存储暂时不可用，请稍后重试。"},
                )
            except Exception:
                logger.exception("Agent streaming run failed")
                await self._mark_turn_safely(
                    turn_id,
                    status="failed",
                    error_detail="模型调用失败，请检查模型配置或网络。",
                )
                yield (
                    "error",
                    {
                        "detail": (
                            "模型调用失败，请检查 YAML 中的 Base URL、"
                            "模型名称、密钥或网络。"
                        )
                    },
                )

    async def _prepare_session(
        self,
        conversation_id: str,
        payload: ChatRequest,
    ) -> CachedPersistentSession:
        session = self._store.session(
            conversation_id,
            customer_id=payload.customer_id,
        )
        existing = await session.get_items()
        if not existing and payload.history:
            await session.add_items(
                [
                    {"role": item.role, "content": item.content}
                    for item in payload.history
                ]
            )
        return session

    def _response(
        self,
        *,
        turn_id: str,
        conversation_id: str,
        answer: str,
        context: ShoppingContext,
        tool_calls: list[str],
    ) -> ChatResponse:
        products = recommended_products(answer, context)
        parsed = parse_agent_response(
            answer,
            products=products,
            tool_calls=tool_calls,
        )
        return ChatResponse(
            analysis=parsed.analysis,
            answer=parsed.answer,
            conversation_id=conversation_id,
            agent=self._settings.agent.name,
            provider=self._settings.model.provider,
            model=self._settings.model.name,
            products=products,
            next_questions=parsed.next_questions,
            tool_calls=tool_calls,
            turn_id=turn_id,
        )

    def _response_from_turn(self, turn: dict[str, Any]) -> ChatResponse:
        return ChatResponse(
            analysis=str(turn.get("analysis") or ""),
            answer=str(turn.get("answer") or ""),
            conversation_id=str(turn["conversation_id"]),
            agent=self._settings.agent.name,
            provider=self._settings.model.provider,
            model=self._settings.model.name,
            products=[
                ProductRead.model_validate(product)
                for product in turn.get("products") or []
            ],
            next_questions=list(turn.get("next_questions") or [])[:3],
            tool_calls=list(turn.get("tool_calls") or []),
            turn_id=str(turn["_id"]),
        )

    async def _mark_turn_safely(
        self,
        turn_id: str,
        *,
        status: str,
        error_detail: str,
    ) -> None:
        try:
            await self._archive.update_turn(
                turn_id,
                status=status,
                error_detail=error_detail,
            )
        except SessionArchiveUnavailable:
            logger.warning(
                "Could not persist turn terminal state turn=%s status=%s",
                turn_id,
                status,
            )


def ensure_model_configured(settings: Settings) -> None:
    if settings.model_configured:
        return
    raise ChatServiceError(
        "模型配置不完整；服务已启动，但暂时不能调用模型。"
        "请运行 make config-ui，填写 Base URL 和 API 密钥，"
        "选择可用模型并保存到 config/config.yaml 后重启。",
        status_code=503,
    )
