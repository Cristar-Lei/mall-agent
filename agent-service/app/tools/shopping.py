from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from agents import RunContextWrapper, function_tool

from .mall_client import MallClient, MallServiceError

logger = logging.getLogger(__name__)


@dataclass
class ShoppingContext:
    customer_id: int
    seen_products: dict[int, dict[str, Any]] = field(default_factory=dict)
    last_search_ids: list[int] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)

    def remember_product(self, product: dict[str, Any]) -> None:
        try:
            product_id = int(product["id"])
        except (KeyError, TypeError, ValueError):
            return
        self.seen_products[product_id] = product


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _tool_error(exc: Exception) -> str:
    logger.info("Mall tool unavailable: %s", exc)
    return _json({"error": str(exc) or "业务服务暂时不可用"})


def build_tools(mall: MallClient) -> list[Any]:
    @function_tool(
        name_override="search_products",
        description_override=(
            "查询 Mall Service 中的真实 mock 商品目录，可按关键词、最高预算、最低内存和排序方式筛选。"
            "推荐、比较、筛选或询问便宜/性能时先调用此工具。"
        ),
        strict_mode=False,
    )
    async def search_products(
        ctx: RunContextWrapper[ShoppingContext],
        keyword: str = "",
        max_budget: int | None = None,
        min_memory_gb: int | None = None,
        sort_by: str = "recommended",
        limit: int | None = None,
    ) -> str:
        """Search products through Mall Service.

        Args:
            keyword: Optional Chinese product, use-case, brand, or specification keywords.
            max_budget: Optional maximum price in CNY.
            min_memory_gb: Optional minimum memory in GB.
            sort_by: One of recommended, price_asc, or price_desc.
            limit: Optional exact maximum requested by the user. When omitted, the Mall client
                returns a random subset of 4 to 6 matching products.
        """
        ctx.context.tool_calls.append("search_products")
        try:
            products = await mall.list_products(
                keyword=keyword,
                max_budget=max_budget,
                min_memory_gb=min_memory_gb,
                sort_by=sort_by
                if sort_by in {"recommended", "price_asc", "price_desc"}
                else "recommended",
                limit=limit,
            )
        except MallServiceError as exc:
            return _tool_error(exc)

        for product in products:
            ctx.context.remember_product(product)
        ctx.context.last_search_ids = [int(product["id"]) for product in products]
        return _json({"count": len(products), "products": products})

    @function_tool(
        name_override="get_product_details",
        description_override="按商品 ID 读取 Mall Service 中的完整商品详情。",
        strict_mode=False,
    )
    async def get_product_details(
        ctx: RunContextWrapper[ShoppingContext],
        product_id: int,
    ) -> str:
        """Get one product by its numeric ID."""
        ctx.context.tool_calls.append("get_product_details")
        try:
            product = await mall.get_product(product_id)
        except MallServiceError as exc:
            return _tool_error(exc)
        ctx.context.remember_product(product)
        return _json(product)

    @function_tool(
        name_override="list_orders",
        description_override=(
            "读取当前演示用户的 mock 订单。用户询问自己的订单状态、金额或订单商品时先调用此工具。"
        ),
        strict_mode=False,
    )
    async def list_orders(ctx: RunContextWrapper[ShoppingContext]) -> str:
        """List recent orders for the current customer."""
        ctx.context.tool_calls.append("list_orders")
        try:
            orders = await mall.list_orders(ctx.context.customer_id)
        except MallServiceError as exc:
            return _tool_error(exc)
        return _json({"count": len(orders), "orders": orders[:5]})

    return [search_products, get_product_details, list_orders]
