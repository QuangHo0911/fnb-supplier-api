from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.orfarm_adapter import OrfarmAdapter
from fnb_supplier_api.scripts.refresh_orfarm import main as refresh_main


def test_orfarm_adapter() -> None:
    adapter = OrfarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = adapter.to_raw_payload({"category": "rau-cu-qua-tieu-chuan-cao-c13.html", "name": "Rau cải cúc hữu cơ EM Green", "url": "https://orfarm.com.vn/rau-cai-cuc-huu-co-p3035.html", "price": 89000})
    assert veg["category_code"] == "fresh_vegetable" and veg["source"]["raw_price"] == 89000 and veg["brand"] is None
    rice = adapter.to_raw_payload({"category": "gao-huu-co-c20.html", "name": "Gạo hữu cơ 2kg", "url": "https://orfarm.com.vn/gao-p1.html", "price": 120000})
    assert rice["category_code"] == "rice_grain" and rice["net_content_value"] == "2"


def test_orfarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
