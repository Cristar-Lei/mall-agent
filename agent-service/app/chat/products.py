from __future__ import annotations

import logging

from ..schemas import ProductRead
from ..tools import ShoppingContext

logger = logging.getLogger(__name__)


def recommended_products(
    answer: str,
    context: ShoppingContext,
) -> list[ProductRead]:
    seen = list(context.seen_products.values())
    mentioned = [
        product
        for product in seen
        if str(product.get("name") or "") in answer
    ]
    if mentioned:
        mentioned.sort(key=lambda product: answer.find(str(product["name"])))
        selected = mentioned
    elif context.last_search_ids:
        by_id = {int(product["id"]): product for product in seen}
        selected = [
            by_id[product_id]
            for product_id in context.last_search_ids
            if product_id in by_id
        ]
    else:
        selected = []

    products: list[ProductRead] = []
    for product in selected:
        try:
            products.append(ProductRead.model_validate(product))
        except ValueError:
            logger.warning(
                "Mall product could not be validated id=%s",
                product.get("id"),
            )
    return products
