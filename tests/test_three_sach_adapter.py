from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.three_sach_adapter import ThreeSachAdapter, is_three_sach_non_fnb
from fnb_supplier_api.connectors.three_sach_client import ThreeSachClient
from fnb_supplier_api.scripts.refresh_three_sach import main as refresh_main


def test_three_sach_adapter_rules() -> None:
    adapter = ThreeSachAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    milk = adapter.to_raw_payload({"id": 1, "title": "Sữa Yến Mạch Vị Nguyên Bản Oatside (Lốc 3x180ml)", "product_type": "Sữa", "vendor": "Khác", "variants": [{"id": 10, "price": "45000"}]})
    assert milk["category_code"] == "milk_cream" and milk["brand"] == "Oatside" and milk["net_content_value"] == "540" and milk["net_content_unit"] == "ml"

    apple = adapter.to_raw_payload({"id": 2, "title": "Táo Envy Mỹ S100 (Kg)", "product_type": "Trái Cây Nhập Khẩu", "vendor": "Khác", "variants": [{"id": 20, "price": "199000"}]})
    assert apple["category_code"] == "fresh_fruit" and apple["is_packaged"] is False and apple["origin_country"] == "US" and apple["unit"] == "kg"

    rng = adapter.to_raw_payload({"id": 3, "title": "Bưởi Năm Roi Túi Lưới Mekostar (Trái 1-1.2kg)", "product_type": "Trái Cây Nội Địa", "vendor": "Khác", "variants": [{"id": 30, "price": "55000"}]})
    assert rng["category_code"] == "fresh_fruit" and rng["net_content_value"] is None and rng["brand"] == "Mekostar"

    pork = adapter.to_raw_payload({"id": 4, "title": "Xương Ống Heo Japfa (Khay 300g)", "product_type": "Khác", "vendor": "Japfa", "variants": [{"id": 40, "price": "42000"}]})
    assert pork["category_code"] == "fresh_meat" and pork["brand"] == "JAPFA" and pork["unit"] == "tray" and pork["net_content_value"] == "300"

    assert is_three_sach_non_fnb("Nước Giặt Omo Bền Màu Cửa Trước (Túi 1.8kg)", "Khác") is True
    assert is_three_sach_non_fnb("Khăn Ướt Tempo Protect", "Khăn giấy và giấy ướt") is True
    assert is_three_sach_non_fnb("Hạt Giống Cải Bó Xôi Phú Nông (Gói 20g)", "Khác") is True
    assert is_three_sach_non_fnb("Hoa Cẩm Chướng Đơn (Bó 10 Cành)", "Khác") is True

    cam = adapter.to_raw_payload({"id": 5, "title": "Cam Xoàn (500g)", "product_type": "Trái Cây Nội Địa", "vendor": "Khác", "variants": [{"id": 50, "price": "35000"}]})
    assert cam["unit"] == "pack" and cam["net_content_value"] == "500" and cam["net_content_unit"] == "g"

    cua = adapter.to_raw_payload({"id": 6, "title": "Thịt Cua Đồng Tinh Chế ĐL VinaCua (Túi 250g)", "product_type": "Thuỷ Hải Sản Đông Lạnh", "vendor": "Khác", "variants": [{"id": 60, "price": "85000"}]})
    assert cua["category_code"] == "frozen_seafood" and cua["brand"] == "VinaCua"

    tea = adapter.to_raw_payload({"id": 7, "title": "Nước Trà Olong Chanh Yuzu Tea+ (Chai 450ml)", "product_type": "Cà phê, Trà & Yến sào", "vendor": "Khác", "variants": [{"id": 70, "price": "12000"}]})
    assert tea["brand"] == "Tea Plus" and tea["unit"] == "bottle"

    tl = adapter.to_raw_payload({"id": 8, "title": "Thanh Long Ruột Trắng - 800 gr - 800g", "product_type": "Trái Cây Nội Địa", "vendor": "Khác", "variants": [{"id": 80, "price": "30000"}]})
    assert tl["unit"] == "pack" and tl["net_content_value"] == "800"

    ca = adapter.to_raw_payload({"id": 9, "title": "Cá mó s18-20 - 500gr - Kg", "product_type": "Thủy Hải Sản Tươi Sống", "vendor": "Khác", "variants": [{"id": 90, "price": "99000"}]})
    assert ca["unit"] == "pack" and ca["net_content_value"] == "500"

    co = adapter.to_raw_payload({"id": 10, "title": "Xương Cổ Heo (Sườn Sống Heo) - 500 gr - Kg", "product_type": "Thịt Heo Tươi Sống", "vendor": "Khác", "variants": [{"id": 100, "price": "60000"}]})
    assert co["unit"] == "pack" and co["net_content_value"] == "500"

    nd = adapter.to_raw_payload({"id": 11, "title": "Quýt Nội Địa Trung (Kg)", "product_type": "Trái Cây Nhập Khẩu", "vendor": "Khác", "variants": [{"id": 110, "price": "50000"}]})
    assert nd["origin_country"] == "CN"

    dua = adapter.to_raw_payload({"id": 12, "title": "Dừa Gáo Trọc Xiêm Xanh Bến Tre DKA (375g-475g/trái) (Túi 3 trái)", "product_type": "Trái Cây Nội Địa", "vendor": "Khác", "variants": [{"id": 120, "price": "45000"}]})
    assert dua["net_content_value"] is None and dua["origin_country"] == "VN"

    pho = adapter.to_raw_payload({"id": 13, "title": "Phở Bò Đệ Nhất (Gói 65g)", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 130, "price": "9000"}]})
    assert pho["category_code"] == "noodle_pasta" and pho["is_packaged"] is True

    hl = adapter.to_raw_payload({"id": 14, "title": "Đậu Hà Lan Tươi An Lạc (Gói 50g)", "product_type": "Củ Quả", "vendor": "Khác", "variants": [{"id": 140, "price": "15000"}]})
    assert hl["origin_country"] is None and hl["category_code"] == "fresh_vegetable"

    oi = adapter.to_raw_payload({"id": 15, "title": "Ổi Đài Loan (Vỉ 1.1-1.2kg)", "product_type": "Trái Cây Nội Địa", "vendor": "Khác", "variants": [{"id": 150, "price": "39000"}]})
    assert oi["origin_country"] is None and oi["unit"] == "tray"


def test_three_sach_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with ThreeSachClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=5)
    assert total == 1 and len(items) == 1


def test_three_sach_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
