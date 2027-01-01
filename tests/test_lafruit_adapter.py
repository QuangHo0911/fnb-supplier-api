from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.lafruit_adapter import LaFruitAdapter
from fnb_supplier_api.connectors.lafruit_client import LaFruitClient
from fnb_supplier_api.scripts.refresh_lafruit import main as refresh_main


def test_lafruit_adapter_and_no_vendor_origin_contradiction() -> None:
    adapter = LaFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 55344106,
            "name": "Cherry canada 8.5",
            "product_type": "Trái cây",
            "vendor": "Mỹ",
            "url": "/cherry-canada",
            "variants": [{"id": 10, "title": "Default Title", "price": 380000.0}],
        }
    )
    assert pl["category_code"] == "fresh_fruit" and pl["origin_country"] is None and pl["brand"] is None
    assert pl["source"]["source_sku"] == "LFR-10"
    box = adapter.to_raw_payload(
        {
            "id": 54311289,
            "name": "Hộp mít đỏ Indo 400gram ( không hạt )",
            "product_type": "Trái cây",
            "url": "/mit-do",
            "variants": [{"id": 11, "title": "Default Title", "price": 75000.0}],
        }
    )
    assert box["unit"] == "box" and box["net_content_value"] == "400" and box["net_content_unit"] == "g"
    assert box["category_code"] == "fresh_fruit" and box["is_packaged"] is False
    drg = adapter.to_raw_payload(
        {"id": 1, "name": "Socola Hạt Phỉ Dragonberry 70G", "product_type": "đồ khô", "url": "/s", "variants": [{"id": 20, "title": "Default Title", "price": 129000.0}]}
    )
    assert drg["brand"] == "Dragonberry" and drg["category_code"] == "other_packaged"
    juice = adapter.to_raw_payload(
        {"id": 2, "name": "Nước ép cam tươi", "product_type": "Nước ép tươi nguyên vị", "url": "/j", "variants": [{"id": 21, "title": "Default Title", "price": 39000.0}]}
    )
    assert juice["brand"] == "Là Fruit" and juice["category_code"] == "beverage_rtd"
    adapter.to_ingest_item(
        {
            "id": 56538690,
            "name": "Cam Nam Phi",
            "product_type": "Trái cây",
            "url": "/cam",
            "variants": [{"id": 12, "title": "Default Title", "price": 80000.0}],
        }
    )


def test_lafruit_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "name": "Cam", "variants": [{"id": 10, "price": 80000}]}]}),
        )

    with LaFruitClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_lafruit_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
