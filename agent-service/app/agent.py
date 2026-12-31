from __future__ import annotations

from pathlib import Path

from agents import Agent, ModelSettings

from .config import Settings
from .llm import build_chat_model
from .tools import MallClient, ShoppingContext, build_tools

WELCOME_MIN_MAX_TOKENS = 512
WELCOME_MAX_MAX_TOKENS = 1024


def _load_prompt(prompt_path: Path) -> str:
    if not prompt_path.is_file():
        raise FileNotFoundError(f"Agent prompt not found: {prompt_path}")
    instructions = prompt_path.read_text(encoding="utf-8").strip()
    if not instructions:
        raise ValueError(f"Agent prompt is empty: {prompt_path}")
    return instructions


def build_agent(settings: Settings, mall: MallClient | None = None) -> Agent[ShoppingContext]:
    mall_client = mall or MallClient(settings)
    return Agent(
        name=settings.agent.name,
        instructions=_load_prompt(settings.resolve_prompt_path()),
        model=build_chat_model(settings.model),
        model_settings=ModelSettings(
            temperature=settings.model.temperature,
            max_tokens=settings.model.max_tokens,
        ),
        tools=build_tools(mall_client),
    )


def build_welcome_agent(settings: Settings) -> Agent[None]:
    return Agent(
        name=f"{settings.agent.name} · 开场白",
        instructions=_load_prompt(settings.resolve_welcome_prompt_path()),
        model=build_chat_model(settings.model),
        model_settings=ModelSettings(
            temperature=0.95,
            max_tokens=welcome_max_tokens(settings),
        ),
    )


def welcome_max_tokens(settings: Settings) -> int:
    """Keep short welcome text from exhausting reasoning-model budgets."""
    return min(
        max(settings.model.max_tokens, WELCOME_MIN_MAX_TOKENS),
        WELCOME_MAX_MAX_TOKENS,
    )

