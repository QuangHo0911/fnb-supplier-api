from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.fruitstt_adapter import FruitsTTAdapter


def test_fruitstt_fresh() -> None:
    ad = FruitsTTAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "rau-cu-qua-da-lat",
        "slug": "bap-cai-su-tim-da-lat",
        "name": "Bắp Cải Sú Tim Đà Lạt",
        "price": 35000,
        "suffix": "/1kg",
        "url": "https://fruitstt.vn/shop/bap-cai-su-tim-da-lat/",
    })
    assert item.category_code == "fresh_vegetable"
    assert item.origin_country == "VN"
    assert item.unit == "kg"
    assert item.source.price_includes_vat is None


def test_fruitstt_combo_and_origins() -> None:
    ad = FruitsTTAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    combo = ad.to_ingest_item({
        "category": "combo-rau-cu-qua",
        "slug": "combo-baby",
        "name": "Combo Baby",
        "price": 165000,
        "suffix": None,
        "url": "https://fruitstt.vn/shop/combo-baby/",
    })
    assert combo.category_code == "other_packaged"
    assert combo.is_packaged is True
    assert combo.unit == "box"

    xoai = ad.to_ingest_item({
        "category": "trai-cay-xuat-khau",
        "slug": "xoai-dai-loan",
        "name": "Xoài Đài Loan",
        "price": 57000,
        "suffix": "/ kg",
    })
    assert xoai.origin_country is None

    gung = ad.to_ingest_item({
        "category": "rau-cu-qua-da-lat",
        "slug": "gung-dac-lac",
        "name": "Gừng Đắc Lắc",
        "price": 45000,
        "suffix": "/1kg",
    })
    assert gung.origin_country == "VN"
