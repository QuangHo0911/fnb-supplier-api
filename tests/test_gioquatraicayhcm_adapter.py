from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.gioquatraicayhcm_adapter import GioQuaTraiCayHCMAdapter


def test_gioquatraicayhcm_vat_and_origin() -> None:
    ad = GioQuaTraiCayHCMAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/cherry-uc-1kg",
        "name": "Cherry Úc (1KG)",
        "price": 700000,
        "url": "https://gioquatraicayhcm.com/cherry-uc-1kg",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "AU"
    assert item.source.price_includes_vat is True
    assert item.unit == "kg"

    cultivar = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/le-giong-nhat",
        "name": "Lê giống Nhật",
        "price": 185000,
        "url": "https://gioquatraicayhcm.com/le-giong-nhat",
    })
    assert cultivar.origin_country is None
