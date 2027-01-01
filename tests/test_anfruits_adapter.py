from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.anfruits_adapter import AnFruitsAdapter, is_anfruits_non_fnb
from fnb_supplier_api.connectors.anfruits_client import AnFruitsClient
from fnb_supplier_api.scripts.refresh_anfruits import main as refresh_main


def test_anfruits_adapter_and_discard() -> None:
    adapter = AnFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 1,
        "name": "Giỏ Trái Cây Sinh Nhật",
        "categories": [{"name": "Quà Tặng Trái Cây"}],
        "prices": {"price": "950000", "currency_minor_unit": 0},
    })
    assert pl["category_code"] == "fresh_fruit" and pl["unit"] == "pcs"
    assert is_anfruits_non_fnb("Bó hoa hồng đỏ", "Hoa tươi") is True


def test_anfruits_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Giỏ"}]))

    with AnFruitsClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_anfruits_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
