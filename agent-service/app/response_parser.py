from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ParsedAgentResponse:
    analysis: str
    answer: str
    next_questions: list[str]


def _tag_content(raw: str, tag: str) -> str:
    match = re.search(
        rf"<{tag}>\s*(.*?)\s*</{tag}>",
        raw,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return match.group(1).strip() if match else ""


def _clean_markdown_text(value: str) -> str:
    return re.sub(r"\*\*(.*?)\*\*", r"\1", value).strip()


def _parse_questions(raw: str) -> list[str]:
    questions: list[str] = []
    for line in raw.splitlines():
        value = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        value = _clean_markdown_text(value).strip("\"'“”")
        if not value or value in questions:
            continue
        questions.append(value[:120])
    return questions[:3]


def _fallback_analysis(products: list[Any], tool_calls: list[str]) -> str:
    if "list_orders" in tool_calls:
        return "明白了，我会读取当前账号的订单记录，再根据订单状态和金额为你整理结果。"
    if products:
        return (
            "明白了，我会结合你的用途和预算，重点比较候选商品的核心配置、"
            "价格与适用场景，帮你缩小选择范围。"
        )
    return "明白了，我会先理解你的需求，再基于当前可用的业务数据为你筛选。"


def _fallback_questions(
    products: list[Any],
    tool_calls: list[str],
) -> list[str]:
    if "list_orders" in tool_calls:
        return ["最近的订单现在是什么状态？", "已付款订单接下来怎么处理？"]
    if len(products) >= 2:
        return ["这两款具体怎么选？", "哪款更便宜？", "还有更适合我的型号吗？"]
    if len(products) == 1:
        return ["它和更便宜的型号差在哪？", "还有同价位的选择吗？"]
    if products or "search_products" in tool_calls or "get_product_details" in tool_calls:
        return ["放宽预算重新看看", "换个用途再推荐"]
    return []


def parse_agent_response(
    raw_output: str,
    *,
    products: list[Any],
    tool_calls: list[str],
) -> ParsedAgentResponse:
    raw = raw_output.strip()
    if raw.startswith("```") and raw.endswith("```"):
        lines = raw.splitlines()
        if len(lines) >= 3:
            raw = "\n".join(lines[1:-1]).strip()

    analysis = _clean_markdown_text(_tag_content(raw, "analysis"))
    answer = _tag_content(raw, "result")
    questions = _parse_questions(_tag_content(raw, "next_questions"))

    if not answer:
        answer = re.sub(
            r"</?(?:analysis|result|next_questions)>",
            "",
            raw,
            flags=re.IGNORECASE,
        ).strip()
    if not analysis:
        analysis = _fallback_analysis(products, tool_calls)
    if not questions:
        questions = _fallback_questions(products, tool_calls)
    if not answer:
        answer = "我暂时没有整理出明确结果，请补充一下预算或用途后我再帮你筛选。"

    return ParsedAgentResponse(
        analysis=analysis,
        answer=answer,
        next_questions=questions[:3],
    )
