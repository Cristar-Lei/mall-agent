from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StepLabels:
    started: str
    completed: str
    failed: str


_MODEL_FIRST = StepLabels(
    started="正在理解你的需求",
    completed="已完成需求理解",
    failed="需求理解未完成",
)
_MODEL_AFTER_TOOL = StepLabels(
    started="正在综合查询结果",
    completed="已完成查询结果综合",
    failed="查询结果综合未完成",
)
_UNKNOWN_TOOL = StepLabels(
    started="正在处理业务查询",
    completed="已完成业务查询",
    failed="业务查询未完成",
)
_TOOL_LABELS = {
    "search_products": StepLabels(
        started="正在检索商品",
        completed="已完成商品检索",
        failed="商品检索未完成",
    ),
    "get_product_details": StepLabels(
        started="正在查看商品详情",
        completed="已完成商品详情查看",
        failed="商品详情查看未完成",
    ),
    "list_orders": StepLabels(
        started="正在查询订单",
        completed="已完成订单查询",
        failed="订单查询未完成",
    ),
}


def summarize_model_step(*, after_tool: bool) -> StepLabels:
    return _MODEL_AFTER_TOOL if after_tool else _MODEL_FIRST


def summarize_tool_step(tool_name: str) -> StepLabels:
    return _TOOL_LABELS.get(tool_name, _UNKNOWN_TOOL)
