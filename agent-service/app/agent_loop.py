from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass

from agents import (
    Agent,
    ModelSettings,
    RawResponsesStreamEvent,
    RunConfig,
    RunItemStreamEvent,
    Runner,
    Session,
)
from agents.exceptions import ModelBehaviorError

from .agent import welcome_max_tokens
from .config import Settings
from .step_summary import (
    StepLabels,
    summarize_model_step,
    summarize_tool_step,
)
from .tools import ShoppingContext

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentLoopResult:
    answer: str
    context: ShoppingContext


@dataclass(frozen=True)
class AgentLoopDelta:
    delta: str


@dataclass(frozen=True)
class AgentLoopToolCall:
    name: str


@dataclass(frozen=True)
class AgentLoopStepStarted:
    step_id: str
    label: str


@dataclass(frozen=True)
class AgentLoopStepCompleted:
    step_id: str
    label: str


@dataclass(frozen=True)
class AgentLoopStepFailed:
    step_id: str
    label: str


@dataclass(frozen=True)
class AgentLoopCompleted:
    result: AgentLoopResult


AgentStreamEvent = (
    AgentLoopDelta
    | AgentLoopToolCall
    | AgentLoopStepStarted
    | AgentLoopStepCompleted
    | AgentLoopStepFailed
    | AgentLoopCompleted
)


class AgentLoop:
    """Executes one ReAct run through the OpenAI Agents SDK."""

    def __init__(self, settings: Settings) -> None:
        self._max_turns = settings.runtime.max_turns
        self._welcome_max_tokens = welcome_max_tokens(settings)

    async def run(
        self,
        *,
        agent: Agent[ShoppingContext],
        message: str,
        session: Session,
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

    async def stream(
        self,
        *,
        agent: Agent[ShoppingContext],
        message: str,
        session: Session,
        customer_id: int,
    ) -> AsyncIterator[AgentStreamEvent]:
        context = ShoppingContext(customer_id=customer_id)
        result = Runner.run_streamed(
            agent,
            message,
            context=context,
            session=session,
            run_config=RunConfig(tracing_disabled=True),
            max_turns=self._max_turns,
        )
        streamed_text: list[str] = []
        open_steps: dict[str, StepLabels] = {}
        tool_step_queue: list[str] = []
        tool_step_by_call: dict[str, str] = {}
        active_model: tuple[str, StepLabels] | None = None
        has_used_tool = False
        model_count = 0
        tool_count = 0

        def start_model_step() -> AgentLoopStepStarted:
            nonlocal active_model, model_count
            model_count += 1
            step_id = f"model-{model_count}"
            labels = summarize_model_step(after_tool=has_used_tool)
            open_steps[step_id] = labels
            active_model = (step_id, labels)
            return AgentLoopStepStarted(
                step_id=step_id,
                label=labels.started,
            )

        try:
            async for event in result.stream_events():
                if isinstance(event, RawResponsesStreamEvent):
                    data = event.data
                    event_type = getattr(data, "type", None)

                    if event_type == "response.created":
                        if active_model is None:
                            yield start_model_step()
                        continue

                    if event_type in {
                        "response.completed",
                        "response.failed",
                    }:
                        if active_model is not None:
                            step_id, labels = active_model
                            active_model = None
                            open_steps.pop(step_id, None)
                            if event_type == "response.completed":
                                yield AgentLoopStepCompleted(
                                    step_id=step_id,
                                    label=labels.completed,
                                )
                            else:
                                yield AgentLoopStepFailed(
                                    step_id=step_id,
                                    label=labels.failed,
                                )
                        continue

                    if event_type == "response.output_text.delta":
                        if active_model is None:
                            yield start_model_step()
                        delta = getattr(data, "delta", "")
                        if isinstance(delta, str) and delta:
                            streamed_text.append(delta)
                            yield AgentLoopDelta(delta=delta)
                    continue

                if not isinstance(event, RunItemStreamEvent):
                    continue

                if event.name == "tool_called":
                    name = self._tool_name(event.item)
                    call_id = self._item_call_id(event.item)
                    tool_count += 1
                    step_id = f"tool-{tool_count}"
                    labels = summarize_tool_step(name)
                    open_steps[step_id] = labels
                    tool_step_queue.append(step_id)
                    if call_id:
                        tool_step_by_call[call_id] = step_id
                    has_used_tool = True
                    if name:
                        yield AgentLoopToolCall(name=name)
                    yield AgentLoopStepStarted(
                        step_id=step_id,
                        label=labels.started,
                    )
                    continue

                if event.name == "tool_output":
                    step_id = self._take_tool_step(
                        event.item,
                        tool_step_queue,
                        tool_step_by_call,
                    )
                    labels = open_steps.pop(step_id, None) if step_id else None
                    if step_id and labels:
                        if self._tool_output_failed(event.item):
                            yield AgentLoopStepFailed(
                                step_id=step_id,
                                label=labels.failed,
                            )
                        else:
                            yield AgentLoopStepCompleted(
                                step_id=step_id,
                                label=labels.completed,
                            )
                    continue

                if (
                    event.name == "message_output_created"
                    and active_model is not None
                ):
                    step_id, labels = active_model
                    active_model = None
                    open_steps.pop(step_id, None)
                    yield AgentLoopStepCompleted(
                        step_id=step_id,
                        label=labels.completed,
                    )
        except Exception:
            for step_id, labels in list(open_steps.items()):
                yield AgentLoopStepFailed(
                    step_id=step_id,
                    label=labels.failed,
                )
            open_steps.clear()
            raise
        finally:
            if getattr(result, "is_complete", True) is False:
                cancel = getattr(result, "cancel", None)
                if callable(cancel):
                    cancel()

        for step_id, labels in list(open_steps.items()):
            yield AgentLoopStepCompleted(
                step_id=step_id,
                label=labels.completed,
            )

        final_answer = str(result.final_output or "").strip()
        if not final_answer:
            final_answer = "".join(streamed_text).strip()
        yield AgentLoopCompleted(
            result=AgentLoopResult(
                answer=final_answer,
                context=context,
            )
        )

    @staticmethod
    def _tool_name(item: object) -> str:
        name = getattr(item, "tool_name", None) or getattr(item, "name", None)
        if not name:
            raw_item = getattr(item, "raw_item", None)
            if isinstance(raw_item, dict):
                name = raw_item.get("name")
            else:
                name = getattr(raw_item, "name", None)
        return name.strip() if isinstance(name, str) else ""

    @staticmethod
    def _item_call_id(item: object) -> str:
        call_id = getattr(item, "call_id", None)
        if call_id is None:
            raw_item = getattr(item, "raw_item", None)
            if isinstance(raw_item, dict):
                call_id = raw_item.get("call_id") or raw_item.get("id")
            else:
                call_id = getattr(raw_item, "call_id", None) or getattr(
                    raw_item,
                    "id",
                    None,
                )
        return str(call_id) if call_id is not None else ""

    @staticmethod
    def _take_tool_step(
        item: object,
        pending: list[str],
        by_call: dict[str, str],
    ) -> str:
        call_id = AgentLoop._item_call_id(item)
        step_id = by_call.pop(call_id, None) if call_id else None
        if step_id is None:
            while pending and step_id is None:
                candidate = pending.pop(0)
                if candidate not in by_call.values():
                    step_id = candidate
        else:
            if step_id in pending:
                pending.remove(step_id)
        return step_id or ""

    @staticmethod
    def _tool_output_failed(item: object) -> bool:
        output = getattr(item, "output", None)
        if isinstance(output, dict):
            payload = output
        elif isinstance(output, str):
            try:
                payload = json.loads(output)
            except ValueError:
                return False
        else:
            return False
        return isinstance(payload, dict) and bool(payload.get("error"))

    async def run_welcome(self, *, agent: Agent[None], prompt: str) -> str:
        run_config = RunConfig(
            tracing_disabled=True,
            model_settings=ModelSettings(
                temperature=0.95,
                max_tokens=self._welcome_max_tokens,
            ),
        )
        try:
            result = await Runner.run(
                agent,
                prompt,
                run_config=run_config,
                max_turns=1,
            )
        except ModelBehaviorError:
            logger.warning(
                "Welcome model returned an invalid or empty response; retrying once"
            )
            result = await Runner.run(
                agent,
                prompt,
                run_config=RunConfig(
                    tracing_disabled=True,
                    model_settings=ModelSettings(
                        temperature=0.4,
                        max_tokens=self._welcome_max_tokens,
                    ),
                ),
                max_turns=1,
            )
        return str(result.final_output or "").strip()
