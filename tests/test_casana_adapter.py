from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.casana_adapter import CasanaAdapter
from fnb_supplier_api.connectors.casana_client import CasanaClient
from fnb_supplier_api.scripts.refresh_casana import main as refresh_main


def test_casana_adapter() -> None:
    adapter = CasanaAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 602,
            "name": "Giỏ Trái Cây Dâng Lễ – Thành Tâm Tôn Kính",
            "permalink": "https://casana.vn/gio-1/",
            "prices": {"price": "1000000", "currency_minor_unit": 0},
            "categories": [{"name": "Giỏ quà & combo"}],
        }
    )
    assert pl["category_code"] == "fresh_fruit" and pl["source"]["source_sku"] == "CSN-602"
    assert pl["source"]["raw_price"] == 1000000 and pl["source"]["price_includes_vat"] is None
    adapter.to_ingest_item(
        {
            "id": 602,
            "name": "Giỏ Trái Cây Dâng Lễ",
            "permalink": "https://casana.vn/gio-1/",
            "prices": {"price": "1000000", "currency_minor_unit": 0},
        }
    )


def test_casana_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
            content=json.dumps([{"id": 1, "name": "Giỏ", "prices": {"price": "1000000"}}]),
        )

    with CasanaClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_casana_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
