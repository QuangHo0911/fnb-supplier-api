from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.roots_adapter import RootsAdapter


def test_roots_fresh_and_vat() -> None:
    ad = RootsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "id": 915067616,
        "MaNoiBo": "VEG01237",
        "TenSanPham": "Xà Lách Lá Non - Teenleaf Lettuce (200g) - DHF",
        "Slug": "xa-lach-la-non-teenleaf-lettuce-200g-dhf",
        "GiaTruocKm": "41000.00",
        "GiaSauKm": "38000.00",
        "Brand": "DHF",
        "XuatXu": "Việt Nam",
        "PhanNhom": "Rau, Củ, Quả",
        "Dvt": "Gói",
        "QuyCachKL": "200 g",
    })
    assert item.category_code == "fresh_vegetable"
    assert item.source.price_includes_vat is True
    assert item.source.raw_price == 38000
    assert item.origin_country == "VN"
    assert item.unit == "pack"
    assert float(item.net_content_value) == 200.0


def test_roots_packaged_brand() -> None:
    ad = RootsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "id": 123,
        "MaNoiBo": "DRY001",
        "TenSanPham": "Kim Chi Cải Thảo 500g - Ông Kim",
        "Slug": "kim-chi-cai-thao",
        "GiaTruocKm": "55000.00",
        "GiaSauKm": "55000.00",
        "Brand": "Ông Kim",
        "XuatXu": "Hàn Quốc",
        "PhanNhom": "Đậu hủ, Kim chi",
        "Dvt": "Hộp",
        "QuyCachKL": "500 g",
    })
    assert item.category_code == "pickled_preserved"
    assert item.is_packaged is True
    assert item.brand == "Ông Kim"
    assert item.origin_country == "KR"
