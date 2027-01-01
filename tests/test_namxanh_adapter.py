from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.namxanh_adapter import NamXanhAdapter, is_namxanh_non_fnb
from fnb_supplier_api.connectors.namxanh_client import NamXanhClient
from fnb_supplier_api.scripts.refresh_namxanh import main as refresh_main


def test_namxanh_adapter_and_scope() -> None:
    adapter = NamXanhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    fresh = adapter.to_raw_payload(
        {
            "id": 28837,
            "name": "Nấm Kim Châm Siêu Lẩu Tươi (VN)",
            "permalink": "https://namxanh.vn/kim-cham/",
            "prices": {"price": "18000", "currency_minor_unit": 0},
            "categories": [{"name": "Nấm Tươi"}],
        }
    )
    assert fresh["category_code"] == "fresh_mushroom" and fresh["is_packaged"] is False
    assert fresh["source"]["source_sku"] == "NMX-28837"
    dry = adapter.to_raw_payloads_for_product(
        {
            "id": 28756,
            "name": "Nấm Lộc Nhung Khô",
            "permalink": "https://namxanh.vn/loc-nhung/",
            "categories": [{"name": "Nấm Khô"}],
            "attributes": [{"name": "Thương hiệu", "terms": [{"name": "Nông Trại Nấm Xanh"}]}],
            "type": "variable",
            "_variations_detail": [
                {"id": 901, "variation": "Quy cách: 50gr", "prices": {"price": "40000", "currency_minor_unit": 0}, "price_html": "(đã gồm VAT)"},
                {"id": 902, "variation": "Quy cách: 1kg", "prices": {"price": "700000", "currency_minor_unit": 0}, "price_html": "(đã gồm VAT)"},
            ],
        }
    )
    assert len(dry) == 2
    assert dry[0]["category_code"] == "dried_legume_nut" and dry[0]["brand"] == "Nông Trại Nấm Xanh"
    assert dry[0]["net_content_value"] == "50" and dry[0]["source"]["price_includes_vat"] is True
    assert dry[0]["source"]["source_sku"] == "NMX-28756-901"
    assert dry[1]["unit"] == "kg" and dry[1]["net_content_value"] == "1"
    assert is_namxanh_non_fnb("Phôi Nấm Hoàng Kim", "Phôi Nấm") is True
    assert is_namxanh_non_fnb("Gấu Bông Twinkle Nấm Xanh", None) is True
    assert is_namxanh_non_fnb("Túi Kraft Quà Tặng Nấm Xanh", None) is True
    assert is_namxanh_non_fnb("Nấm Kim Châm Tươi", "Nấm Tươi") is False
    adapter.to_ingest_item(
        {
            "id": 28837,
            "name": "Nấm Kim Châm Tươi",
            "permalink": "https://namxanh.vn/kim-cham/",
            "prices": {"price": "18000", "currency_minor_unit": 0},
        }
    )


def test_namxanh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
            content=json.dumps([{"id": 1, "name": "Nấm", "prices": {"price": "18000"}}]),
        )

    with NamXanhClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_namxanh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
