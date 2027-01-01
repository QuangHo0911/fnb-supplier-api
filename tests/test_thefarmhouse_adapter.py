from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.thefarmhouse_adapter import TheFarmHouseAdapter
from fnb_supplier_api.connectors.thefarmhouse_client import TheFarmHouseClient
from fnb_supplier_api.scripts.refresh_thefarmhouse import main as refresh_main


def test_thefarmhouse_adapter_rules() -> None:
    adapter = TheFarmHouseAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    h = adapter.to_raw_payload({"id": 1, "title": "Mật ong rừng Eakar Daklak 500ml/Premium honey", "product_type": "Khác", "variants": [{"id": 10, "price": "275000"}]})
    assert h["category_code"] == "sugar_sweetener" and h["brand"] == "The Farm House" and h["origin_country"] == "VN" and h["unit"] == "bottle" and h["net_content_value"] == "500"

    r = adapter.to_raw_payload({"id": 2, "title": "Sữa ong chúa nguyên chất 100g", "product_type": "Khác", "variants": [{"id": 20, "price": "263000"}]})
    assert r["category_code"] == "other_packaged" and r["unit"] == "jar" and r["brand"] == "The Farm House"

    mg = adapter.to_raw_payload({"id": 3, "title": "Lá sung Mỹ tươi 100gr/ Fresh fig leaves 100gr", "product_type": "Hoa Lá Trang Trí", "variants": [{"id": 30, "price": "92000"}]})
    assert mg["category_code"] == "fresh_herb" and mg["is_packaged"] is False and mg["brand"] is None and mg["origin_country"] is None

    fl = adapter.to_raw_payload({"id": 4, "title": "Hoa vạn thọ pháp mini 50g", "product_type": "Hoa Lá Trang Trí", "variants": [{"id": 40, "price": "137500"}]})
    assert fl["category_code"] == "fresh_herb" and fl["origin_country"] is None and fl["net_content_value"] == "50"

    hc = adapter.to_raw_payload({"id": 5, "title": "Mật ong bánh tổ (500g)", "product_type": "Khác", "body_html": "<p>Xuất xứ/ Origin: Eakar, Đăk Lăk</p>", "variants": [{"id": 50, "price": "209000"}]})
    assert hc["origin_country"] == "VN" and hc["category_code"] == "sugar_sweetener"

    hb = adapter.to_raw_payload({"id": 6, "title": "Húng quế tí hon 50g", "product_type": "Hoa Lá Trang Trí", "body_html": "<p>Giống húng quế Việt Nam, phù hợp món Nhật – Việt.</p>", "variants": [{"id": 60, "price": "80000"}]})
    assert hb["origin_country"] is None and hb["category_code"] == "fresh_herb"


def test_thefarmhouse_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with TheFarmHouseClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_thefarmhouse_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
