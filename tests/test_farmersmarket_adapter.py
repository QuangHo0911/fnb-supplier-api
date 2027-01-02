from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.farmersmarket_adapter import FarmersMarketAdapter, is_farmersmarket_non_fnb
from fnb_supplier_api.connectors.farmersmarket_client import FarmersMarketClient
from fnb_supplier_api.scripts.refresh_farmersmarket import main as refresh_main


def test_farmersmarket_adapter_rules() -> None:
    adapter = FarmersMarketAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    sp = adapter.to_raw_payload({"id": 1, "title": "Muối tiêu chanh", "product_type": "Gia vị", "vendor": "DH Foods, Việt Nam", "variants": [{"id": 10, "price": "15000"}]})
    assert sp["brand"] == "Dh Foods" and sp["origin_country"] == "VN"

    milk = adapter.to_raw_payload({"id": 2, "title": "Sữa hạnh nhân 180ml", "product_type": "Sữa Hạt", "vendor": "137 Degrees, Thái Lan", "variants": [{"id": 20, "price": "32000"}]})
    assert milk["brand"] == "137 Degrees" and milk["origin_country"] == "TH" and milk["category_code"] == "milk_cream"

    pear = adapter.expand_product({"id": 3, "title": "Lê hương nội địa Trung", "product_type": "Trái cây nhập", "vendor": "Nội địa Trung", "variants": [{"id": 30, "title": "1KG", "price": "69000"}, {"id": 31, "title": "2KG", "price": "138000"}]})
    assert len(pear) == 2 and pear[0]["brand"] is None and pear[0]["origin_country"] == "CN" and pear[1]["net_content_value"] == "2" and pear[1]["unit"] == "pack"

    vg = adapter.to_raw_payload({"id": 4, "title": "Rau muống Vietgap 300g", "product_type": "Rau Ăn Lá", "vendor": "Vietgap", "variants": [{"id": 40, "price": "15000"}]})
    assert vg["brand"] is None and vg["category_code"] == "fresh_vegetable"

    assert is_farmersmarket_non_fnb("Chậu cây sen đá", "Cây") is True
    assert is_farmersmarket_non_fnb("Dầu gội đầu", "Chăm sóc cá nhân") is True

    wine_box = adapter.to_raw_payload({"id": 5, "title": "Hộp Quà Trái Cây Tươi Và Rượu Soju Hàn Quốc", "product_type": "Hộp Trái Cây", "vendor": "Farmers Market", "variants": [{"id": 50, "price": "500000"}]})
    assert wine_box["category_code"] == "other_packaged" and wine_box["is_packaged"] is True

    nd_cn = adapter.to_raw_payload({"id": 6, "title": "Nho mẫu đơn giống Nhật nội địa Trung", "product_type": "Trái cây nhập", "vendor": "Hàn Quốc", "variants": [{"id": 60, "price": "199000"}]})
    assert nd_cn["origin_country"] == "CN"

    froz = adapter.to_raw_payload({"id": 7, "title": "[Đông lạnh] Cá Saba nướng sốt Kabayaki", "product_type": "Thịt cá", "vendor": "Nhật Bản", "variants": [{"id": 70, "price": "99000"}]})
    assert froz["category_code"] == "frozen_seafood" and froz["is_packaged"] is True

    # Title origin wins over mismatched vendor country
    daz = adapter.to_raw_payload({"id": 8, "title": "Táo Dazzle Mỹ 1kg", "product_type": "Trái cây nhập", "vendor": "Việt Nam", "variants": [{"id": 80, "price": "159000"}]})
    assert daz["origin_country"] == "US"

    # Multi-pack scaling & bulk comma-decimal variants
    ch = adapter.expand_product({"id": 9, "title": "Chả lụa Cửu Long Gói 500g", "product_type": "Chả lụa", "vendor": "Cửu Long", "variants": [{"id": 90, "title": "1 gói", "price": "90000"}, {"id": 91, "title": "2 gói", "price": "180000"}]})
    assert ch[0]["net_content_value"] == "500" and ch[1]["net_content_value"] == "1000"

    th = adapter.to_raw_payload({"id": 10, "title": "Nho xanh Úc", "product_type": "Trái cây nhập", "vendor": "Úc", "variants": [{"id": 100, "title": "Thùng 5,6KG", "price": "900000"}]})
    assert th["unit"] == "box" and th["net_content_value"] == "5.6" and th["net_content_unit"] == "kg"

    assert is_farmersmarket_non_fnb("Tỏi đen NamHaesum 250g", "chăm sóc sức khỏe") is False
    assert is_farmersmarket_non_fnb("Ô liu trái đen tách hạt Fragata 350 g", "chăm sóc sức khỏe") is False


def test_farmersmarket_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with FarmersMarketClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=5)
    assert total == 1 and len(items) == 1


def test_farmersmarket_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
