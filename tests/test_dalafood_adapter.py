from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.dalafood_adapter import DalafoodAdapter, is_dalafood_non_fnb
from fnb_supplier_api.connectors.dalafood_client import DalafoodClient
from fnb_supplier_api.scripts.refresh_dalafood import main as refresh_main


def test_dalafood_adapter_and_scope() -> None:
    adapter = DalafoodAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_dalafood_non_fnb("Hoa Cúc", ["Hoa"]) is True
    assert is_dalafood_non_fnb("Xà lách lolo xanh 300g", ["Rau"]) is False

    p = adapter.to_raw_payload(
        {
            "id": 5229,
            "name": "Xà lách lolo xanh 300g",
            "permalink": "https://dalafood.vn/xa-lach-lolo-xanh-300g/",
            "prices": {"price": "25000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau"}],
        }
    )
    assert p["category_code"] == "fresh_vegetable"
    assert p["unit"] == "pack"
    assert p["net_content_value"] == "300"
    assert p["net_content_unit"] == "g"
    assert p["source"]["raw_price"] == 25000
    assert p["source"]["price_includes_vat"] is None
    adapter.to_ingest_item(
        {
            "id": 5229,
            "name": "Xà lách lolo xanh 300g",
            "permalink": "https://dalafood.vn/xa-lach-lolo-xanh-300g/",
            "prices": {"price": "25000", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau"}],
        }
    )

    p_herb = adapter.to_raw_payload(
        {
            "id": 4880,
            "name": "Húng Cây",
            "permalink": "https://dalafood.vn/hung-cay/",
            "prices": {"price": "0", "currency_code": "VND", "currency_minor_unit": 0},
            "categories": [{"name": "Rau gia vị"}],
        }
    )
    assert p_herb["category_code"] == "fresh_herb"
    assert p_herb["source"]["raw_price"] is None

    p_pot = adapter.to_raw_payload(
        {"id": 4790, "name": "Khoai tây hồng 500g", "permalink": "https://dalafood.vn/kth/", "prices": {"price": "50000"}, "categories": [{"name": "Củ"}]}
    )
    assert p_pot["category_code"] == "fresh_vegetable"

    p_mush = adapter.to_raw_payload(
        {"id": 5020, "name": "Nấm hương", "permalink": "https://dalafood.vn/nh/", "prices": {"price": "0"}, "categories": [{"name": "Nấm"}]}
    )
    assert p_mush["category_code"] == "fresh_mushroom"

    p_thai = adapter.to_raw_payload(
        {"id": 4793, "name": "Khoai lang sữa (Trắng) 300g", "description": "nhập khẩu từ Thái Lan", "permalink": "https://dalafood.vn/kls/", "prices": {"price": "40000"}, "categories": [{"name": "Củ"}]}
    )
    assert p_thai["origin_country"] == "TH"

    p_box = adapter.to_raw_payload(
        {"id": 4893, "name": "Hộp rau gia đình", "description": "Thùng rau 6kg Dala Farm", "permalink": "https://dalafood.vn/hrgd/", "prices": {"price": "399000"}, "categories": [{"name": "Box Rau"}]}
    )
    assert p_box["unit"] == "box" and p_box["net_content_value"] == "6" and p_box["net_content_unit"] == "kg"

    p_dry = adapter.to_raw_payload(
        {"id": 5041, "name": "Hồng dẻo", "description": "sấy dẻo", "permalink": "https://dalafood.vn/hd/", "prices": {"price": "0"}, "categories": [{"name": "Quả"}]}
    )
    assert p_dry["category_code"] == "other_packaged" and p_dry["is_packaged"] is True


def test_dalafood_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1", "content-type": "application/json"},
            content=json.dumps([{"id": 5229, "name": "Xà lách", "prices": {"price": "25000"}}]),
        )

    with DalafoodClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1
    assert len(items) == 1


def test_dalafood_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
