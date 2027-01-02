from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.giotraicaytphcm_adapter import GioTraiCayTPHCMAdapter
from fnb_supplier_api.connectors.giotraicaytphcm_client import GioTraiCayTPHCMClient
from fnb_supplier_api.scripts.refresh_giotraicaytphcm import main as refresh_main


def test_giotraicaytphcm_adapter_rules() -> None:
    adapter = GioTraiCayTPHCMAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    b = adapter.to_raw_payload({"id": 6266, "name": "Giỏ trái cây 2 triệu TPHCM Ms127", "categories": [{"name": "Giỏ trái cây 2 Triệu"}], "prices": {"price": "2000000", "currency_minor_unit": 0}, "description": "<p>Nho xanh Mỹ, Lê Hàn Quốc</p>"})
    assert b["category_code"] == "fresh_fruit" and b["is_packaged"] is False and b["unit"] == "pcs" and b["origin_country"] is None and b["source"]["raw_price"] == 2000000

    wine = adapter.to_raw_payload({"id": 3321, "name": "Giỏ trái cây TPHCM MS104", "categories": [{"name": "Giỏ Trái Cây"}], "prices": {"price": "2300000", "currency_minor_unit": 0}, "description": "<p>Rượu vang nhập khẩu Canada</p>"})
    assert wine["category_code"] == "other_packaged" and wine["is_packaged"] is True and wine["unit"] == "box"

    tet = adapter.to_raw_payload({"id": 6273, "name": "Hộp Quà Tết 2026 VIP Ms03", "categories": [{"name": "GIỎ QUÀ"}], "prices": {"price": "1050000", "currency_minor_unit": 0}, "description": "<p>Rượu vang Mosanto. Đơn Giá chưa bao gồm VAT 8%</p>"})
    assert tet["category_code"] == "other_packaged" and tet["is_packaged"] is True and tet["source"]["price_includes_vat"] is False

    dual = adapter.to_raw_payload({"id": 4273, "name": "Cam Kiếng", "categories": [{"name": "Sản Phẩm Trái Cây Nhập Khẩu"}], "prices": {"price": "0", "currency_minor_unit": 0}, "description": "<p>Nguồn Gốc : Đài Loan Hoặc Trung Quốc</p>"})
    assert dual["origin_country"] is None

    candy = adapter.to_raw_payload({"id": 4346, "name": "Nho kẹo Mỹ", "categories": [{"name": "Sản Phẩm Trái Cây Nhập Khẩu"}], "prices": {"price": "0", "currency_minor_unit": 0}, "description": "<p>Đóng hộp 454g tiện lợi</p>"})
    assert candy["origin_country"] == "US" and candy["net_content_value"] == "454" and candy["net_content_unit"] == "g"

    fr = adapter.to_raw_payload({"id": 4501, "name": "Táo Juliet", "categories": [{"name": "Sản Phẩm Trái Cây Nhập Khẩu"}], "prices": {"price": "0", "currency_minor_unit": 0}, "description": "<p>Táo Juliet Organic nhập khẩu Pháp</p>"})
    assert fr["category_code"] == "fresh_fruit" and fr["origin_country"] == "FR" and fr["source"]["raw_price"] is None

    rk = adapter.to_raw_payload({"id": 4428, "name": "Táo Ống Rockit", "categories": [{"name": "Sản Phẩm Trái Cây Nhập Khẩu"}], "prices": {"price": "0", "currency_minor_unit": 0}, "description": "<p>Xuất xứ : New Zealand – Trọng lượng: 4 trái/ ống – 372g</p>"})
    assert rk["origin_country"] == "NZ" and rk["net_content_value"] == "372" and rk["net_content_unit"] == "g"

    multi = adapter.to_raw_payload({"id": 4487, "name": "Táo Pink Lady", "categories": [{"name": "Sản Phẩm Trái Cây Nhập Khẩu"}], "prices": {"price": "0", "currency_minor_unit": 0}, "description": "<p>Nguồn gốc : Newzealand, Mỹ – táo ngon</p>"})
    assert multi["origin_country"] is None


def test_giotraicaytphcm_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1}]))

    with GioTraiCayTPHCMClient(transport=httpx.MockTransport(handler), delay_sec=0.0, per_page=100) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_giotraicaytphcm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
