from __future__ import annotations

from dataclasses import dataclass

from agents import Agent, RunConfig, Runner, SQLiteSession

from .config import Settings
from .tools import ShoppingContext


@dataclass(frozen=True)
class AgentLoopResult:
    answer: str
    context: ShoppingContext


class AgentLoop:
    """Executes one ReAct run through the OpenAI Agents SDK."""

    def __init__(self, settings: Settings) -> None:
        self._max_turns = settings.runtime.max_turns

    async def run(
        self,
        *,
        agent: Agent[ShoppingContext],
        message: str,
        session: SQLiteSession,
        customer_id: int,
    ) -> AgentLoopResult:
        context = ShoppingContext(customer_id=customer_id)

        # Runner.run implements the ReAct cycle:
        # 1. Reason: the model decides whether to answer or invoke a tool.
        # 2. Act: the SDK executes the function tools declared on the Agent.
        # 3. Observe: tool results are appended to the session and sent back.
        # 4. Repeat until final output is produced or max_turns is reached.
        result = await Runner.run(
            agent,
            message,
            context=context,
            session=session,
            run_config=RunConfig(tracing_disabled=True),
            max_turns=self._max_turns,
        )
        return AgentLoopResult(
            answer=str(result.final_output or "").strip(),
            context=context,
        )

    async def run_welcome(self, *, agent: Agent[None], prompt: str) -> str:
        result = await Runner.run(
            agent,
            prompt,
            run_config=RunConfig(tracing_disabled=True),
            max_turns=1,
        )
        return str(result.final_output or "").strip()
