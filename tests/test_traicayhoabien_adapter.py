from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.traicayhoabien_adapter import TraiCayHoaBienAdapter, is_traicayhoabien_non_fnb
from fnb_supplier_api.connectors.traicayhoabien_client import TraiCayHoaBienClient
from fnb_supplier_api.scripts.refresh_traicayhoabien import main as refresh_main


def test_traicayhoabien_adapter_and_prefix_strip() -> None:
    adapter = TraiCayHoaBienAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    apple = adapter.to_raw_payload({"id": 1, "name": "TÁO XANH MỸ", "prices": {"price": "129000", "currency_minor_unit": 0}, "categories": [{"name": "Trái Cây Nhập Khẩu"}]})
    assert apple["category_code"] == "fresh_fruit" and apple["brand"] is None and apple["origin_country"] == "US"
    biscuit = adapter.to_raw_payload({"id": 42005, "name": "BÁNH QUY NƯỚNG HỖN HỢP MONDE 800G", "prices": {"price": "419000", "currency_minor_unit": 0}, "categories": [{"name": "Bánh"}]})
    assert biscuit["brand"] == "Monde" and biscuit["net_content_value"] == "800" and biscuit["net_content_unit"] == "g"
    assert is_traicayhoabien_non_fnb("NRT BẢO VỆ VƯỢT TRỘI LIFEBUOY 499G", "Chăm Sóc Cá Nhân | Sữa Rửa Tay") is True
    assert is_traicayhoabien_non_fnb("TẨY NHÀ TẮM DUCK HƯƠNG HOA HỒNG 900ML", "Sản Phẩm Khác") is True

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<span>Add</span><small>Tip</small>" + json.dumps([{"id": 42005, "name": "MONDE"}]))

    with TraiCayHoaBienClient(transport=httpx.MockTransport(handler), delay_sec=0.0, per_page=100) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and items[0]["id"] == 42005


def test_traicayhoabien_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
