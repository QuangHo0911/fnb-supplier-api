from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.foodmap_adapter import FoodMapAdapter


def test_foodmap_routing() -> None:
    ad = FoodMapAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    fresh = ad.to_ingest_item({
        "category": "trai-cay-tuoi-ngon",
        "product_id": "G1",
        "name": "Dừa Sọ Tươi Ngon - Size L (450gr UP) - Trái - FOODMAP Fruits",
        "url": "https://foodmap.asia/product/dua-so",
        "price": 145000,
        "brand": "FOODMAP FRUITS",
    })
    assert fresh.category_code == "fresh_fruit"
    assert fresh.is_packaged is False

    frozen = ad.to_ingest_item({
        "category": "trai-cay-tuoi-ngon",
        "product_id": "G2",
        "name": "[Cấp Đông] Cơm Sầu Riêng Thái Dona - Foodmap Fruits",
        "url": "https://foodmap.asia/product/sau-rieng",
        "price": 100000,
        "brand": "FOODMAP FRUITS",
    })
    assert frozen.category_code == "frozen_produce"
    assert frozen.is_packaged is True
    assert frozen.brand == "FOODMAP FRUITS"
