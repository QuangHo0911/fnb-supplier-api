from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.vitaminhouse_adapter import VitaminHouseAdapter, is_vitaminhouse_non_fnb
from fnb_supplier_api.connectors.vitaminhouse_client import VitaminHouseClient
from fnb_supplier_api.scripts.refresh_vitaminhouse import main as refresh_main


def test_vitaminhouse_adapter_rules() -> None:
    adapter = VitaminHouseAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    ck = adapter.to_raw_payload({"id": 1, "title": "Bánh A-Taste Oat Cracker Nội Địa Trung Hộp Giấy 240g", "product_type": "BÁNH QUY", "vendor": "A-Taste", "variants": [{"id": 10, "title": "Hạt Phỉ", "price": "72000"}]})
    assert ck["brand"] == "A-Taste" and ck["origin_country"] == "CN" and ck["source"]["price_includes_vat"] is True and ck["net_content_value"] == "240"

    box = adapter.to_raw_payload({"id": 2, "title": "Hộp quà trái cây Bloom & Berry 19", "product_type": "QUÀ TRÁI CÂY TƯƠI", "vendor": "VITAMIN HOUSE", "variants": [{"id": 20, "title": "Luxury", "price": "357000"}]})
    assert box["category_code"] == "fresh_fruit" and box["brand"] is None and box["origin_country"] is None

    wine = adapter.to_raw_payload({"id": 3, "title": "Set Rượu Sake Sum Vầy", "product_type": "HỘP RƯỢU SAKE", "vendor": "VITAMIN HOUSE", "variants": [{"id": 30, "title": "Đỏ", "price": "686000"}]})
    assert wine["category_code"] == "other_packaged" and wine["is_packaged"] is True and wine["brand"] is None

    assert is_vitaminhouse_non_fnb("Bàn Chải Điện Oral-B", "RĂNG MIỆNG") is True
    assert is_vitaminhouse_non_fnb("Lan Hồ Điệp", "Lan Hồ Điệp") is True
    assert is_vitaminhouse_non_fnb("Ruy băng gói quà", "PHỤ KIỆN GÓI QUÀ") is True


def test_vitaminhouse_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with VitaminHouseClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=250) as client:
        total, items = client.fetch_region_products("HCM", limit=5)
    assert total == 1 and len(items) == 1


def test_vitaminhouse_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
