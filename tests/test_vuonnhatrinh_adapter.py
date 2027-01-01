from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.vuonnhatrinh_adapter import VuonNhaTrinhAdapter
from fnb_supplier_api.connectors.vuonnhatrinh_client import VuonNhaTrinhClient
from fnb_supplier_api.scripts.refresh_vuonnhatrinh import main as refresh_main


def test_vuonnhatrinh_adapter_sweet_potato_and_coffee() -> None:
    adapter = VuonNhaTrinhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    p1 = adapter.to_raw_payload(
        {
            "id": 6929,
            "name": "Khoai lang mật Đà Lạt (Tà Nung) &#8211; Túi 200 gram",
            "permalink": "https://vuonnhatrinh.com/khoai-lang-mat-200g/",
            "prices": {"price": "8000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau củ Đà Lạt"}],
            "is_in_stock": True,
        }
    )
    assert p1["category_code"] == "fresh_vegetable"
    assert p1["unit"] == "bag"
    assert p1["net_content_value"] == "200"
    assert p1["net_content_unit"] == "g"
    assert p1["source"]["raw_price"] == 8000
    assert p1["source"]["price_includes_vat"] is None
    assert p1["origin_country"] == "VN"
    assert p1["brand_status"] == "unbranded"
    adapter.to_ingest_item(
        {
            "id": 6929,
            "name": "Khoai lang mật Đà Lạt (Tà Nung) &#8211; Túi 200 gram",
            "permalink": "https://vuonnhatrinh.com/khoai-lang-mat-200g/",
            "prices": {"price": "8000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau củ Đà Lạt"}],
        }
    )

    p2 = adapter.to_raw_payload(
        {
            "id": 18133,
            "name": "Cà phê Arabica Cầu Đất Đà Lạt",
            "permalink": "https://vuonnhatrinh.com/ca-phe-arabica/",
            "prices": {"price": "200000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau củ Đà Lạt"}],
            "is_in_stock": True,
        }
    )
    assert p2["category_code"] == "coffee_tea"
    assert p2["brand"] is None
    assert p2["brand_status"] == "unbranded"

    p3 = adapter.to_raw_payload(
        {
            "id": 18117,
            "name": "Khoai lang mật Đà Lạt Tà Nung bán tại Sài Gòn HCM 2023",
            "description": "<p>Khoai lang mật Đà Lạt loại nhất (4 – 5) củ 1kg. giá 40k/kg</p>",
            "permalink": "https://vuonnhatrinh.com/khoai-lang-mat/",
            "prices": {"price": "40000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau củ Đà Lạt"}],
        }
    )
    assert p3["unit"] == "kg"
    assert p3["net_content_value"] == "1"
    assert p3["net_content_unit"] == "kg"

    p4 = adapter.to_raw_payload(
        {
            "id": 6783,
            "name": "Mứt me cay 500gram",
            "short_description": "<p>Hộp 500gram</p>",
            "permalink": "https://vuonnhatrinh.com/mut-me-cay/",
            "prices": {"price": "110000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Mứt Tết"}],
        }
    )
    assert p4["unit"] == "box"
    assert p4["net_content_value"] == "500"
    assert p4["net_content_unit"] == "g"


def test_vuonnhatrinh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1", "content-type": "application/json"},
            content=json.dumps([{"id": 6929, "name": "Khoai lang", "prices": {"price": "8000"}}]),
        )

    with VuonNhaTrinhClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1
    assert len(items) == 1


def test_vuonnhatrinh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
