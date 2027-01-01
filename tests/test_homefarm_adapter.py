from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.homefarm_adapter import HomefarmAdapter, is_homefarm_non_fnb
from fnb_supplier_api.connectors.homefarm_client import HomefarmClient
from fnb_supplier_api.scripts.refresh_homefarm import main as refresh_main


def test_homefarm_adapter_rules() -> None:
    adapter = HomefarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    fr = adapter.to_raw_payload({"id": 1, "title": "Táo Envy Mỹ 64-72", "product_type": "Hoa Quả Nhập Khẩu", "vendor": "Mỹ", "variants": [{"id": 10, "title": "1kg", "price": "199000"}]})
    assert fr["category_code"] == "fresh_fruit" and fr["origin_country"] == "US" and fr["brand"] is None

    tea = adapter.to_raw_payload({"id": 2, "title": "Trà xanh nguyên chất túi lọc LOYD T8", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 20, "price": "55000"}]})
    assert tea["brand"] == "Loyd Tea" and tea["category_code"] == "coffee_tea"

    sc = adapter.to_raw_payload({"id": 3, "title": "Sate tôm Cholimex pet 100g", "product_type": "Gia Vị", "vendor": "Việt Nam", "variants": [{"id": 30, "price": "15000"}]})
    assert sc["brand"] == "Cholimex" and sc["category_code"] == "sauce_condiment" and sc["net_content_value"] == "100"

    cs = adapter.to_raw_payload({"id": 4, "title": "Cá trứng Nauy", "product_type": "Khác", "vendor": "Nauy", "variants": [{"id": 40, "title": "500g", "price": "89000"}]})
    assert cs["category_code"] == "fresh_seafood" and cs["origin_country"] == "NO" and cs["brand"] is None

    assert is_homefarm_non_fnb("Túi giữ nhiệt Homefarm", "Khác") is True
    assert is_homefarm_non_fnb("Cá trứng Nauy", "Khác") is False

    # R2: HCM hotline/branch, packaged leaks fixed, fresh rescues, shrimp 2L, multi-pack, kiểu Pháp origin trap, brand alignments
    assert fr["supplier"]["phone"] == "02871081008"
    assert "66 Hoàng Hoa Thám" in fr["supplier"]["address"]
    ko = adapter.to_raw_payload({"id": 5, "title": "Sữa bò hữu cơ nguyên kem Koita 1 lít - 1 hộp", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 50, "price": "85000"}]})
    assert ko["category_code"] == "milk_cream" and ko["brand"] == "Koita" and ko["is_packaged"] is True
    rn = adapter.to_raw_payload({"id": 6, "title": "Rong nho tách nước Trường Thọ 100g", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 60, "price": "45000"}]})
    assert rn["category_code"] == "dried_seaweed" and rn["brand"] == "Trường Thọ"
    ts = adapter.to_raw_payload({"id": 7, "title": "Tôm sushi luộc đông lạnh 2L/T50", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 70, "price": "200000"}]})
    assert ts["category_code"] == "processed_seafood" and ts["net_content_unit"] != "l"
    mp = adapter.to_raw_payload({"id": 8, "title": "Mandu hải sản CJ 350g", "product_type": "Thực phẩm chế biến", "vendor": "Hàn Quốc", "variants": [{"id": 80, "title": "3 túi", "price": "225000"}]})
    assert mp["unit"] == "pack" and mp["net_content_value"] == "1050" and mp["net_content_unit"] == "g" and mp["brand"] == "CJ"
    kp = adapter.to_raw_payload({"id": 9, "title": "Inmin - Viên cá hồi tẩm bột sốt kem kiểu Pháp 200g T24", "product_type": "Khác", "vendor": "Khác", "variants": [{"id": 90, "price": "65000"}]})
    assert kp["origin_country"] is None and kp["category_code"] == "processed_seafood" and kp["brand"] == "Inmin"
    bn = adapter.to_raw_payload({"id": 10, "title": "Bơ nhạt President Pháp", "product_type": "Túi gói", "vendor": "Pháp", "variants": [{"id": 100, "price": "95000"}]})
    assert bn["brand"] == "Président" and bn["category_code"] == "butter_cheese"
    bg = adapter.to_raw_payload({"id": 11, "title": "Nọng heo sạch loại 1 - 300g", "product_type": "Thịt Heo Nhập Khẩu", "vendor": "Việt Nam", "variants": [{"id": 110, "title": "Nọng heo sạch loại 1", "price": "90000"}]})
    assert bg["net_content_value"] == "300" and bg["net_content_unit"] == "g"
    bk = adapter.to_raw_payload({"id": 12, "title": "Bạch tuộc Sashimi", "product_type": "Hải Sản", "vendor": "Nhật Bản", "variants": [{"id": 120, "title": "Kg", "price": "350000"}]})
    assert bk["unit"] == "kg" and bk["net_content_value"] == "1"

    # R3 surgical regression guards
    tm = adapter.to_raw_payload({"id": 13, "title": "Tôm thẻ Tempura 210g", "product_type": "Thủy Hải Sản", "body_html": "thương hiệu Minh Phú", "variants": [{"id": 130, "price": "65000"}]})
    assert tm["category_code"] == "processed_seafood" and tm["brand"] == "Minh Phú" and tm["is_packaged"] is True
    nk = adapter.to_raw_payload({"id": 14, "title": "Nho kẹo Mỹ hộp 450g", "product_type": "Hoa Quả Nhập Khẩu", "vendor": "Mỹ", "variants": [{"id": 140, "price": "199000"}]})
    assert nk["category_code"] == "fresh_fruit" and nk["is_packaged"] is False
    sb = adapter.to_raw_payload({"id": 15, "title": "Cá saba tẩm giấm (Nakayama) 110gr - khay", "product_type": "Khác", "variants": [{"id": 150, "price": "55000"}]})
    assert sb["category_code"] == "processed_seafood"
    dh = adapter.to_raw_payload({"id": 16, "title": "Đậu Hũ Cá Phô Mai 250g - 1 gói", "product_type": "Khác", "variants": [{"id": 160, "price": "45000"}]})
    assert dh["unit"] == "pack"
    nm = adapter.to_raw_payload({"id": 17, "title": "Nho mẫu đơn nội địa Trung - Kg", "product_type": "Hoa Quả Nhập Khẩu", "vendor": "Trung Quốc", "variants": [{"id": 170, "price": "250000"}]})
    assert nm["unit"] == "kg" and nm["net_content_value"] == "1"


def test_homefarm_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with HomefarmClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_homefarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
