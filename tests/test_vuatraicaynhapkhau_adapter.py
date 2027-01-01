from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.vuatraicaynhapkhau_adapter import VuaTraiCayNhapKhauAdapter
from fnb_supplier_api.connectors.vuatraicaynhapkhau_client import VuaTraiCayNhapKhauClient
from fnb_supplier_api.scripts.refresh_vuatraicaynhapkhau import main as refresh_main


def test_vuatraicaynhapkhau_adapter() -> None:
    adapter = VuaTraiCayNhapKhauAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 39,
            "name": "Táo Mỹ",
            "permalink": "https://vuatraicaynhapkhau.com/tao-my/",
            "short_description": "Táo Mỹ nhập khẩu, đóng thùng nguyên đai 20kg. Giá sỉ 1.750.000đ/thùng.",
            "prices": {"price": "1750000", "currency_minor_unit": 0},
            "categories": [{"name": "Táo nhập khẩu"}],
        }
    )
    assert pl["unit"] == "carton" and pl["net_content_value"] == "20" and pl["net_content_unit"] == "kg"
    assert pl["source"]["source_sku"] == "VTN-39" and pl["source"]["raw_price"] == 1750000
    assert pl["vat_status"] == "taxable" and pl["vat_rate"] == 8 and pl["source"]["price_includes_vat"] is False
    html_only = adapter.to_raw_payload(
        {
            "id": 253,
            "name": "Lê Đường Hà Giang",
            "permalink": "https://vuatraicaynhapkhau.com/le/",
            "_html_text": "<span>270.000 ₫ (chưa VAT) / thùng 9,7kg</span>",
            "prices": {"price": "270000", "currency_minor_unit": 0},
        }
    )
    assert html_only["unit"] == "carton" and html_only["net_content_value"] == "9.7"
    adapter.to_ingest_item(
        {
            "id": 39,
            "name": "Táo Mỹ",
            "permalink": "https://vuatraicaynhapkhau.com/tao-my/",
            "short_description": "đóng thùng nguyên đai 20kg",
            "prices": {"price": "1750000", "currency_minor_unit": 0},
        }
    )


def test_vuatraicaynhapkhau_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
            content=json.dumps([{"id": 1, "name": "Táo Mỹ", "prices": {"price": "1750000"}}]),
        )

    with VuaTraiCayNhapKhauClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_vuatraicaynhapkhau_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
