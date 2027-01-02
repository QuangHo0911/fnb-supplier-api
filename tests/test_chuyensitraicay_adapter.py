from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.chuyensitraicay_adapter import ChuyenSiTraiCayAdapter


def test_chuyensitraicay_fresh_and_raw_price() -> None:
    ad = ChuyenSiTraiCayAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "slug": "cherry-chile-2-xach-fruttitaco-5kg-3j",
        "name": "Cherry Chile 2 xách FruttitaCo 5kg 3J",
        "price": 1500,
        "url": "https://chuyensitraicay.com/cherry-chile-2-xach-fruttitaco-5kg-3j",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "CL"
    assert item.source.raw_price == 1500  # Do NOT multiply merchant typo per C2!
    assert item.source.price_includes_vat is None
    assert item.unit == "box"
    assert float(item.net_content_value) == 5.0
