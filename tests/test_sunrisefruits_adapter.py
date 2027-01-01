from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.sunrisefruits_adapter import SunriseFruitsAdapter, is_sunrisefruits_excluded
from fnb_supplier_api.connectors.sunrisefruits_client import SunriseFruitsClient
from fnb_supplier_api.scripts.refresh_sunrisefruits import main as refresh_main


def test_sunrisefruits_adapter_origin_milk_beverage() -> None:
    adapter = SunriseFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 1001,
            "name": "Nho Mẫu Đơn - Giống Nhật TSUKI",
            "alias": "nho-mau-don",
            "product_type": "TRÁI CÂY NHẬP KHẨU",
            "content": "<p>Xuất xứ: Trung Quốc (giống Shine Muscat Nhật)</p>",
            "variants": [{"id": 2001, "title": "1kg", "price": 250000.0}],
        }
    )
    assert pl["source"]["source_sku"] == "SRF-2001"
    assert pl["origin_country"] == "CN"
    assert (pl["unit"], pl["net_content_value"], pl["net_content_unit"]) == ("kg", "1", "kg")

    oat = adapter.to_raw_payload(
        {
            "id": 1002,
            "name": "Sữa yến mạch Oatside Barista Blend (6 x 1L)",
            "alias": "oatside",
            "product_type": "sữa",
            "vendor": "OATSIDE",
            "variants": [{"id": 2002, "title": "Default Title", "price": 320000.0}],
        }
    )
    assert oat["category_code"] == "milk_cream" and oat["brand"] == "Oatside"

    cc = adapter.to_raw_payload(
        {
            "id": 1003,
            "name": "Coca nắp vặn - 300ml",
            "alias": "coca",
            "product_type": "BÁNH KẸO",
            "variants": [{"id": 2003, "title": "Default Title", "price": 12000.0}],
        }
    )
    assert cc["category_code"] == "beverage_rtd" and cc["brand"] == "Coca-Cola" and cc["net_content_value"] == "300"


def test_sunrisefruits_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "name": "Cherry", "variants": [{"id": 11, "title": "500g", "price": 190000}]}]}))

    with SunriseFruitsClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_sunrisefruits_r2_fixes() -> None:
    adapter = SunriseFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_sunrisefruits_excluded("Túi giấy Sunrise Fruit - Size XL") is True
    assert is_sunrisefruits_excluded("Kiwi Vàng - Không dùng Vàng size 22") is True

    # Structured variant.unit="Kg" prevents carton title weight corruption
    cam = adapter.to_raw_payload(
        {
            "id": 1,
            "name": "Cam Úc - Cam Grove 16kg/thùng",
            "product_type": "TRÁI CÂY NHẬP KHẨU",
            "variants": [{"id": 11, "title": "Default Title", "unit": "Kg", "price": 150000}],
        }
    )
    assert (cam["unit"], cam["net_content_value"], cam["net_content_unit"]) == ("kg", "1", "kg")

    # Oatside 3-pack
    oat3 = adapter.to_raw_payload(
        {
            "id": 2,
            "name": "SỮA YẾN MẠCH OATSIDE ĐẬM ĐÀ 24 X180ml",
            "product_type": "sữa",
            "vendor": "OATSIDE",
            "variants": [{"id": 22, "title": "Lốc 3", "unit": "Lốc 3 Hộp", "price": 30000}],
        }
    )
    assert (oat3["unit"], oat3["net_content_value"], oat3["net_content_unit"]) == ("pack", "540", "ml")

    # Long Thành & Khoai Lang
    lt = adapter.to_raw_payload(
        {
            "id": 3,
            "name": "Sữa Chua Dẻo Long Thành Túi",
            "product_type": "Đặc sản vùng miền",
            "variants": [{"id": 33, "title": "Default Title", "price": 3700}],
        }
    )
    assert lt["category_code"] == "milk_cream" and lt["brand"] == "Long Thành"

    kl = adapter.to_raw_payload(
        {
            "id": 4,
            "name": "Khoai Lang Tím - Giống Úc",
            "product_type": "TRÁI CÂY VIỆT",
            "variants": [{"id": 44, "title": "Default Title", "unit": "Kg", "price": 149000}],
        }
    )
    assert kl["category_code"] == "fresh_vegetable" and kl["unit"] == "kg"


def test_sunrisefruits_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
