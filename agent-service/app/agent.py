from __future__ import annotations

from agents import Agent, ModelSettings

from .config import Settings
from .llm import build_chat_model
from .tools import MallClient, ShoppingContext, build_tools


def _load_instructions(settings: Settings) -> str:
    prompt_path = settings.resolve_prompt_path()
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
        instructions=_load_instructions(settings),
        model=build_chat_model(settings.model),
        model_settings=ModelSettings(
            temperature=settings.model.temperature,
            max_tokens=settings.model.max_tokens,
        ),
        tools=build_tools(mall_client),
    )

