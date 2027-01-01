from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.veemart_adapter import VeemartAdapter, is_veemart_non_fnb
from fnb_supplier_api.connectors.veemart_client import VeemartClient
from fnb_supplier_api.scripts.refresh_veemart import main as refresh_main


def test_veemart_adapter_rules() -> None:
    adapter = VeemartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Combo multiplier
    cb = adapter.to_raw_payload({
        "id": 99180682,
        "name": "Combo 2 hộp sầu riêng Ri6 Premium (500g*2)",
        "vendor": "Việt Nam",
        "variants": [{"id": 241763732, "title": "Default Title", "price": 450000.0}],
    })
    assert cb["category_code"] == "fresh_fruit" and cb["unit"] == "pack" and cb["net_content_value"] == "1" and cb["net_content_unit"] == "kg"
    assert cb["brand"] is None and cb["is_packaged"] is False and cb["origin_country"] == "VN"
    assert cb["supplier"]["secondary_phones"] == ["+84369120619"]

    # Variant unit fallback (Kg / Hộp)
    vkg = adapter.to_raw_payload({"id": 2, "name": "Bưởi Da Xanh", "vendor": "Việt Nam", "variants": [{"id": 20, "unit": "Kg", "price": 0.0}]})
    assert vkg["unit"] == "kg"
    vbox = adapter.to_raw_payload({"id": 3, "name": "Táo Cherry", "vendor": "Việt Nam", "variants": [{"id": 30, "unit": "Hộp", "price": 0.0}]})
    assert vbox["unit"] == "box"

    # Sold per kg from content
    kg = adapter.to_raw_payload({
        "id": 92231164,
        "name": "Sầu riêng Ri6 Cái Mơn - Loại 1",
        "vendor": "Việt Nam",
        "content": "Sản phẩm được bán nguyên trái theo kg tại TP.HCM.",
        "variants": [{"id": 228749892, "title": "Default Title", "price": 149000.0}],
    })
    assert kg["unit"] == "kg" and kg["origin_country"] == "VN"

    # Mr Lee packaged items (no jar false positive, no KR false positive)
    km = adapter.to_raw_payload({
        "id": 90395939,
        "name": "Kimchi cải thảo Mr Lee - Hộp 500 g",
        "vendor": "NPFOOD",
        "content": "công thức gia đình Mr Lee Hàn Quốc",
        "variants": [{"id": 225327734, "title": "Default Title", "price": 39000.0}],
    })
    assert km["category_code"] == "other_packaged" and km["brand"] == "Mr Lee" and km["is_packaged"] is True
    assert km["unit"] == "box" and km["net_content_value"] == "500" and km["net_content_unit"] == "g"
    assert km["origin_country"] is None

    th = adapter.to_raw_payload({
        "id": 90395687,
        "name": "Tàu Hũ Tươi Mr Lee - Sầu riêng - Hộp 150 g",
        "vendor": "NPFOOD",
        "variants": [{"id": 225327405, "title": "Default Title", "price": 15000.0}],
    })
    assert th["unit"] == "box" and th["net_content_value"] == "150" and th["brand"] == "Mr Lee"

    # Unpriced origin checks
    nz = adapter.to_raw_payload({"id": 1, "name": "Táo NZL Pink S90", "vendor": "Việt Nam", "variants": [{"id": 10, "price": 0.0}]})
    assert nz["origin_country"] == "NZ" and nz["source"]["raw_price"] is None

    assert is_veemart_non_fnb("Túi Giấy 1kg", None) is True


def test_veemart_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with VeemartClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_veemart_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
