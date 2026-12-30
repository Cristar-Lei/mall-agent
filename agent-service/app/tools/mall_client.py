from __future__ import annotations

import logging
import random
from typing import Any

import httpx

from ..config import Settings

logger = logging.getLogger(__name__)


class MallServiceError(RuntimeError):
    """Raised when the internal Mall Service cannot satisfy a tool query."""


class MallClient:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.runtime.mall_service_url.rstrip("/")
        self._timeout = settings.runtime.mall_timeout_seconds

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
            ) as client:
                response = await client.get(path, params=params)
                response.raise_for_status()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Mall Service request failed path=%s error=%s", path, exc)
            raise MallServiceError("商品或订单服务暂时不可用") from exc
        return response.json()

    async def list_products(
        self,
        *,
        keyword: str = "",
        max_budget: int | None = None,
        min_memory_gb: int | None = None,
        sort_by: str = "recommended",
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"sort_by": sort_by}
        if max_budget is not None:
            params["max_price"] = max_budget
        if min_memory_gb is not None:
            params["min_memory_gb"] = min_memory_gb

        products = await self._get("/v1/products", params=params)
        if not isinstance(products, list):
            raise MallServiceError("商品服务返回了无效数据")

        query = keyword.strip().casefold()
        tokens = [token for token in query.replace(",", " ").split() if token]
        if tokens:
            products = [
                product
                for product in products
                if any(token in self._searchable_text(product) for token in tokens)
            ] or products

        if limit is None:
            if len(products) <= 3:
                return products
            minimum = min(4, len(products))
            maximum = min(6, len(products))
            return products[: random.randint(minimum, maximum)]
        return products[: max(1, limit)]

    async def get_product(self, product_id: int) -> dict[str, Any]:
        product = await self._get(f"/v1/products/{product_id}")
        if not isinstance(product, dict):
            raise MallServiceError("商品服务返回了无效数据")
        return product

    async def list_orders(self, customer_id: int) -> list[dict[str, Any]]:
        orders = await self._get("/v1/orders", params={"customer_id": customer_id})
        if not isinstance(orders, list):
            raise MallServiceError("订单服务返回了无效数据")
        return orders

    @staticmethod
    def _searchable_text(product: dict[str, Any]) -> str:
        fields = (
            "name",
            "brand",
            "summary",
            "cpu",
            "gpu",
            "screen_description",
            "recommendation_label",
            "recommendation_reason",
        )
        return " ".join(str(product.get(field) or "") for field in fields).casefold()
