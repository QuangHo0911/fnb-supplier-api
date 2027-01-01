from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.mekonggourmet_adapter import MekongGourmetAdapter, is_mekonggourmet_non_fnb
from fnb_supplier_api.connectors.mekonggourmet_client import MekongGourmetClient
from fnb_supplier_api.scripts.refresh_mekonggourmet import main as refresh_main


def test_mekonggourmet_adapter_vendor_categories_non_fnb() -> None:
    adapter = MekongGourmetAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_mekonggourmet_non_fnb("Sữa Tắm Hazeline 670g", "Chăm sóc cơ thể") is True
    assert is_mekonggourmet_non_fnb("Rau Muống Đọt song quân 300g", "Rau Củ") is False

    pl = adapter.to_raw_payload(
        {
            "id": 1001,
            "title": "Rau Muống Đọt song quân 300g / 1 gói",
            "handle": "rau-muong",
            "vendor": "Song Quân",
            "product_type": "Khác",
            "body_html": "<p>Xuất xứ: Việt Nam</p>",
            "variants": [{"id": 2001, "title": "Default Title", "price": "25000"}],
        }
    )
    assert pl["source"]["source_sku"] == "MKG-2001"
    assert pl["category_code"] == "fresh_vegetable" and pl["brand"] == "Song Quân" and pl["origin_country"] == "VN"
    assert (pl["unit"], pl["net_content_value"], pl["net_content_unit"]) == ("pack", "300", "g")

    ga = adapter.to_raw_payload(
        {
            "id": 1002,
            "title": "Gạo Nhật Japonica AAn 5kg",
            "handle": "gao-aan",
            "vendor": "AAn",
            "product_type": "Khác",
            "variants": [{"id": 2002, "title": "Default Title", "price": "195000"}],
        }
    )
    assert ga["category_code"] == "rice_grain" and ga["brand"] == "AAn" and ga["net_content_value"] == "5"


def test_mekonggourmet_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "title": "Gạo", "variants": [{"id": 11, "title": "5kg", "price": "150000"}]}]}))

    with MekongGourmetClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_mekonggourmet_r2_fixes() -> None:
    adapter = MekongGourmetAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_mekonggourmet_non_fnb("Xà bông dạng bánh bảo vệ vượt trội LIFEBUOY 90G", "Khác") is True
    assert is_mekonggourmet_non_fnb("Sáp thơm GLADE 180G", "Khác") is True
    assert is_mekonggourmet_non_fnb("Băng Vệ Sinh Uucare", "Khác") is True

    # Honey with "Pure Origin" never hits alcohol_spirits "gin"
    hn = adapter.to_raw_payload({"id": 1, "title": "Mật ong Manuka 400+ Pure Origin 250g", "vendor": "Pure Origin", "product_type": "Khác", "variants": [{"id": 11, "title": "Default Title", "price": "900000"}]})
    assert hn["category_code"] == "sugar_sweetener"

    # Brand slug canonicalization + rejecting country as brand
    dh = adapter.to_raw_payload({"id": 2, "title": "Muối", "vendor": "DH Foods", "product_type": "Gia vị", "variants": [{"id": 12, "title": "Default Title", "price": "20000"}]})
    assert dh["brand"] == "Dh Foods"
    sq = adapter.to_raw_payload({"id": 3, "title": "salad rocket song quân 200g/1 gói", "vendor": "song q", "product_type": "Rau Củ", "variants": [{"id": 13, "title": "Default Title", "price": "30000"}]})
    assert sq["brand"] == "Song Quân"
    us = adapter.to_raw_payload({"id": 4, "title": "Táo Envy Size 100", "vendor": "Mỹ", "product_type": "Khác", "variants": [{"id": 14, "title": "Default Title", "price": "120000"}]})
    assert us["brand"] is None and us["category_code"] == "fresh_fruit"

    # Substring trap fixes
    tm = adapter.to_raw_payload({"id": 5, "title": "Cà chua cherry socola The Farm House 300g", "vendor": "The Farm House", "product_type": "Khác", "variants": [{"id": 15, "title": "Default Title", "price": "45000"}]})
    assert tm["category_code"] == "fresh_vegetable"
    al = adapter.to_raw_payload({"id": 6, "title": "Hạt Hạnh Nhân Và Bánh Mì Bơ Tỏi HBAF 40g", "vendor": "HBAF", "product_type": "Khác", "variants": [{"id": 16, "title": "Default Title", "price": "39000"}]})
    assert al["category_code"] == "bread_bakery"
    dk = adapter.to_raw_payload({"id": 7, "title": "Kem Sữa Dạng Xịt Emborg 250ml", "vendor": "Emborg", "product_type": "Khác", "body_html": "<p>Xuất xứ: - Đan Mạch</p>", "variants": [{"id": 17, "title": "Default Title", "price": "99000"}]})
    assert dk["category_code"] == "milk_cream" and dk["origin_country"] == "DK"
    assert adapter.to_raw_payload({"id": 8, "title": "Mì Sa Tế Hành Cay 74g - ACE Hảo Hảo", "vendor": "ACE", "product_type": "Khác", "variants": [{"id": 18, "title": "Default Title", "price": "5000"}]})["category_code"] == "noodle_pasta"
    assert adapter.to_raw_payload({"id": 9, "title": "Mì Ly Modern Xtreme Hương Vị Kim Chi ACE 63g", "vendor": "ACE", "product_type": "Khác", "variants": [{"id": 19, "title": "Default Title", "price": "12000"}]})["category_code"] == "noodle_pasta"
    assert adapter.to_raw_payload({"id": 10, "title": "Hạt Hạnh Nhân Tẩm Bơ Mật Ong HBAF 120g", "vendor": "HBAF", "product_type": "Khác", "variants": [{"id": 20, "title": "Default Title", "price": "89000"}]})["category_code"] == "bread_bakery"
    assert adapter.to_raw_payload({"id": 11, "title": "Táo túi Breeze New Zealand 1kg", "vendor": "Khác", "product_type": "Khác", "variants": [{"id": 21, "title": "Default Title", "price": "89000"}]})["category_code"] == "fresh_fruit"
    sn = adapter.to_raw_payload({"id": 12, "title": "Snack Bắp Chiên Mắm Hành SnackViet", "vendor": "Vị", "product_type": "Bánh Kẹo", "variants": [{"id": 22, "title": "Túi 50g", "price": "25000"}]})
    assert sn["brand"] == "SnackViet"
    cr = adapter.to_raw_payload({"id": 13, "title": "Mì Penne Rigate Casa Rinaldi 500g", "vendor": "Penne", "product_type": "Khác", "variants": [{"id": 23, "title": "Default Title", "price": "65000"}]})
    assert cr["brand"] == "Casa Rinaldi"


def test_mekonggourmet_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
