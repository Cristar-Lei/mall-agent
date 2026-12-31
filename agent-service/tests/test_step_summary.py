from app.step_summary import summarize_model_step, summarize_tool_step


def test_tool_steps_use_semantic_labels_without_internal_names():
    search = summarize_tool_step("search_products")
    details = summarize_tool_step("get_product_details")
    orders = summarize_tool_step("list_orders")
    unknown = summarize_tool_step("internal_admin_api")

    assert search.started == "正在检索商品"
    assert search.completed == "已完成商品检索"
    assert details.started == "正在查看商品详情"
    assert orders.completed == "已完成订单查询"
    assert unknown.started == "正在处理业务查询"
    assert unknown.completed == "已完成业务查询"
    assert "internal_admin_api" not in unknown.started
    assert "search_products" not in search.started


def test_model_step_changes_after_tool_use():
    first = summarize_model_step(after_tool=False)
    after_tool = summarize_model_step(after_tool=True)

    assert first.started == "正在理解你的需求"
    assert first.completed == "已完成需求理解"
    assert after_tool.started == "正在综合查询结果"
    assert after_tool.completed == "已完成查询结果综合"
