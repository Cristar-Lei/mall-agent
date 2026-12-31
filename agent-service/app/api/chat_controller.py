from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any

from agents import Agent, SessionSettings, SQLiteSession
from fastapi import HTTPException, status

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
from ..stream_parser import AgentStreamParser
from ..schemas import (
    ChatRequest,
    ChatResponse,
    ProductRead,
    WelcomeRequest,
    WelcomeResponse,
)
from ..tools import ShoppingContext

logger = logging.getLogger(__name__)

WELCOME_ANGLES = (
    "从用户可能最先想到的预算或商品类型开始",
    "从使用场景和日常用途开始",
    "从“最纠结哪一点”开始，降低用户开口压力",
    "从帮用户比较和筛选候选商品开始",
    "从轻松随意的熟人式问候开始",
    "从直接询问用户眼下想解决什么问题开始",
)


class ChatController:
    """Controls the chat request flow from FastAPI down to the Agent."""

    def __init__(
        self,
        *,
        agent: Agent[ShoppingContext],
        welcome_agent: Agent[None],
        agent_loop: AgentLoop,
        settings: Settings,
    ) -> None:
        self._agent = agent
        self._welcome_agent = welcome_agent
        self._agent_loop = agent_loop
        self._settings = settings
        self._db_path = settings.resolve_history_db_path()
        self._sessions: dict[str, SQLiteSession] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _new_session(self, conversation_id: str) -> SQLiteSession:
        if self._db_path != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)  # type: ignore[union-attr]
        return SQLiteSession(
            conversation_id,
            db_path=self._db_path,
            session_settings=SessionSettings(
                limit=self._settings.runtime.max_history_items,
            ),
        )

    def ensure_model_configured(self) -> None:
        if not self._settings.model_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "模型配置不完整；服务已启动，但暂时不能调用模型。"
                    "请运行 make config-ui，填写 Base URL 和 API 密钥，"
                    "选择可用模型并保存到 config/config.yaml 后重启。"
                ),
            )

    async def handle(self, payload: ChatRequest) -> ChatResponse:
        if not self._settings.model_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "模型配置不完整；服务已启动，但暂时不能调用模型。"
                    "请运行 make config-ui，填写 Base URL 和 API 密钥，"
                    "选择可用模型并保存到 config/config.yaml 后重启。"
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
        tool_calls = list(dict.fromkeys(loop_result.context.tool_calls))
        parsed = parse_agent_response(
            loop_result.answer,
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
        )

    async def stream(
        self,
        payload: ChatRequest,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        conversation_id = payload.conversation_id or uuid.uuid4().hex
        lock = self._locks[conversation_id]

        async with lock:
            yield (
                "meta",
                {
                    "conversation_id": conversation_id,
                    "agent": self._settings.agent.name,
                    "provider": self._settings.model.provider,
                    "model": self._settings.model.name,
                },
            )

            try:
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

                parser = AgentStreamParser()
                raw_chunks: list[str] = []
                seen_tools: list[str] = []
                loop_result = None
                agent_events = self._agent_loop.stream(
                    agent=self._agent,
                    message=payload.message.strip(),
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
                products = self._recommended_products(
                    answer,
                    loop_result.context,
                )
                tool_calls = list(
                    dict.fromkeys(
                        [*loop_result.context.tool_calls, *seen_tools]
                    )
                )
                parsed = parse_agent_response(
                    answer,
                    products=products,
                    tool_calls=tool_calls,
                )
                response = ChatResponse(
                    analysis=parsed.analysis,
                    answer=parsed.answer,
                    conversation_id=conversation_id,
                    agent=self._settings.agent.name,
                    provider=self._settings.model.provider,
                    model=self._settings.model.name,
                    products=products,
                    next_questions=parsed.next_questions,
                    tool_calls=tool_calls,
                )
                yield ("done", response.model_dump(mode="json"))
            except Exception:
                logger.exception("Agent streaming run failed")
                yield (
                    "error",
                    {
                        "detail": (
                            "模型调用失败，请检查 YAML 中的 Base URL、"
                            "模型名称、密钥或网络。"
                        )
                    },
                )

    async def generate_welcome(self, payload: WelcomeRequest) -> WelcomeResponse:
        if not self._settings.model_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "模型配置不完整，暂时不能生成新会话开场白。"
                    "请先运行 make config-ui 完成模型配置。"
                ),
            )

        variation = payload.variation or uuid.uuid4().hex
        digest = hashlib.sha256(variation.encode("utf-8")).digest()
        angle = WELCOME_ANGLES[int.from_bytes(digest[:2], "big") % len(WELCOME_ANGLES)]
        prompt = (
            "请为一段全新的导购会话生成一条与以往不同的开场白。\n"
            f"本轮变化编号：{variation}\n"
            f"本轮可尝试的切入角度：{angle}\n"
            "请只输出开场白正文。"
        )
        try:
            greeting = await self._agent_loop.run_welcome(
                agent=self._welcome_agent,
                prompt=prompt,
            )
        except Exception as exc:
            logger.exception("Welcome generation failed")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="开场白生成失败，请检查模型服务和网络。",
            ) from exc

        greeting = re.sub(r"\s+", " ", greeting).strip().strip("\"'“”")
        greeting = re.sub(r"^(?:恩静|助手|AI)\s*[:：]\s*", "", greeting, flags=re.I)
        if not greeting:
            greeting = "你好，我是恩静。今天想先从哪件商品或哪个需求聊起？"
        return WelcomeResponse(
            greeting=greeting[:240],
            agent=self._settings.agent.name,
            provider=self._settings.model.provider,
            model=self._settings.model.name,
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
            selected = mentioned
        elif context.last_search_ids:
            by_id = {int(product["id"]): product for product in seen}
            selected = [
                by_id[product_id]
                for product_id in context.last_search_ids
                if product_id in by_id
            ]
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
