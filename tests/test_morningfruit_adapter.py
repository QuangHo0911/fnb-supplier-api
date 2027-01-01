from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.morningfruit_adapter import MorningFruitAdapter, is_morningfruit_non_fnb
from fnb_supplier_api.connectors.morningfruit_client import MorningFruitClient
from fnb_supplier_api.scripts.refresh_morningfruit import main as refresh_main


def test_morningfruit_adapter_vat_origin_packaging() -> None:
    adapter = MorningFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_morningfruit_non_fnb("Đế tròn thấp 38cm", "Bao bì") is True
    assert is_morningfruit_non_fnb("Bưởi Tài Lộc thỏi vàng", "Bao bì") is False

    pl = adapter.to_raw_payload(
        {
            "id": 1001,
            "title": "Việt quất Úc OZBLU Jumbo 200GR",
            "handle": "viet-quat-ozblu",
            "product_type": "Trái cây nhập khẩu",
            "body_html": "<p>Xuất xứ: Australia Tiêu Chuẩn Chất Lượng: Nhập khẩu</p><p>*Giá chưa bao gồm VAT và phí vận chuyển</p>",
            "variants": [{"id": 2001, "title": "Default Title", "price": "195000"}],
        }
    )
    assert pl["source"]["source_sku"] == "MF-2001"
    assert pl["source"]["price_includes_vat"] is False
    assert pl["origin_country"] == "AU"
    assert (pl["unit"], pl["net_content_value"], pl["net_content_unit"]) == ("pack", "200", "g")

    dry = adapter.to_raw_payload(
        {
            "id": 1002,
            "title": "Dừa Sấy Giòn Nonglamfood 45G",
            "handle": "dua-say",
            "product_type": "Trái cây sấy khô",
            "body_html": "",
            "variants": [{"id": 2002, "title": "Default Title", "price": "35000"}],
        }
    )
    assert dry["category_code"] == "other_packaged" and dry["brand"] == "Nonglamfood" and dry["source"]["price_includes_vat"] is None

    rng = adapter.to_raw_payload(
        {
            "id": 1003,
            "title": "Set hộp quà nho mẫu đơn (Size 800GR-1KG)",
            "handle": "set-nho",
            "product_type": "Trái cây nhập khẩu",
            "body_html": "",
            "variants": [{"id": 2003, "title": "Default Title", "price": "775000"}],
        }
    )
    assert rng["unit"] == "box" and rng["net_content_value"] is None


def test_morningfruit_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "title": "Xoài", "variants": [{"id": 11, "title": "1kg", "price": "90000"}]}]}))

    with MorningFruitClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_morningfruit_r2_vat_origin_grapes_brands() -> None:
    adapter = MorningFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Missed "Giá tiền chưa bao gồm phí VAT"
    v2 = adapter.to_raw_payload(
        {
            "id": 2001,
            "title": "Túi quà nhỏ Dâu Tây Noel TM028",
            "handle": "tui-qua",
            "product_type": "Quà tặng trái cây",
            "body_html": "<p>*Giá tiền chưa bao gồm phí VAT và phí vận chuyển</p>",
            "variants": [{"id": 3001, "title": "Default Title", "price": "350000"}],
        }
    )
    assert v2["source"]["price_includes_vat"] is False

    # Vietnamese commune "Cẩm Mỹ, Đồng Nai" -> VN (never US!)
    sr = adapter.to_raw_payload(
        {
            "id": 2002,
            "title": "Sầu riêng Lão Nông",
            "handle": "sau-rieng",
            "product_type": "Nội địa",
            "body_html": "<p>Xuất Xứ: huyện Cẩm Mỹ, tỉnh Đồng Nai. Hướng dẫn bảo quản...</p>",
            "variants": [{"id": 3002, "title": "1KG", "price": "195000"}],
        }
    )
    assert sr["origin_country"] == "VN"

    # NZ Kiwi with prose mentioning Ý/Nhật/Pháp later
    kw = adapter.to_raw_payload(
        {
            "id": 2003,
            "title": "Kiwi vàng New Zealand",
            "handle": "kiwi",
            "product_type": "Trái cây nhập khẩu",
            "body_html": "<p>Xuất Xứ: Thành phố Mount Maunganui, New Zealand. Tiêu chuẩn: Nhập khẩu. Trồng ở các quốc gia như Ý, Nhật, Pháp.</p>",
            "variants": [{"id": 3003, "title": "500GR", "price": "140000"}],
        }
    )
    assert kw["origin_country"] == "NZ"

    # Nho kẹo fresh grape stays fresh_fruit
    nk = adapter.to_raw_payload(
        {
            "id": 2004,
            "title": "Nho kẹo Candy Crunch Úc",
            "handle": "nho-keo",
            "product_type": "Trái cây nhập khẩu",
            "body_html": "",
            "variants": [{"id": 3004, "title": "500GR", "price": "190000"}],
        }
    )
    assert nk["category_code"] == "fresh_fruit" and nk["is_packaged"] is False

    # Packaged tea & canonical Nonglamfood & (KG) unit
    tea = adapter.to_raw_payload(
        {
            "id": 2005,
            "title": "Hộp Trà Lài Tết Langfarm (Hộp 100G)",
            "handle": "tra-lai",
            "product_type": "Sản phẩm Tết",
            "body_html": "",
            "variants": [{"id": 3005, "title": "Default Title", "price": "99000"}],
        }
    )
    assert tea["category_code"] == "coffee_tea" and tea["brand"] == "Langfarm"

    nlf = adapter.to_raw_payload(
        {
            "id": 2006,
            "title": "Vỏ Bưởi Chanh Dây sấy dẻo 45g Nông Lâm Food",
            "handle": "vo-buoi",
            "product_type": "Trái cây sấy khô",
            "body_html": "",
            "variants": [{"id": 3006, "title": "Default Title", "price": "39000"}],
        }
    )
    assert nlf["brand"] == "Nonglamfood"

    amb = adapter.to_raw_payload(
        {
            "id": 2007,
            "title": "Táo Ambrosia Canada (KG)",
            "handle": "tao",
            "product_type": "Trái cây nhập khẩu",
            "body_html": "",
            "variants": [{"id": 3007, "title": "Size 90", "price": "125000"}],
        }
    )
    assert (amb["unit"], amb["net_content_value"], amb["net_content_unit"]) == ("kg", "1", "kg")


def test_morningfruit_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
