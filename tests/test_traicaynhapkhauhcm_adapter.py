from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.traicaynhapkhauhcm_adapter import TraiCayNhapKhauHCMAdapter


def test_traicaynhapkhauhcm_fresh() -> None:
    ad = TraiCayNhapKhauHCMAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/tao-rockit-ong-465gram",
        "name": "Táo Rockit ống 465gram",
        "price": 169000,
        "url": "http://traicaynhapkhauhcm.com/tao-rockit-ong-465gram",
    })
    assert item.category_code == "fresh_fruit"
    assert float(item.net_content_value) == 465.0
    assert item.source.price_includes_vat is None
