from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.traicay130_adapter import TraiCay130Adapter


def test_traicay130_fresh_and_false_origin() -> None:
    ad = TraiCay130Adapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "slug": "cherry-tasmania-uc-hop-2kg-vip",
        "name": "Cherry TASMANIA Úc Hộp 2kg Vip – Size 28-30",
        "price": 2290000,
        "url": "https://traicay130.vn/san-pham/cherry-tasmania-uc-hop-2kg-vip/",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "AU"
    assert item.unit == "box"
    assert float(item.net_content_value) == 2.0

    melon = ad.to_ingest_item({
        "category": "trai-cay-viet-nam",
        "slug": "dua-hau-duong-thanh-my-nhan",
        "name": "Dưa Hấu Đường Thanh Mỹ Nhân",
        "price": 109000,
        "url": "https://traicay130.vn/san-pham/dua-hau-duong-thanh-my-nhan/",
    })
    assert melon.origin_country is None
