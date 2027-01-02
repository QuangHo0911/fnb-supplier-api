from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.traicayhuybao_adapter import TraiCayHuyBaoAdapter


def test_traicayhuybao_fresh_and_uom() -> None:
    ad = TraiCayHuyBaoAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/luu-peru",
        "name": "Lựu Peru",
        "price": 315000,
        "uom": "Kg",
        "url": "http://traicayhuybao.com/luu-peru",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "PE"
    assert item.unit == "kg"
    assert item.source.price_includes_vat is None
