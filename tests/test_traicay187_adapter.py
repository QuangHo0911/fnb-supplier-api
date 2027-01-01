from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.traicay187_adapter import TraiCay187Adapter, is_traicay187_non_fnb
from fnb_supplier_api.connectors.traicay187_client import TraiCay187Client
from fnb_supplier_api.scripts.refresh_traicay187 import main as refresh_main


def test_traicay187_adapter_origin_non_fnb_unit() -> None:
    adapter = TraiCay187Adapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_traicay187_non_fnb("Bó Hoa Crimson Desire", "Hoa Tươi") is True
    assert is_traicay187_non_fnb("Giỏ Trái Cây", "giỏ trái cây") is False

    pl = adapter.to_raw_payload(
        {
            "id": 1001,
            "title": "Dâu Hàn Quốc - Hộp 330g",
            "handle": "dau-han",
            "vendor": "HÀN QUỐC",
            "product_type": "Khác",
            "variants": [{"id": 2001, "title": "Default Title", "price": "220000"}],
        }
    )
    assert pl["source"]["source_sku"] == "TC187-2001"
    assert pl["origin_country"] == "KR" and pl["brand"] is None
    assert (pl["unit"], pl["net_content_value"], pl["net_content_unit"]) == ("box", "330", "g")

    gio = adapter.to_raw_payload(
        {
            "id": 1002,
            "title": "Giỏ Trái Cây Chúc Mừng",
            "handle": "gio",
            "vendor": "New Zealand",
            "product_type": "giỏ trái cây",
            "variants": [{"id": 2002, "title": "Default Title", "price": "950000"}],
        }
    )
    assert gio["origin_country"] is None and gio["unit"] == "pcs"

    # R2 fixes: conflicting CN origin, Tunisia, Sz 2JD - KG, Hộp variant, health hamper
    ch = adapter.to_raw_payload({"id": 1003, "title": "CHERRY CHILE", "vendor": "Chile", "product_type": "Trái Cây Nhập Khẩu", "variants": [{"id": 2003, "title": "Sz 2JD - KG", "price": "399000"}]})
    assert (ch["unit"], ch["net_content_value"], ch["net_content_unit"]) == ("kg", "1", "kg")
    bb = adapter.to_raw_payload({"id": 1004, "title": "Việt Quất Cúp", "vendor": "Khác", "product_type": "Khác", "variants": [{"id": 2004, "title": "Hộp", "price": "99000"}]})
    assert bb["unit"] == "box"
    assert adapter.to_raw_payload({"id": 1005, "title": "NHO SỮA ĐÀI LOAN", "vendor": "Trung Quốc", "product_type": "Trái Cây Nhập Khẩu", "variants": [{"id": 2005, "title": "KG", "price": "190000"}]})["origin_country"] is None
    assert adapter.to_raw_payload({"id": 1006, "title": "CHÀ LÀ NGUYÊN CÀNH", "vendor": "Tunisia", "product_type": "Khác", "variants": [{"id": 2006, "title": "1 Hộp", "price": "150000"}]})["origin_country"] == "TN"
    assert adapter.to_raw_payload({"id": 1008, "title": "Nho Sữa Giống Nhật", "vendor": "Khác", "product_type": "Trái Cây Nhập Khẩu", "variants": [{"id": 2008, "title": "KG", "price": "320000"}]})["origin_country"] is None
    hl = adapter.to_raw_payload({"id": 1007, "title": "Giỏ Quà Sức Khỏe Blush Serenity", "vendor": "Trái Cây 187", "product_type": "giỏ quà", "variants": [{"id": 2007, "title": "Default Title", "price": "850000"}]})
    assert hl["category_code"] == "other_packaged" and hl["is_packaged"] is True


def test_traicay187_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "title": "Táo", "variants": [{"id": 11, "title": "1kg", "price": "90000"}]}]}))

    with TraiCay187Client(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_traicay187_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
