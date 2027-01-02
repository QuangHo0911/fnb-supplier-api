from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.gioquatraicaygiatot_adapter import GioQuaTraiCayGiaTotAdapter


def test_gioquatraicaygiatot_tray() -> None:
    ad = GioQuaTraiCayGiaTotAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "khay-qua-trai-cay-nhap-khau",
        "path": "/khay-nho-2-chum-mau-don",
        "name": "Khay nhỏ 2 chùm mẫu đơn",
        "price": 680000,
        "url": "https://gioquatraicaygiatot.com/khay-nho-2-chum-mau-don",
    })
    assert item.category_code == "other_packaged"
    assert item.unit == "tray"
    assert item.source.price_includes_vat is None
