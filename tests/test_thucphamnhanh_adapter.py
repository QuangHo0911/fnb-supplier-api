from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.thucphamnhanh_adapter import ThucPhamNhanhAdapter
from fnb_supplier_api.scripts.refresh_thucphamnhanh import main as refresh_main


def test_thucphamnhanh_adapter() -> None:
    adapter = ThucPhamNhanhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    cab = adapter.to_raw_payload({"category": "rau-cu-qua", "name": "Bắp cải trắng – Loại 1kg", "url": "https://thucphamnhanh.com/bap-cai-trang-loai-1kg/", "price": 21500})
    assert cab["category_code"] == "fresh_vegetable" and cab["unit"] == "kg" and cab["source"]["price_includes_vat"] is True and cab["source"]["raw_price"] == 21500
    cam = adapter.to_raw_payload({"category": "rau-cu-qua", "name": "Cam sành", "url": "https://thucphamnhanh.com/cam-sanh/", "price": 30500})
    assert cam["category_code"] == "fresh_fruit"


def test_thucphamnhanh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
