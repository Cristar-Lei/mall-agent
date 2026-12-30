import asyncio

from app.config import load_settings
from app.tools import MallClient


def test_product_search_uses_random_subset_unless_user_requests_a_count(monkeypatch):
    products = [
        {
            "id": index,
            "name": f"测试电脑 {index}",
            "brand": "测试",
            "summary": "用于测试",
            "cpu": "i7",
            "gpu": "RTX 4060",
            "screen_description": "16 英寸",
            "recommendation_label": "测试",
            "recommendation_reason": "测试",
        }
        for index in range(1, 26)
    ]
    client = MallClient(load_settings())

    async def fake_get(path, params=None):
        assert path == "/v1/products"
        return list(products)

    monkeypatch.setattr(client, "_get", fake_get)

    default_products = asyncio.run(client.list_products(sort_by="price_asc"))
    limited = asyncio.run(client.list_products(sort_by="price_asc", limit=5))

    assert 4 <= len(default_products) <= 6
    assert len(default_products) < len(products)
    assert len(limited) == 5
    assert [product["id"] for product in limited] == [1, 2, 3, 4, 5]
