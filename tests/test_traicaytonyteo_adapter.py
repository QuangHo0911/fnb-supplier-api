from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.traicaytonyteo_adapter import TonyTeoAdapter


def test_traicaytonyteo_fresh() -> None:
    ad = TonyTeoAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "slug": "kiwi-vang-new-zealand",
        "name": "Kiwi vàng New Zealand",
        "price": 169000,
        "url": "https://traicaytonyteo.com/kiwi-vang-new-zealand",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "NZ"
    assert item.source.price_includes_vat is None
