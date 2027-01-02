from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.traicay4u_adapter import TraiCay4UAdapter


def test_traicay4u_routing() -> None:
    ad = TraiCay4UAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    cut = ad.to_ingest_item({
        "category": "trai-cay-van-phong",
        "slug": "trai-cay-van-phong-1",
        "name": "Trái cây văn phòng – đặc biệt 900g",
        "price": 95000,
        "url": "http://traicay4u.vn/shop/trai-cay-van-phong-1/",
    })
    assert cut.category_code == "fresh_fruit"
    assert float(cut.net_content_value) == 900.0

    juice = ad.to_ingest_item({
        "category": "nuoc-ep-trai-cay",
        "slug": "nuoc-ep-buoi",
        "name": "Nước Ép Bưởi (chai 330ml)",
        "price": 39000,
        "url": "http://traicay4u.vn/shop/nuoc-ep-buoi/",
    })
    assert juice.category_code == "beverage_rtd"
    assert juice.unit == "bottle"
