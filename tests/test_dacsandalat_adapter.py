from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.dacsandalat_adapter import DacSanDaLatAdapter, is_dacsandalat_non_fnb
from fnb_supplier_api.connectors.dacsandalat_client import DacSanDaLatClient
from fnb_supplier_api.scripts.refresh_dacsandalat import main as refresh_main


def test_dacsandalat_adapter() -> None:
    adapter = DacSanDaLatAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    fresh = adapter.to_raw_payload(
        {
            "id": 17745,
            "name": "Chanh dây tím ngọt",
            "permalink": "https://dacsandalat.com.vn/chanh-day/",
            "prices": {"price": "150000", "currency_minor_unit": 0},
            "categories": [{"name": "Nông sản tươi sạch"}],
        }
    )
    assert fresh["category_code"] == "fresh_fruit" and fresh["source"]["source_sku"] == "DSDL-17745"
    vs = adapter.to_raw_payloads_for_product(
        {
            "id": 19605,
            "name": "Sữa chua sấy thăng hoa",
            "permalink": "https://dacsandalat.com.vn/sc/",
            "type": "variable",
            "_variations_detail": [
                {"id": 19619, "variation": "Chọn vị: Vị matcha", "prices": {"price": "80000", "currency_minor_unit": 0}},
                {"id": 19618, "variation": "Chọn vị: Vị dâu tây", "prices": {"price": "80000", "currency_minor_unit": 0}},
            ],
        }
    )
    assert len(vs) == 2 and vs[0]["source"]["source_sku"] == "DSDL-19605-19619"
    assert vs[0]["brand"] == "DaLaVi"
    dh = adapter.to_raw_payload(
        {"id": 16698, "name": "Bột cần tây", "permalink": "https://dacsandalat.com.vn/bc/", "categories": [{"name": "Bột rau củ quả sấy lạnh"}], "description": "Liên hệ đặt hàng DaLaVi. HSTCB: 11/DALA GROUP/2019", "prices": {"price": "0", "currency_minor_unit": 0}}
    )
    assert dh["brand"] == "Dalahouse"
    assert is_dacsandalat_non_fnb("Hoa Bất Tử tình yêu") is True
    adapter.to_ingest_item({"id": 17745, "name": "Chanh dây tím ngọt", "permalink": "https://dacsandalat.com.vn/c/", "prices": {"price": "150000", "currency_minor_unit": 0}, "categories": [{"name": "Nông sản tươi sạch"}]})


def test_dacsandalat_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Dâu", "type": "simple", "prices": {"price": "100000"}}]))

    with DacSanDaLatClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_dacsandalat_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
