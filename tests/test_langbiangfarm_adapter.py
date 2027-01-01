from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.langbiangfarm_adapter import LangbiangFarmAdapter, is_langbiangfarm_non_fnb
from fnb_supplier_api.connectors.langbiangfarm_client import LangbiangFarmClient
from fnb_supplier_api.scripts.refresh_langbiangfarm import main as refresh_main


def test_langbiangfarm_adapter_and_scope_guard() -> None:
    adapter = LangbiangFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_langbiangfarm_non_fnb("Hạt giống bí khổng lồ – hạt", ["Hạt giống"]) is True
    assert is_langbiangfarm_non_fnb("Bí ngô mini", ["Bí kiểng", "Decorative Pumpkins"]) is True
    assert is_langbiangfarm_non_fnb("Cần tây baby túi 300gr", []) is False

    p = adapter.to_raw_payload(
        {
            "id": 4297,
            "name": "Cần tây baby túi 300gr",
            "permalink": "https://langbiangfarm.com.vn/can-tay-baby-tui-300gr/",
            "prices": {"price": "32000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [],
        }
    )
    assert p["category_code"] == "fresh_vegetable"
    assert p["unit"] == "bag"
    assert p["net_content_value"] == "300"
    assert p["net_content_unit"] == "g"
    assert p["source"]["raw_price"] == 32000
    assert p["source"]["price_includes_vat"] is None
    adapter.to_ingest_item(
        {
            "id": 4297,
            "name": "Cần tây baby túi 300gr",
            "permalink": "https://langbiangfarm.com.vn/can-tay-baby-tui-300gr/",
            "prices": {"price": "32000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [],
        }
    )

    p_zero = adapter.to_raw_payload(
        {
            "id": 4424,
            "name": "Bắp cải trái tim baby &#8211; Cabbisi",
            "permalink": "https://langbiangfarm.com.vn/bap-cai/",
            "prices": {"price": "0", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Vegetable"}],
        }
    )
    assert p_zero["source"]["raw_price"] is None

    p_palermo = adapter.to_raw_payload(
        {
            "id": 4290,
            "name": "Ớt palermo loại 1 (kg)",
            "permalink": "https://langbiangfarm.com.vn/ot-palermo-loai-1-kg/",
            "prices": {"price": "150000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [],
        }
    )
    assert p_palermo["category_code"] == "fresh_fruit"
    assert p_palermo["unit"] == "kg"

    p_brand = adapter.to_raw_payload(
        {
            "id": 1908,
            "name": "Xà lách Lolo Xanh",
            "short_description": "<p>Quấn màng phần gốc, bao bì thương hiệu Langbiang Farm</p>",
            "permalink": "https://langbiangfarm.com.vn/xa-lach-lolo-xanh/",
            "prices": {"price": "10000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Vegetable"}],
        }
    )
    assert p_brand["brand"] == "Langbiang Farm"
    assert p_brand["brand_status"] == "house_brand"
    assert p_brand["is_packaged"] is True


def test_langbiangfarm_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1", "content-type": "application/json"},
            content=json.dumps([{"id": 4297, "name": "Cần tây", "prices": {"price": "32000"}}]),
        )

    with LangbiangFarmClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1
    assert len(items) == 1


def test_langbiangfarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
