from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.nongsansachphuongnam_adapter import NongSanPhuongNamAdapter
from fnb_supplier_api.scripts.refresh_nongsansachphuongnam import main as refresh_main


def test_nongsansachphuongnam_adapter() -> None:
    adapter = NongSanPhuongNamAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = adapter.to_raw_payload({"category": "kho-rau-cu-qua", "name": "Củ Sắn - Kg", "url": "https://nongsansachphuongnam.com/cu-san-kg", "price_raw": "Giá: 24.000 VNĐ"})
    assert veg["category_code"] == "fresh_vegetable" and veg["unit"] == "kg" and veg["source"]["raw_price"] == 24000
    rice = adapter.to_raw_payload({"category": "kho-gao-st25-ong-cua", "name": "Gạo ST25 Lúa Tôm - Gạo Ông Cua - Túi 5kg", "url": "https://nongsansachphuongnam.com/gao-st25", "price_raw": "Giá: 235.000 VNĐ"})
    assert rice["category_code"] == "rice_grain" and rice["brand"] == "Ông Cua" and rice["net_content_value"] == "5"


def test_nongsansachphuongnam_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
