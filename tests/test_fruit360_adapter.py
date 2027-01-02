from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.fruit360_adapter import Fruit360Adapter


def test_fruit360_basket_quarantine() -> None:
    ad = Fruit360Adapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "gio-trai-cay-sinh-nhat",
        "path": "/gtcsn-sinh-nhat-hanh-phuc.html",
        "name": "GTCSN - Sinh nhật hạnh phúc",
        "price": 1790000,
        "url": "https://360fruit.vn/gtcsn-sinh-nhat-hanh-phuc.html",
    })
    assert item.category_code == "other_packaged"
    assert item.is_packaged is True
    assert item.brand is None
    assert item.source.price_includes_vat is None
    assert item.source.raw_price == 1790000
