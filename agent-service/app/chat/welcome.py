from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid

from agents import Agent

from ..agent_loop import AgentLoop
from ..config import Settings
from ..schemas import WelcomeRequest, WelcomeResponse
from ..storage import ContentCache, RedisSessionCache
from .errors import ChatServiceError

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


class WelcomeService:
    """Generates or retrieves a welcome message without touching chat history."""

    def __init__(
        self,
        *,
        welcome_agent: Agent[None],
        agent_loop: AgentLoop,
        settings: Settings,
        cache: RedisSessionCache,
    ) -> None:
        self._welcome_agent = welcome_agent
        self._agent_loop = agent_loop
        self._settings = settings
        cache_prefix = settings.session_cache.key_prefix.strip(":")
        self._content_cache = ContentCache(cache, cache_prefix)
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

    async def generate(self, payload: WelcomeRequest) -> WelcomeResponse:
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
            greeting, questions = self._decode_cache(cached)
            return self._response(greeting, questions)

        if not self._settings.model_configured:
            raise ChatServiceError(
                "模型配置不完整，且开场白缓存未命中。"
                "请先运行 make config-ui 完成模型配置。",
                status_code=503,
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
        except Exception:
            logger.exception("Welcome generation failed")
            greeting = WELCOME_FALLBACKS[angle_index]
            return self._response(greeting, list(COLD_START_QUESTIONS))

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
        return self._response(greeting, list(COLD_START_QUESTIONS))

    def _response(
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
    def _decode_cache(cached: str) -> tuple[str, list[str]]:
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
