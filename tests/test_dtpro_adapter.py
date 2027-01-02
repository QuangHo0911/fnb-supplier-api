from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.dtpro_adapter import DtProAdapter


def test_dtpro_fresh_and_vat_excluded() -> None:
    ad = DtProAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "slug": "hong-gion-han-quoc",
        "name": "Hồng Giòn Hàn Quốc",
        "price": 189000,
        "uom": "Kg",
        "url": "https://dt-pro.vn/hong-gion-han-quoc",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "KR"
    assert item.source.price_includes_vat is False
    assert item.vat_rate == 5
    assert item.unit == "kg"
