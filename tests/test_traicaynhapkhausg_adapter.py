from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.traicaynhapkhausg_adapter import TraiCayNhapKhauSGAdapter, is_traicaynhapkhausg_non_fnb
from fnb_supplier_api.connectors.traicaynhapkhausg_client import TraiCayNhapKhauSGClient
from fnb_supplier_api.scripts.refresh_traicaynhapkhausg import main as refresh_main


def test_traicaynhapkhausg_adapter_and_discard() -> None:
    adapter = TraiCayNhapKhauSGAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 1,
        "name": "Giỏ trái cây chúc mừng khai trương",
        "categories": [{"name": "GIỎ QUÀ TẶNG TRÁI CÂY"}],
        "prices": {"price": "950000", "currency_minor_unit": 0},
    })
    assert pl["category_code"] == "fresh_fruit" and pl["unit"] == "pcs"
    assert is_traicaynhapkhausg_non_fnb("Bó hoa tươi sinh nhật", "Hoa tươi") is True
    assert is_traicaynhapkhausg_non_fnb("GIỎ HOA TRÁI TIM TONE ĐỎ CHÚC MỪNG", "GIỎ HOA CHÚC MỪNG") is True

    d = adapter.to_raw_payload({"id": 2, "name": "Dưa lưới Đài (giá/kg)", "categories": [], "prices": {"price": "90000", "currency_minor_unit": 0}})
    assert d["origin_country"] == "TW" and d["unit"] == "kg" and d["net_content_value"] == "1"

    kw = adapter.to_raw_payload({"id": 3, "name": "Kiwi vàng Newzeland", "categories": [], "prices": {"price": "200000", "currency_minor_unit": 0}})
    assert kw["origin_country"] == "NZ"

    ap = adapter.to_raw_payload({"id": 4, "name": "TÁO CHERRY", "description": "HỘP 500GR", "categories": [], "prices": {"price": "85000", "currency_minor_unit": 0}})
    assert ap["unit"] == "box" and ap["net_content_value"] == "500" and ap["net_content_unit"] == "g"


def test_traicaynhapkhausg_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Giỏ"}]))

    with TraiCayNhapKhauSGClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_traicaynhapkhausg_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
