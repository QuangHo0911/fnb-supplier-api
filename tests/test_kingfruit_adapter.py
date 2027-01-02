from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.kingfruit_adapter import KingFruitAdapter


def test_kingfruit_basket() -> None:
    ad = KingFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "gio-trai-cay-cao-cap",
        "path": "/gtcsn-ruc-ro-anh-duong.html",
        "name": "GTCSN - Rực rỡ ánh dương",
        "price": 2600000,
        "url": "https://kingfruit.net/gtcsn-ruc-ro-anh-duong.html",
    })
    assert item.category_code == "other_packaged"
    assert item.is_packaged is True
    assert item.source.price_includes_vat is None
