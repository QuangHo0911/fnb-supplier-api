from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.sibamart_adapter import SibaMartAdapter, is_sibamart_non_fnb
from fnb_supplier_api.connectors.sibamart_client import SibaMartClient
from fnb_supplier_api.scripts.refresh_sibamart import main as refresh_main


def test_sibamart_adapter_rules() -> None:
    adapter = SibaMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    milo = adapter.to_raw_payload({"id": 1, "title": "Sữa Milo ít đường 4x180ml (12L/T)", "product_type": "Rượu, bia, thuốc lá", "vendor": "Milo", "variants": [{"id": 10, "price": "32000"}]})
    assert milo["category_code"] == "milk_cream" and milo["brand"] == "Milo" and milo["net_content_value"] == "720" and milo["net_content_unit"] == "ml"

    vnm = adapter.to_raw_payload({"id": 2, "title": "Sữa yến mạch Vinamilk hộp 180mlx4 (24H/T)", "product_type": "Sữa nước", "vendor": "Vinamilk", "variants": [{"id": 20, "price": "42900"}]})
    assert vnm["unit"] == "box" and vnm["net_content_value"] == "720" and vnm["net_content_unit"] == "ml"

    veg = adapter.to_raw_payload({"id": 3, "title": "Cải Ngọt (300g)", "product_type": "Rau Củ Quả", "vendor": "Khác", "variants": [{"id": 30, "price": "14500"}]})
    assert veg["category_code"] == "fresh_vegetable" and veg["is_packaged"] is False and veg["net_content_value"] == "300"

    assert is_sibamart_non_fnb("Thuốc lá Marlboro Red", "Rượu, bia, thuốc lá", "Khác") is True
    assert is_sibamart_non_fnb("Bao cao su Durex", "Khác", "Durex") is True
    assert is_sibamart_non_fnb("Nước giặt Omo 3kg", "Bột giặt, nước giặt, xả vải", "P&G") is True
    assert is_sibamart_non_fnb("VIM Viên Treo Bồn Cầu Lavender 50g", "Kim chi", "Vim") is True
    assert is_sibamart_non_fnb("Lưỡi dao cạo Vector Gillette 4 cái", "Khác", "Gillette") is True
    assert is_sibamart_non_fnb("Nước Lau Kính Power100 500ml", "Khác", "Khác") is True
    assert is_sibamart_non_fnb("Teppy cam 1l", "KĐR, BCĐR, nước súc miệng", "Khác") is False

    thw = adapter.to_raw_payload({"id": 4, "title": "NƯỚC TK TH TRUE WATER 1,5LX12", "product_type": "Sữa chua ăn", "vendor": "TH true WATER", "variants": [{"id": 40, "price": "11500"}]})
    assert thw["category_code"] == "beverage_rtd" and thw["brand"] == "TH True Water" and thw["net_content_value"] == "1.5" and thw["net_content_unit"] == "l"

    clv = adapter.to_raw_payload({"id": 5, "title": "Táo Đỏ Hotan Hữu Cơ C’Lavie 450G", "product_type": "Ô mai", "vendor": "Khác", "variants": [{"id": 50, "price": "99000"}]})
    assert clv["brand"] == "C'LaVie"

    lays = adapter.to_raw_payload({"id": 6, "title": "Snack Lays Wavy 28Gr X160Gói", "product_type": "Snack", "vendor": "Khác", "variants": [{"id": 60, "price": "7800"}]})
    assert lays["net_content_value"] == "28" and lays["net_content_unit"] == "g"

    corn = adapter.to_raw_payload({"id": 7, "title": "Bắp Giống Mỹ Cặp 500g", "product_type": "Rau Củ Quả", "vendor": "Khác", "variants": [{"id": 70, "price": "20000"}]})
    assert corn["origin_country"] is None


def test_sibamart_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with SibaMartClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=5)
    assert total == 1 and len(items) == 1


def test_sibamart_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
