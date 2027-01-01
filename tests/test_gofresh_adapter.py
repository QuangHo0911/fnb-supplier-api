from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.gofresh_adapter import GoFreshAdapter, is_gofresh_non_fnb
from fnb_supplier_api.connectors.gofresh_client import GoFreshClient
from fnb_supplier_api.scripts.refresh_gofresh import main as refresh_main


def test_gofresh_adapter_and_floral_discard() -> None:
    adapter = GoFreshAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 100,
        "name": "Giỏ Trái Cây Lưới Hồng Cam Biếu Tặng GF814",
        "categories": [{"name": "Giỏ trái cây"}],
        "prices": {"price": "950000", "currency_minor_unit": 0},
    })
    assert pl["category_code"] == "fresh_fruit" and pl["unit"] == "pcs"
    assert pl["source"]["price_includes_vat"] is True
    assert is_gofresh_non_fnb("Bó hoa hồng đỏ", "Hoa Tươi") is True
    assert is_gofresh_non_fnb("Kệ Hoa Khai Trương Cam Đào GF681", "Hoa Tươi") is True
    assert is_gofresh_non_fnb("Giỏ Trái Cây và Hoa Tươi", "Giỏ trái cây > Hoa Tươi") is False


def test_gofresh_r2_accuracy_guards() -> None:
    adapter = GoFreshAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    dj = adapter.to_raw_payload({
        "id": 681,
        "name": "Táo Đỏ Khô Hàn Quốc Dẻo Ngọt GF708",
        "short_description": "Hộp 1kg",
        "categories": [{"name": "Trái Cây Nhập Khẩu"}],
        "prices": {"price": "220000", "currency_minor_unit": 0},
    })
    assert dj["category_code"] == "other_packaged" and dj["is_packaged"] is True and dj["unit"] == "box" and dj["net_content_value"] == "1"

    gr = adapter.to_raw_payload({
        "id": 249,
        "name": "Nho Xanh Úc Sweet Globe GF627",
        "description": "Nguyên thùng 9kg",
        "categories": [{"name": "Sản phẩm Tết"}],
        "prices": {"price": "1500000", "currency_minor_unit": 0},
    })
    assert gr["origin_country"] == "AU" and gr["unit"] == "pack" and gr["net_content_value"] == "9"

    dl = adapter.to_raw_payload({
        "id": 1203,
        "name": "Dưa Lưới Đài Loan GF732",
        "short_description": "Giá 115.000đ/kg",
        "categories": [{"name": "Trái Cây Nhập Khẩu"}],
        "prices": {"price": "115000", "currency_minor_unit": 0},
    })
    assert dl["unit"] == "kg" and dl["net_content_value"] == "1" and dl["origin_country"] == "TW"

    nho = adapter.to_raw_payload({
        "id": 751,
        "name": "Nho Mẫu Đơn Hàn Quốc GF713",
        "short_description": "Giá 250.000đ/chùm 500gr",
        "categories": [{"name": "Trái Cây Nhập Khẩu"}],
        "prices": {"price": "250000", "currency_minor_unit": 0},
    })
    assert nho["unit"] == "pack" and nho["net_content_value"] == "500" and nho["net_content_unit"] == "g"


def test_gofresh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Giỏ"}]))

    with GoFreshClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_gofresh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
