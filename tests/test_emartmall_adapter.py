from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.emartmall_adapter import EmartMallAdapter


def test_emartmall_fresh_and_vat() -> None:
    ad = EmartMallAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = ad.to_ingest_item({
        "category": "8_12",
        "product_id": "13211",
        "name": "Cải Bẹ Xanh Baby 250G",
        "url": "https://emartmall.com.vn/index.php?route=product/product&path=8_12&product_id=13211",
        "price": 18000,
    })
    assert veg.category_code == "fresh_vegetable"
    assert veg.source.price_includes_vat is None
    assert float(veg.net_content_value) == 250.0

    tofu = ad.to_ingest_item({
        "category": "8_12",
        "product_id": "99999",
        "name": "Đậu Hũ Non 300G",
        "url": "https://emartmall.com.vn/index.php?route=product/product&path=8_12&product_id=99999",
        "price": 15000,
    })
    assert tofu.category_code == "other_packaged"
    assert tofu.is_packaged is True
