import json

from app.chat.transcript import restore_transcript


def test_restore_transcript_rebuilds_products_from_tool_output():
    product = {
        "id": 1,
        "category_id": 1,
        "sku": "TEST-1",
        "name": "联想 拯救者 Y7000P",
        "brand": "联想",
        "summary": "适合开发和游戏",
        "price": "7999.00",
        "currency": "CNY",
        "cpu": "i7-14650HX",
        "gpu": "RTX 4060",
        "memory_gb": 32,
        "storage_gb": 1024,
        "screen_description": "16 英寸 2.5K 165Hz",
        "recommendation_label": "综合首选",
        "recommendation_reason": "性能均衡",
        "status": "active",
        "images": [],
    }
    raw = (
        "<analysis>先看查询结果。</analysis>"
        "<result>推荐 **联想 拯救者 Y7000P**。</result>"
        "<next_questions>- 还有更便宜的吗？</next_questions>"
    )
    items = [
        {"role": "user", "content": "预算 8000 元，主要写代码"},
        {
            "type": "function_call",
            "name": "search_products",
            "call_id": "call-1",
        },
        {
            "type": "function_call_output",
            "call_id": "call-1",
            "output": json.dumps(
                {"count": 1, "products": [product]},
                ensure_ascii=False,
            ),
        },
        {
            "role": "assistant",
            "type": "message",
            "id": "assistant-1",
            "content": [{"type": "output_text", "text": raw}],
        },
    ]

    first_message, turns = restore_transcript("conversation-1", items)

    assert first_message == "预算 8000 元，主要写代码"
    assert len(turns) == 1
    assert turns[0].id == "assistant-1"
    assert turns[0].analysis == "先看查询结果。"
    assert turns[0].answer == "推荐 **联想 拯救者 Y7000P**。"
    assert [item.id for item in turns[0].products] == [1]
    assert turns[0].next_questions == ["还有更便宜的吗？"]
