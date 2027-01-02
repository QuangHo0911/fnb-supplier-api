from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.vuatraicaysi_adapter import VuaTraiCaySiAdapter


def test_vuatraicaysi_fresh() -> None:
    ad = VuaTraiCaySiAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "slug": "le-han-quoc-tuoi-ngon",
        "name": "Lê Hàn Quốc tươi ngon",
        "price": 1090000,
        "url": "http://vuatraicaysi.com/le-han-quoc-tuoi-ngon.html",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "KR"
    assert item.source.price_includes_vat is None
