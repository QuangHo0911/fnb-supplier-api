from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.tdgmart_adapter import TdgMartAdapter


def test_tdgmart_routing_and_vat() -> None:
    ad = TdgMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pork = ad.to_ingest_item({
        "category": "rau-cu-qua-22-11.html",
        "name": "Ba rọi heo rừng F1 (kg)",
        "url": "https://tdgmart.com/ba-roi-heo-rung-f1-kg-98-15.html",
        "price": 275000,
    })
    assert pork.category_code == "fresh_meat"
    assert pork.source.price_includes_vat is True
    assert pork.unit == "kg"

    cordy = ad.to_ingest_item({
        "category": "rau-cu-qua-22-11.html",
        "name": "Đông Trùng Hạ Thảo Hộp 200G",
        "url": "https://tdgmart.com/dong-trung-ha-thao-hop-200g-281-15.html",
        "price": 60000,
    })
    assert cordy.category_code == "other_packaged"
    assert cordy.is_packaged is True
    assert cordy.unit == "box"
    assert float(cordy.net_content_value) == 200.0
