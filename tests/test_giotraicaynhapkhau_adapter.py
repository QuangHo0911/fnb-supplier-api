from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.giotraicaynhapkhau_adapter import GioTraiCayNhapKhauAdapter


def test_giotraicaynhapkhau_basket() -> None:
    ad = GioTraiCayNhapKhauAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "gio-trai-cay-cao-cap",
        "slug": "gio-trai-cay-cao-cap-ct214",
        "name": "Giỏ Trái Cây Cao Cấp CT214",
        "price": 1400000,
        "url": "https://giotraicaynhapkhau.vn/products/gio-trai-cay-cao-cap-ct214",
    })
    assert item.category_code == "other_packaged"
    assert item.is_packaged is True
    assert item.source.price_includes_vat is None
