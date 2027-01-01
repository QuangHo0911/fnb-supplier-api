from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.traicaydonglanh_adapter import TraiCayDongLanhAdapter
from fnb_supplier_api.connectors.traicaydonglanh_client import TraiCayDongLanhClient
from fnb_supplier_api.scripts.refresh_traicaydonglanh import main as refresh_main


def test_traicaydonglanh_adapter_multipack_and_nfc() -> None:
    adapter = TraiCayDongLanhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 4131,
            "name": "Chanh dây đông lạnh định lượng 100gr (10 gói x 100gr)",
            "permalink": "https://traicaydonglanh.com/chanh-day-100gr",
            "prices": {"price": "85000", "currency_minor_unit": 0},
            "categories": [{"name": "Chanh dây đông lạnh"}],
        }
    )
    assert pl["category_code"] == "frozen_produce" and pl["unit"] == "pack"
    assert pl["net_content_value"] == "1000" and pl["net_content_unit"] == "g"
    assert pl["brand"] == "Lộc Phát" and pl["brand_status"] == "branded"
    assert pl["source"]["source_sku"] == "TCDL-4131"
    bag = adapter.to_raw_payload(
        {
            "id": 66,
            "name": "Dâu tây Đa\u0300 La\u0323t đông lạnh nguyên trái túi 1kg",
            "permalink": "https://traicaydonglanh.com/dau-tay",
            "prices": {"price": "103000", "currency_minor_unit": 0},
            "categories": [],
        }
    )
    assert bag["origin_country"] == "VN" and bag["unit"] == "kg" and bag["net_content_value"] == "1"
    adapter.to_ingest_item(
        {
            "id": 66,
            "name": "Dâu tây Đà Lạt túi 1kg",
            "permalink": "https://traicaydonglanh.com/dau-tay",
            "prices": {"price": "103000", "currency_minor_unit": 0},
        }
    )
    assert adapter.to_raw_payload({"id": 21, "name": "Bơ túi 1kg", "prices": {"price": "0", "currency_minor_unit": 0}})["source"]["raw_price"] is None


def test_traicaydonglanh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
            content=json.dumps([{"id": 1, "name": "Chanh dây túi 1kg", "prices": {"price": "85000"}}]),
        )

    with TraiCayDongLanhClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_traicaydonglanh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
