from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.thegioitraicay_adapter import TheGioiTraiCayAdapter
from fnb_supplier_api.connectors.thegioitraicay_client import TheGioiTraiCayClient
from fnb_supplier_api.scripts.refresh_thegioitraicay import main as refresh_main


def test_thegioitraicay_adapter_vat_origin_cats() -> None:
    adapter = TheGioiTraiCayAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    basket = adapter.to_raw_payload(
        {
            "id": 1031909686,
            "title": "Giỏ trái cây tặng Bác sỹ BS15 - giỏ",
            "product_type": "Giỏ quà và Set quà",
            "vendor": "Khác",
            "handle": "gio-bs15",
            "body_html": "<p>giá trên website đã bao gồm VAT tuy nhiên có thể thay đổi</p>",
            "variants": [{"id": 1, "title": "Default Title", "price": "1200000"}],
        }
    )
    assert basket["source"]["price_includes_vat"] is True
    assert basket["origin_country"] is None
    assert basket["category_code"] == "fresh_fruit"

    juice = adapter.to_raw_payload(
        {
            "id": 1028473256,
            "title": "Nước ép lựu nguyên chất Melagrana - lọ 250ml",
            "product_type": "Kem và Bánh nhập khẩu",
            "vendor": "Khác",
            "variants": [{"id": 2, "title": "Default Title", "price": "0"}],
        }
    )
    assert juice["category_code"] == "beverage_rtd" and juice["brand"] == "Melagrana"
    assert juice["unit"] == "bottle" and juice["net_content_value"] == "250" and juice["source"]["raw_price"] is None


def test_thegioitraicay_r2_accuracy_guards() -> None:
    adapter = TheGioiTraiCayAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    # VAT=False override vs site-wide VAT=True default
    ex = adapter.to_raw_payload({
        "id": 100,
        "title": "Dâu tây hộp tim",
        "product_type": "Trái cây nhập khẩu",
        "body_html": "Giá trên chưa bao gồm hộp tim và VAT.",
        "variants": [{"id": 101, "title": "Default Title", "price": "250000"}],
    })
    assert ex["source"]["price_includes_vat"] is False

    # Trái Cây Việt Nam must never pick up US/AU cultivar words
    d = adapter.to_raw_payload({
        "id": 102,
        "title": "Dưa Tết Hắc mỹ nhân - kg",
        "product_type": "Trái Cây Việt Nam",
        "variants": [{"id": 103, "title": "Default Title", "price": "120000"}],
    })
    assert d["origin_country"] == "VN"

    # Dried fruit & Sala brand
    sala = adapter.to_raw_payload({
        "id": 104,
        "title": "Tàu hủ Singapore - phần 5 hủ",
        "product_type": "Kem và Bánh nhập khẩu",
        "body_html": "Tàu hủ Singapore thương hiệu Sala",
        "variants": [{"id": 105, "title": "Default Title", "price": "150000"}],
    })
    assert sala["category_code"] == "other_packaged" and sala["brand"] == "Sala"

    dr = adapter.to_raw_payload({
        "id": 106,
        "title": "Chà là sấy dẻo nguyên cành Tunnisia - hộp 500gr",
        "product_type": "Trái cây nhập khẩu",
        "variants": [{"id": 107, "title": "Default Title", "price": "250000"}],
    })
    assert dr["category_code"] == "other_packaged" and dr["is_packaged"] is True and dr["origin_country"] == "TN"

    # Size per fruit, bịch 1kg, chùm, combo weight sum
    sz = adapter.to_raw_payload({
        "id": 108,
        "title": "Dưa lưới - kg",
        "product_type": "Trái Cây Việt Nam",
        "variants": [{"id": 109, "title": "Size từ 500gr/quả", "price": "100000"}],
    })
    assert sz["unit"] == "kg" and sz["net_content_value"] == "1"

    bi = adapter.to_raw_payload({
        "id": 110,
        "title": "Mít sấy - kg",
        "product_type": "Trái Cây Việt Nam",
        "variants": [{"id": 111, "title": "Bịch 1kg", "price": "180000"}],
    })
    assert bi["unit"] == "pack" and bi["net_content_value"] == "1"

    ch = adapter.to_raw_payload({
        "id": 112,
        "title": "Nho xanh - kg",
        "product_type": "Trái cây nhập khẩu",
        "variants": [{"id": 113, "title": "chùm", "price": "200000"}],
    })
    assert ch["unit"] == "pcs" and ch["net_content_value"] is None

    cb = adapter.to_raw_payload({
        "id": 114,
        "title": "Combo 1kg Hồng giòn Fuju 1 chùm Nho Mẫu đơn 900gr - phần",
        "product_type": "Combo siêu tiết kiệm",
        "variants": [{"id": 115, "title": "Default Title", "price": "699000"}],
    })
    assert cb["unit"] == "pack" and cb["net_content_value"] == "1.9" and cb["net_content_unit"] == "kg"

    # R3: nội địa Trung, holiday VN strip, candied tamarind
    cn = adapter.to_raw_payload({
        "id": 116,
        "title": "Lựu Tứ Xuyên Nội địa Trung - kg",
        "product_type": "Trái cây Thái lan",
        "variants": [{"id": 117, "title": "Default Title", "price": "120000"}],
    })
    assert cn["origin_country"] == "CN"

    hol = adapter.to_raw_payload({
        "id": 118,
        "title": "Hộp quà tặng Ngày phụ nữ Việt nam 20/10 - hộp",
        "product_type": "Giỏ quà và Set quà",
        "variants": [{"id": 119, "title": "Default Title", "price": "800000"}],
    })
    assert hol["origin_country"] is None

    hn = adapter.to_raw_payload({
        "id": 120,
        "title": "Hộp quà Nho xanh Mỹ hình tim mừng ngày Nhà Giáo Việt Nam 20/11",
        "product_type": "Giỏ quà và Set quà",
        "variants": [{"id": 121, "title": "Default Title", "price": "800000"}],
    })
    assert hn["origin_country"] == "US"

    me = adapter.to_raw_payload({
        "id": 122,
        "title": "Me ngào đường Thái Lan - hộp",
        "product_type": "Trái cây Thái lan",
        "variants": [{"id": 123, "title": "hộp 500gr", "price": "120000"}],
    })
    assert me["category_code"] == "other_packaged" and me["is_packaged"] is True


def test_thegioitraicay_client_fixed_limit_pagination() -> None:
    seen_limits: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_limits.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, content=json.dumps({"products": [{"id": 1}, {"id": 2}]}))
        return httpx.Response(200, content=json.dumps({"products": []}))

    with TheGioiTraiCayClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 2 and len(items) == 2 and all(x == "50" for x in seen_limits)


def test_thegioitraicay_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
