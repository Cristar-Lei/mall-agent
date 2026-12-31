from __future__ import annotations

import json
from typing import Any

from ..response_parser import parse_agent_response
from ..schemas import ConversationTurnRead
from ..tools import ShoppingContext
from .products import recommended_products


def _content_text(item: dict[str, Any]) -> str:
    content = item.get("content")
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        text = block.get("text")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    return "\n".join(parts).strip()


def _decode_tool_output(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _remember_tool_products(
    context: ShoppingContext,
    payload: Any,
) -> None:
    if not isinstance(payload, dict) or "error" in payload:
        return
    products = payload.get("products")
    if isinstance(products, list):
        valid: list[dict[str, Any]] = []
        for product in products:
            if not isinstance(product, dict):
                continue
            context.remember_product(product)
            valid.append(product)
        try:
            context.last_search_ids = [int(product["id"]) for product in valid]
        except (KeyError, TypeError, ValueError):
            context.last_search_ids = []
        return
    if "id" in payload and "name" in payload:
        context.remember_product(payload)


def restore_transcript(
    conversation_id: str,
    items: list[dict[str, Any]],
) -> tuple[str, list[ConversationTurnRead]]:
    """Convert archived Agents SDK items into public UI transcript turns."""
    first_message = ""
    turns: list[ConversationTurnRead] = []
    pending_question = ""
    context: ShoppingContext | None = None

    for item in items:
        role = item.get("role")
        item_type = item.get("type")

        if role == "user":
            question = _content_text(item)
            if not question:
                continue
            if not first_message:
                first_message = question
            pending_question = question
            context = ShoppingContext(customer_id=0)
            continue

        if item_type == "function_call":
            if context is None:
                context = ShoppingContext(customer_id=0)
            name = item.get("name")
            if isinstance(name, str) and name:
                context.tool_calls.append(name)
            continue

        if item_type == "function_call_output":
            if context is not None:
                _remember_tool_products(
                    context,
                    _decode_tool_output(item.get("output")),
                )
            continue

        if role != "assistant" or not pending_question:
            continue
        raw_answer = _content_text(item)
        if not raw_answer:
            continue
        current_context = context or ShoppingContext(customer_id=0)
        products = recommended_products(raw_answer, current_context)
        parsed = parse_agent_response(
            raw_answer,
            products=products,
            tool_calls=current_context.tool_calls,
        )
        item_id = item.get("id")
        turn_id = (
            item_id
            if isinstance(item_id, str) and item_id
            else f"{conversation_id}-{len(turns) + 1}"
        )
        turns.append(
            ConversationTurnRead(
                id=turn_id,
                question=pending_question,
                analysis=parsed.analysis,
                answer=parsed.answer,
                products=products,
                next_questions=parsed.next_questions,
            )
        )
        pending_question = ""
        context = None

    return first_message, turns
