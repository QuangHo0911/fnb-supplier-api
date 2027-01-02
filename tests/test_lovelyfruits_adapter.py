from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.lovelyfruits_adapter import LovelyFruitsAdapter


def test_lovelyfruits_basket() -> None:
    ad = LovelyFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "300k",
        "slug": "mau-1",
        "name": "Mẫu 1",
        "price": 300000,
        "url": "http://lovelyfruits.vn/mau-1",
    })
    assert item.category_code == "other_packaged"
    assert item.source.price_includes_vat is None
