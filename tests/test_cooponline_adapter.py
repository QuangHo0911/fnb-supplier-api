from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.cooponline_adapter import CoopOnlineAdapter
from fnb_supplier_api.scripts.refresh_cooponline import main as refresh_main


def test_cooponline_adapter() -> None:
    adapter = CoopOnlineAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = adapter.to_raw_payload({"category": "rau-cu", "sku": "250100675", "name": "Khổ qua Co.op Select kg", "price": 34000, "brand": "Co.op Select", "uom": "Kg", "path": "/kho-qua-coop-select-kg--s250100675"})
    assert veg["category_code"] == "fresh_vegetable" and veg["unit"] == "kg" and veg["brand"] is None and veg["source"]["raw_price"] == 34000
    gift = adapter.to_raw_payload({"category": "gio-qua-hop-qua-trai-cay", "sku": "999", "name": "Giỏ quà trái cây Co.op Select", "price": 450000, "brand": "Co.op Select", "uom": "Giỏ", "path": "/gio-qua"})
    assert gift["category_code"] == "other_packaged" and gift["brand"] == "Co.op Select"


def test_cooponline_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
