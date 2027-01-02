from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.chohuuco_adapter import ChoHuuCoAdapter


def test_chohuuco_fresh_and_vat() -> None:
    ad = ChoHuuCoAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = ad.to_ingest_item({
        "category": "rau-cu-qua",
        "path": "/p/cai-ngong-huu-co-eco-harvest-250g",
        "name": "Cải ngồng hữu cơ Eco Harvest Organic 250g",
        "price": 24000,
    })
    assert veg.category_code == "fresh_vegetable"
    assert veg.source.price_includes_vat is None
    assert veg.unit == "pack"
    assert float(veg.net_content_value) == 250.0

    fruit = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/p/tao-envy-my-1kg",
        "name": "Táo Envy Mỹ 1kg",
        "price": 180000,
    })
    assert fruit.category_code == "fresh_fruit"
    assert fruit.origin_country == "US"
    assert fruit.unit == "kg"
