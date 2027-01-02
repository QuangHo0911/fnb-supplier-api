from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.happyfruits_adapter import HappyFruitsAdapter


def test_happyfruits_basket() -> None:
    ad = HappyFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "gio-trai-cay",
        "product_id": "361",
        "name": "Giỏ trái cây quà tặng",
        "price": 700000,
        "url": "http://www.happyfruits.vn/vi/gio-trai-cay",
    })
    assert item.category_code == "other_packaged"
    assert item.source.price_includes_vat is None
