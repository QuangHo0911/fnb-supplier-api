from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.kleverfruits_adapter import KleverFruitsAdapter, is_kleverfruits_non_fnb
from fnb_supplier_api.connectors.kleverfruits_client import KleverFruitsClient
from fnb_supplier_api.scripts.refresh_kleverfruits import main as refresh_main


def test_kleverfruits_adapter_rules() -> None:
    adapter = KleverFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Fresh fruit with vendor = country (NOT brand!)
    fr = adapter.to_raw_payload({
        "id": 1,
        "title": "Nho Mẫu Đơn Nhật Bản",
        "product_type": "Nho",
        "vendor": "Nhật Bản",
        "variants": [{"id": 10, "title": "1kg", "price": "850000"}],
    })
    assert fr["category_code"] == "fresh_fruit" and fr["brand"] is None and fr["origin_country"] == "JP" and fr["unit"] == "kg"

    # Evian typo vendor guard ("Áo" -> "FR")
    ev = adapter.to_raw_payload({"id": 2, "title": "Nước Khoáng Evian 500ml", "product_type": "Đồ uống", "vendor": "Áo", "variants": [{"id": 20, "title": "Default Title", "price": "30000"}]})
    assert ev["brand"] == "Evian" and ev["origin_country"] == "FR" and ev["category_code"] == "beverage_rtd"

    # Multi-pack drinks
    pk = adapter.to_raw_payload({"id": 3, "title": "Nước ép Quýt tươi Nhật Bản 720ml - Pack 2 chai", "product_type": "Đồ uống", "vendor": "Nhật Bản", "variants": [{"id": 30, "price": "900000"}]})
    assert pk["net_content_value"] == "1440" and pk["net_content_unit"] == "ml" and pk["unit"] == "pack"

    cb = adapter.to_raw_payload({"id": 4, "title": "Combo 06 Chai Nước Ép Trái Cây Rauch 200ml", "product_type": "Đồ uống", "vendor": "Áo", "variants": [{"id": 40, "price": "150000"}]})
    assert cb["brand"] == "Rauch" and cb["net_content_value"] == "1200" and cb["net_content_unit"] == "ml"

    ys = adapter.to_raw_payload({"id": 5, "title": "Nước Yến Sào Khánh Hòa Sanvinest Hộp 6 Lọ 70ml", "product_type": "Sản phẩm dinh dưỡng", "vendor": "Việt Nam", "variants": [{"id": 50, "price": "350000"}]})
    assert ys["brand"] == "Sanvinest" and ys["net_content_value"] == "420" and ys["net_content_unit"] == "ml" and ys["origin_country"] == "VN"

    # Discards
    assert is_kleverfruits_non_fnb("Thẻ Gift Card 5.000.000đ", "Gift Card") is True
    assert is_kleverfruits_non_fnb("Hương Trầm Bồ Đề Tâm", "Khác") is True
    assert is_kleverfruits_non_fnb("Khay gỗ lục giác", "Khay/ Hộp/ Giỏ") is True
    assert is_kleverfruits_non_fnb("Táo Envy", "Táo") is False

    # R2: REAL HCM legal entity, holiday VN trap, gram range skip, bánh/set multi-pack, Chi-Chan/Mia/body brands, jelly
    assert fr["supplier"]["website_url"] == "https://hcm.kleverfruits.com.vn"
    assert fr["supplier"]["phone"] == "+84986991907"
    assert fr["supplier"]["secondary_phones"] == ["1900633883", "+84972747899"]
    bc = adapter.to_raw_payload({"id": 6, "title": "Hộp Quà Báo Chí Việt Nam 21/6", "product_type": "Hộp quà", "vendor": "Khác", "variants": [{"id": 60, "price": "1000000"}]})
    assert bc["origin_country"] is None
    rg = adapter.to_raw_payload({"id": 7, "title": "Việt Quất Canada - 01 thùng ~ 1.500-1.800gram", "product_type": "Việt Quất", "vendor": "Canada", "variants": [{"id": 70, "price": "1200000"}]})
    assert rg["net_content_value"] is None
    bn = adapter.to_raw_payload({"id": 8, "title": "Bánh Trung Thu Khách Sạn Mia Saigon - 4 bánh * 180g", "product_type": "Bánh Trung Thu", "vendor": "Việt Nam", "variants": [{"id": 80, "price": "1200000"}]})
    assert bn["brand"] == "Mia Saigon" and bn["net_content_value"] == "720" and bn["net_content_unit"] == "g"
    st = adapter.to_raw_payload({"id": 9, "title": "Nước Ép Táo Shiny Nhật Bản 180ml", "product_type": "Đồ uống", "vendor": "Nhật Bản", "variants": [{"id": 90, "title": "Set 5 chai", "price": "250000"}]})
    assert st["unit"] == "pack" and st["net_content_value"] == "900" and st["net_content_unit"] == "ml"
    cc = adapter.to_raw_payload({"id": 10, "title": "Hộp Gỗ Mix Nước Ép Táo Chi-Chan", "product_type": "Đồ uống", "vendor": "Nhật Bản", "variants": [{"id": 100, "price": "990000"}]})
    assert cc["brand"] == "Chii Chan"
    tl = adapter.to_raw_payload({"id": 11, "title": "Combo trái cây thanh lọc", "product_type": "Trái cây tươi hàng ngày", "vendor": "Khác", "variants": [{"id": 110, "price": "500000"}]})
    assert tl["unit"] == "pack"
    th = adapter.to_raw_payload({"id": 12, "title": "Thạch quýt tươi Nhật Bản (hộp 04 chiếc)", "product_type": "Khác", "vendor": "Nhật Bản", "variants": [{"id": 120, "price": "200000"}]})
    assert th["category_code"] == "other_packaged" and th["is_packaged"] is True


def test_kleverfruits_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with KleverFruitsClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_kleverfruits_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
