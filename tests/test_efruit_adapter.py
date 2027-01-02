from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.efruit_adapter import EFruitAdapter


def test_efruit_fresh_and_vat_excluded() -> None:
    ad = EFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-kg",
        "product_id": "369",
        "name": "Chuối Laba Đà Lạt (kg)",
        "price": 35000,
        "url": "http://www.efruit.vn/vi/trai-cay-kg",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "VN"
    assert item.source.price_includes_vat is False
    assert item.vat_rate == 8
    assert item.unit == "kg"

    salt = ad.to_ingest_item({
        "category": "trai-cay-kg",
        "product_id": "666",
        "name": "Muối sấy 250gr",
        "price": 39000,
        "url": "http://www.efruit.vn/vi/trai-cay-kg",
    })
    assert salt.category_code == "salt"
    assert salt.is_packaged is True
