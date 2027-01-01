from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.phuclocphatfruits_adapter import PhucLocPhatFruitsAdapter
from fnb_supplier_api.connectors.phuclocphatfruits_client import PhucLocPhatFruitsClient
from fnb_supplier_api.scripts.refresh_phuclocphatfruits import main as refresh_main


def test_phuclocphatfruits_adapter() -> None:
    adapter = PhucLocPhatFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 988,
            "name": "Giỏ trái cây 22",
            "permalink": "https://phuclocphatfruits.com/gio-22/",
            "prices": {"price": "475000", "currency_minor_unit": 0},
            "categories": [{"name": "Giỏ trái cây"}],
        }
    )
    assert pl["source"]["source_sku"] == "PLP-988" and pl["source"]["raw_price"] == 475000
    assert adapter.to_raw_payload({"id": 981, "name": "Giỏ 10", "prices": {"price": "0", "currency_minor_unit": 0}})["source"]["raw_price"] is None
    adapter.to_ingest_item({"id": 988, "name": "Giỏ trái cây 22", "permalink": "https://phuclocphatfruits.com/gio-22/", "prices": {"price": "475000", "currency_minor_unit": 0}})


def test_phuclocphatfruits_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Giỏ", "prices": {"price": "475000"}}]))

    with PhucLocPhatFruitsClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_phuclocphatfruits_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
