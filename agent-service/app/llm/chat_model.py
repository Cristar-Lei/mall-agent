from __future__ import annotations

from agents import OpenAIChatCompletionsModel
from openai import AsyncOpenAI

from ..config import ModelConfig


def build_chat_model(config: ModelConfig) -> OpenAIChatCompletionsModel:
    """Build the HTTP-backed chat model used by the Agent."""
    client = AsyncOpenAI(
        # A non-empty placeholder lets the service start without a key.
        # The chat endpoint blocks before any real model request is made.
        api_key=config.api_key or "not-configured",
        base_url=config.base_url or "https://example.invalid/v1",
        timeout=config.timeout_seconds,
    )
    return OpenAIChatCompletionsModel(
        model=config.name or "unconfigured-model",
        openai_client=client,
    )
