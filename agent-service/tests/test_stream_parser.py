from app.stream_parser import AgentStreamParser


def collect_deltas(chunks: list[str]) -> dict[str, str]:
    parser = AgentStreamParser()
    deltas = []
    for chunk in chunks:
        deltas.extend(parser.feed(chunk))
    deltas.extend(parser.finish())

    result = {"analysis": "", "answer": ""}
    for delta in deltas:
        result[delta.channel] += delta.content
    return result


def test_stream_parser_keeps_sections_when_tags_split_across_chunks():
    raw = """
<analysis>
明白，我会重点比较性能和预算。
</analysis>

<result>
**联想 拯救者 Y7000P** 更适合长时间开发。
</result>

<next_questions>
- 这两款具体怎么选？
- 哪款更便宜？
</next_questions>
""".strip()

    result = collect_deltas(list(raw))

    assert result["analysis"].strip() == "明白，我会重点比较性能和预算。"
    assert result["answer"].strip() == "**联想 拯救者 Y7000P** 更适合长时间开发。"
    assert "<analysis>" not in result["analysis"]
    assert "</result>" not in result["answer"]
    assert "next_questions" not in result["answer"]


def test_stream_parser_accepts_markdown_fence_around_tags():
    chunks = [
        "```markdown\n",
        "<analysis>\n公开分析\n</analysis>\n",
        "<result>\n流式结果\n</result>\n",
        "```",
    ]

    result = collect_deltas(chunks)

    assert result["analysis"].strip() == "公开分析"
    assert result["answer"].strip() == "流式结果"
    assert "```" not in result["answer"]


def test_stream_parser_streams_plain_text_as_answer_fallback():
    parser = AgentStreamParser()

    first = parser.feed("普通模型输出")
    second = parser.feed("继续输出")
    final = parser.finish()

    assert "".join(item.content for item in first) == "普通模型输出"
    assert "".join(item.content for item in second) == "继续输出"
    assert final == []
    assert all(item.channel == "answer" for item in [*first, *second])


def test_stream_parser_does_not_leak_partial_closing_tag():
    parser = AgentStreamParser()

    first = parser.feed("<analysis>公开分析内容</analys")
    second = parser.feed("is><result>结果</result>")

    first_text = "".join(item.content for item in first)
    second_text = "".join(item.content for item in second)

    assert first_text == "公开分析内容"
    assert "</analys" not in first_text
    assert second_text == "结果"
