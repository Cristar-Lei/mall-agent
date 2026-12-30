from app.response_parser import parse_agent_response


def test_parses_structured_response_and_limits_questions():
    raw = """
<analysis>
明白了，我会重点关注开发性能与预算。
</analysis>
<result>
**联想 拯救者 Y7000P** 更适合长时间开发。
</result>
<next_questions>
- 这两款具体怎么选？
- 哪款更便宜？
- 有续航更好的吗？
- 第四个问题应被丢弃
</next_questions>
""".strip()

    parsed = parse_agent_response(
        raw,
        products=[{"id": 1}, {"id": 2}],
        tool_calls=["search_products"],
    )

    assert parsed.analysis == "明白了，我会重点关注开发性能与预算。"
    assert parsed.answer == "**联想 拯救者 Y7000P** 更适合长时间开发。"
    assert parsed.next_questions == [
        "这两款具体怎么选？",
        "哪款更便宜？",
        "有续航更好的吗？",
    ]


def test_falls_back_when_model_does_not_follow_tags():
    parsed = parse_agent_response(
        "华硕 天选 5 Pro 价格更低，适合预算优先。",
        products=[{"id": 1}, {"id": 2}],
        tool_calls=["search_products"],
    )

    assert "核心配置、价格与适用场景" in parsed.analysis
    assert parsed.answer == "华硕 天选 5 Pro 价格更低，适合预算优先。"
    assert parsed.next_questions == [
        "这两款具体怎么选？",
        "哪款更便宜？",
        "还有更适合我的型号吗？",
    ]


def test_order_tool_uses_order_specific_fallback():
    parsed = parse_agent_response(
        "最近一笔订单是未付款状态。",
        products=[],
        tool_calls=["list_orders"],
    )

    assert "订单记录" in parsed.analysis
    assert parsed.next_questions[0] == "最近的订单现在是什么状态？"
