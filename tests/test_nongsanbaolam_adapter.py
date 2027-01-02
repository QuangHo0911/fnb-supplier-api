from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.nongsanbaolam_adapter import NongSanBaoLamAdapter
from fnb_supplier_api.connectors.nongsanbaolam_client import NongSanBaoLamClient
from fnb_supplier_api.scripts.refresh_nongsanbaolam import main as refresh_main


def test_nongsanbaolam_adapter_and_prefix_strip() -> None:
    adapter = NongSanBaoLamAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    kiwi = adapter.to_raw_payload({"id": 5907, "name": "Kiwi đỏ", "prices": {"price": "65000", "currency_minor_unit": 0}, "categories": [{"name": "Kiwi"}]})
    assert kiwi["category_code"] == "fresh_fruit" and kiwi["brand"] is None and kiwi["source"]["raw_price"] == 65000
    cherry = adapter.to_raw_payload({"id": 5880, "name": "Cherry Úc", "prices": {"price": "249000", "currency_minor_unit": 0}, "categories": [{"name": "Cherry"}]})
    assert cherry["category_code"] == "fresh_fruit" and cherry["origin_country"] == "AU"
    veg = adapter.to_raw_payload({"id": 1, "name": "Khoai lang Dương Ngọc size 7-9củ/kg", "prices": {"price": "45000", "currency_minor_unit": 0}, "categories": [{"name": "Rau - Củ - Quả"}]})
    assert veg["category_code"] == "fresh_vegetable"

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text='<?php function foo() { return []; } ?>' + json.dumps([{"id": 5907, "name": "Kiwi đỏ"}]))

    with NongSanBaoLamClient(transport=httpx.MockTransport(handler), delay_sec=0.0, per_page=100) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and items[0]["id"] == 5907


def test_nongsanbaolam_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
