from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.phucfresh_adapter import PhucFreshAdapter, is_phucfresh_non_fnb
from fnb_supplier_api.connectors.phucfresh_client import PhucFreshClient
from fnb_supplier_api.scripts.refresh_phucfresh import main as refresh_main


def test_phucfresh_adapter_variants_origin_brand() -> None:
    adapter = PhucFreshAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 1001,
            "name": "Quýt 2PH VIP size 20",
            "alias": "quyt-2ph-vip",
            "product_type": "Trái cây nhập khẩu",
            "content": "<p>QUÝT ÚC 2PH có xuất xứ từ ÚC, mọng nước</p>",
            "variants": [{"id": 2001, "title": "1kg", "price": 120000.0}],
        }
    )
    assert pl["source"]["source_sku"] == "PF-2001"
    assert pl["source"]["url"] == "https://phucfresh.vn/quyt-2ph-vip"
    assert pl["origin_country"] == "AU"
    assert (pl["unit"], pl["net_content_value"], pl["net_content_unit"]) == ("kg", "1", "kg")
    adapter.to_ingest_item(
        {
            "id": 1002,
            "name": "Ngũ cốc Nhật Calbee 600g",
            "alias": "ngu-coc-calbee",
            "product_type": "Thực phẩm nhập khẩu",
            "variants": [{"id": 2002, "title": "Default Title", "price": 195000.0}],
        }
    )
    c = adapter.to_raw_payload(
        {
            "id": 1002,
            "name": "Ngũ cốc Nhật Calbee 600g",
            "alias": "ngu-coc-calbee",
            "product_type": "Thực phẩm nhập khẩu",
            "variants": [{"id": 2002, "title": "Default Title", "price": 195000.0}],
        }
    )
    assert c["category_code"] == "rice_grain" and c["brand"] == "Calbee" and c["net_content_value"] == "600"


def test_phucfresh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "name": "Nho", "variants": [{"id": 11, "title": "1kg", "price": 90000}]}]}))

    with PhucFreshClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_phucfresh_r2_fixes() -> None:
    adapter = PhucFreshAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_phucfresh_non_fnb("Nhang 25cm-100 Trầm") is True
    assert is_phucfresh_non_fnb("Nho xanh Shine Muscat") is False

    # Cultivar origin vs growing country
    sm = adapter.to_raw_payload(
        {
            "id": 99,
            "name": "Nho xanh Shine Muscat",
            "alias": "nho-mau-don-2",
            "product_type": "Trái cây nhập khẩu",
            "content": "<p>Nho mẫu đơn Shine Muscat có xuất xứ từ Nhật Bản và được trồng tại Hàn Quốc.</p>",
            "variants": [{"id": 991, "title": "Kg 1000 Mặc định", "price": 300000}],
        }
    )
    assert sm["origin_country"] == "KR"

    # Multi-pack carton math + unit=carton
    cb = adapter.to_raw_payload(
        {
            "id": 100,
            "name": "Ngũ cốc Nhật Calbee 600g ( Ít đường )",
            "alias": "calbee",
            "product_type": "Thực phẩm nhập khẩu",
            "variants": [{"id": 1001, "title": "Thùng 6 bịch 6 Mặc định", "price": 1020000}],
        }
    )
    assert (cb["unit"], cb["net_content_value"], cb["net_content_unit"]) == ("carton", "3600", "g")

    # 8.5kg / 8kg2 carton parsing
    nj = adapter.to_raw_payload(
        {
            "id": 101,
            "name": "Nho Xanh Autumn",
            "alias": "nho",
            "product_type": "Trái cây nhập khẩu",
            "variants": [{"id": 1011, "title": "Thùng 8kg2 8200 Mặc định", "price": 1500000}],
        }
    )
    assert (nj["unit"], nj["net_content_value"], nj["net_content_unit"]) == ("carton", "8.2", "kg")

    # Brand in content + non-fresh-fruit categories
    dm = adapter.to_raw_payload(
        {
            "id": 102,
            "name": "Ngũ Cốc Hàn",
            "alias": "ngu-coc-han",
            "product_type": "Thực Phẩm Dinh Dưỡng",
            "content": "<p>BỘT NGŨ CỐC DINH DƯỠNG DAMTUH HÀN QUỐC</p>",
            "variants": [{"id": 1021, "title": "Default Title", "price": 275000}],
        }
    )
    assert dm["brand"] == "Damtuh" and dm["category_code"] == "rice_grain"

    fc = adapter.to_raw_payload(
        {
            "id": 103,
            "name": "Kẹo Socola Ferrero Collection ( 16 viên) - Đức",
            "alias": "ferrero",
            "product_type": "Quà tặng",
            "variants": [{"id": 1031, "title": "Default Title", "price": 285000}],
        }
    )
    assert fc["category_code"] == "other_packaged" and fc["brand"] == "Ferrero"


def test_phucfresh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
