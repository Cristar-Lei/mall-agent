from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from typing import Any

from agents import Agent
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
from ..storage import (
    CachedPersistentSession,
    ContentCache,
    MongoConversationArchive,
    RedisSessionCache,
    SessionArchiveUnavailable,
    SessionCacheUnavailable,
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

WELCOME_FALLBACKS = (
    "你好，我是恩静。先说说预算或想看的商品类型吧，我来帮你筛选。",
    "你好，我是恩静。你打算在什么场景使用？我可以按日常需求帮你挑。",
    "你好，我是恩静。如果还在纠结，告诉我最在意的一点，我们一起比较。",
    "你好，我是恩静。想先看看几款候选商品吗？我来帮你整理和对比。",
    "嗨，我是恩静。想买点什么？直接告诉我你的想法就好。",
    "你好，我是恩静。眼下最想解决什么购物问题？我们从那里开始。",
)

COLD_START_QUESTIONS = (
    "帮我挑一台适合写代码的笔记本",
    "预算 8000 元，偶尔玩 3A 游戏，怎么选？",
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
        cache: RedisSessionCache,
        archive: MongoConversationArchive,
    ) -> None:
        self._agent = agent
        self._welcome_agent = welcome_agent
        self._agent_loop = agent_loop
        self._settings = settings
        self._cache = cache
        self._archive = archive
        self._cache_prefix = settings.session_cache.key_prefix.strip(":")
        self._content_cache = ContentCache(cache, self._cache_prefix)
        welcome_basis = "|".join(
            (
                str(getattr(welcome_agent, "name", "")),
                settings.agent.name,
                settings.model.provider,
                settings.model.name,
                settings.model.base_url,
                str(settings.model.temperature),
                str(settings.model.max_tokens),
                str(getattr(welcome_agent, "instructions", "")),
            )
        )
        self._welcome_fingerprint = hashlib.sha256(
            welcome_basis.encode("utf-8")
        ).hexdigest()[:16]
        self._sessions: dict[str, CachedPersistentSession] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    def _session_cache_key(self, conversation_id: str) -> str:
        return f"{self._cache_prefix}:session:{conversation_id}"

    def _new_session(
        self,
        conversation_id: str,
        *,
        customer_id: int,
    ) -> CachedPersistentSession:
        return CachedPersistentSession(
            conversation_id,
            cache=self._cache,
            archive=self._archive,
            cache_key=self._session_cache_key(conversation_id),
            metadata={
                "customer_id": customer_id,
                "agent": self._settings.agent.name,
                "provider": self._settings.model.provider,
                "model": self._settings.model.name,
            },
            history_limit=self._settings.runtime.max_history_items,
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
            try:
                # MongoDB is authoritative. Redis only accelerates reads and
                # can be rebuilt after a miss or cache loss.
                session = self._sessions.setdefault(
                    conversation_id,
                    self._new_session(
                        conversation_id,
                        customer_id=payload.customer_id,
                    ),
                )
                existing = await session.get_items()
                if not existing and payload.history:
                    await session.add_items(
                        [
                            {"role": item.role, "content": item.content}
                            for item in payload.history
                        ]
                    )
                loop_result = await self._agent_loop.run(
                    agent=self._agent,
                    message=payload.message.strip(),
                    session=session,
                    customer_id=payload.customer_id,
                )
            except SessionArchiveUnavailable as exc:
                logger.exception("Durable session archive is unavailable")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "会话永久存储暂时不可用，当前消息没有发送给模型，"
                        "请稍后重试。"
                    ),
                ) from exc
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
                    self._new_session(
                        conversation_id,
                        customer_id=payload.customer_id,
                    ),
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
            except SessionArchiveUnavailable:
                logger.exception("Durable session archive is unavailable")
                yield (
                    "error",
                    {"detail": "会话永久存储暂时不可用，请稍后重试。"},
                )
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
        variation = payload.variation or uuid.uuid4().hex
        digest = hashlib.sha256(variation.encode("utf-8")).digest()
        angle_index = int.from_bytes(digest[:2], "big") % len(WELCOME_ANGLES)
        angle = WELCOME_ANGLES[angle_index]
        cache_key = self._content_cache.key(
            "welcome",
            self._welcome_fingerprint,
            angle_index,
        )

        cached = await self._content_cache.get(cache_key)
        if cached:
            greeting, questions = self._decode_welcome_cache(cached)
            return self._welcome_response(greeting, questions)

        if not self._settings.model_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "模型配置不完整，且开场白缓存未命中。"
                    "请先运行 make config-ui 完成模型配置。"
                ),
            )

        prompt = (
            "请为一段全新的导购会话生成一条简短、自然的开场白。\n"
            f"本条开场白采用的切入角度：{angle}\n"
            "请只输出开场白正文。"
        )
        try:
            greeting = await self._agent_loop.run_welcome(
                agent=self._welcome_agent,
                prompt=prompt,
            )
        except Exception as exc:
            logger.exception("Welcome generation failed")
            greeting = WELCOME_FALLBACKS[angle_index]
            return self._welcome_response(
                greeting,
                list(COLD_START_QUESTIONS),
            )

        greeting = self._normalize_greeting(greeting)
        await self._content_cache.set(
            cache_key,
            json.dumps(
                {
                    "greeting": greeting,
                    "cold_start_questions": list(COLD_START_QUESTIONS),
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            ttl_seconds=self._settings.session_cache.welcome_ttl_seconds,
        )
        return self._welcome_response(
            greeting,
            list(COLD_START_QUESTIONS),
        )

    def _welcome_response(
        self,
        greeting: str,
        questions: list[str],
    ) -> WelcomeResponse:
        return WelcomeResponse(
            greeting=greeting,
            cold_start_questions=questions,
            agent=self._settings.agent.name,
            provider=self._settings.model.provider,
            model=self._settings.model.name,
        )

    @staticmethod
    def _decode_welcome_cache(cached: str) -> tuple[str, list[str]]:
        try:
            payload = json.loads(cached)
        except (TypeError, ValueError):
            # Compatibility with the previous raw-string cache format.
            return cached, list(COLD_START_QUESTIONS)
        if not isinstance(payload, dict):
            return cached, list(COLD_START_QUESTIONS)
        greeting = payload.get("greeting")
        questions = payload.get("cold_start_questions")
        if not isinstance(greeting, str) or not greeting:
            return cached, list(COLD_START_QUESTIONS)
        if not isinstance(questions, list) or not all(
            isinstance(question, str) and question
            for question in questions
        ):
            questions = list(COLD_START_QUESTIONS)
        return greeting, questions[:3]

    @staticmethod
    def _normalize_greeting(greeting: str) -> str:
        normalized = re.sub(r"\s+", " ", greeting).strip().strip("\"'“”")
        normalized = re.sub(
            r"^(?:恩静|助手|AI)\s*[:：]\s*",
            "",
            normalized,
            flags=re.I,
        )
        return (
            normalized[:240]
            or "你好，我是恩静。今天想先从哪件商品或哪个需求聊起？"
        )

    async def delete_conversation(self, conversation_id: str) -> None:
        lock = self._locks[conversation_id]
        async with lock:
            try:
                await self._archive.delete_conversation(conversation_id)
            except SessionArchiveUnavailable as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="会话永久存储暂时不可用，未能删除会话。",
                ) from exc
            self._sessions.pop(conversation_id, None)
            try:
                await self._cache.delete(
                    self._session_cache_key(conversation_id)
                )
            except SessionCacheUnavailable:
                logger.warning(
                    "Conversation archived deletion succeeded but cache cleanup "
                    "failed conv=%s",
                    conversation_id,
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
