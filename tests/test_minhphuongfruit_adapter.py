from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.minhphuongfruit_adapter import MinhPhuongFruitAdapter


def test_minhphuongfruit_fresh() -> None:
    ad = MinhPhuongFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau-cao-cap",
        "path": "san-pham/viet-quat-uc-size-jumbo-ozblu.html",
        "name": "Việt Quất Úc Size Jumbo | Ozblu",
        "price": 240000,
        "url": "https://minhphuongfruit.com/san-pham/viet-quat-uc-size-jumbo-ozblu.html",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "AU"
    assert item.source.price_includes_vat is None
