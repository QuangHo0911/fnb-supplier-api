from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.traicayxanh_adapter import TraiCayXanhAdapter
from fnb_supplier_api.connectors.traicayxanh_client import TraiCayXanhClient
from fnb_supplier_api.scripts.refresh_traicayxanh import main as refresh_main


def test_traicayxanh_adapter_cats_units() -> None:
    adapter = TraiCayXanhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 8354,
            "name": "Giỏ trái cây tặng nhân viên công ty",
            "permalink": "https://traicayxanh.vn/gio/",
            "categories": [{"name": "GIỎ TRÁI CÂY"}],
            "prices": {"price": "2000000", "currency_minor_unit": 0},
        }
    )
    assert pl["source"]["source_sku"] == "TCX-8354"
    assert pl["category_code"] == "fresh_fruit" and pl["unit"] == "pcs"

    nut = adapter.to_raw_payload(
        {
            "id": 1001,
            "name": "Hạt hạnh nhân rang bơ 250g",
            "permalink": "https://traicayxanh.vn/hanh-nhan/",
            "categories": [{"name": "HẠT DINH DƯỠNG & TRÁI CÂY SẤY"}],
            "prices": {"price": "150000", "currency_minor_unit": 0},
        }
    )
    assert nut["category_code"] == "dried_legume_nut" and nut["is_packaged"] is True and nut["net_content_value"] == "250"


def test_traicayxanh_r2_accuracy_guards() -> None:
    adapter = TraiCayXanhAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    # Fresh cultivars must not trigger beverage/bakery traps
    for pid, name in [(3597, "Lê sữa Hàn Quốc (1Kg)"), (3591, "Nho Kẹo Candy Snaps (454G/Hộp)"), (4591, "Hồng giòn Socola (1Kg)")]:
        p = adapter.to_raw_payload({"id": pid, "name": name, "categories": [], "prices": {"price": "150000", "currency_minor_unit": 0}})
        assert p["category_code"] == "fresh_fruit" and p["is_packaged"] is False

    # Packaged Tết hamper -> other_packaged, is_packaged=True, unbranded
    h = adapter.to_raw_payload({
        "id": 8353,
        "name": "Giỏ quà Tân Xuân – Phúc Lộc An Khang",
        "categories": [{"name": "GIỎ QUÀ TẾT 2027"}],
        "description": "Rượu Chivas Regal 12, bánh kẹo nhập khẩu",
        "prices": {"price": "2500000", "currency_minor_unit": 0},
    })
    assert h["category_code"] == "other_packaged" and h["is_packaged"] is True and h["brand"] is None

    # Raisins with "không hạt" -> other_packaged + Sunview Raisins
    r = adapter.to_raw_payload({
        "id": 1284,
        "name": "Nho Khô Mỹ Không Hạt Sunview Raisins – 425g",
        "categories": [{"name": "HẠT DINH DƯỠNG & TRÁI CÂY SẤY"}],
        "short_description": "Xuất xứ: Mỹ",
        "prices": {"price": "140000", "currency_minor_unit": 0},
    })
    assert r["category_code"] == "other_packaged" and r["brand"] == "Sunview Raisins" and r["origin_country"] == "US"

    # Quinoa -> rice_grain + Kirkland Signature
    q = adapter.to_raw_payload({
        "id": 1334,
        "name": "Hạt Diêm Mạch Kirkland Signature Organic Quinoa 453gram",
        "categories": [{"name": "HẠT DINH DƯỠNG & TRÁI CÂY SẤY"}],
        "prices": {"price": "350000", "currency_minor_unit": 0},
    })
    assert q["category_code"] == "rice_grain" and q["brand"] == "Kirkland Signature"

    # Multi-pack ml, short_desc weight, and newly added origins
    m = adapter.to_raw_payload({
        "id": 3782,
        "name": "Nước hồng sâm đông trùng Gold hộp vàng 70ml x 30 gói",
        "description": "thương hiệu Samsung Biopharm Hàn Quốc",
        "categories": [{"name": "ĐỒ UỐNG NHẬP KHẨU"}],
        "prices": {"price": "650000", "currency_minor_unit": 0},
    })
    assert m["unit"] == "box" and m["net_content_value"] == "2100" and m["net_content_unit"] == "ml" and m["brand"] == "Samsung Biopharm"

    d = adapter.to_raw_payload({
        "id": 3939,
        "name": "Dâu Tây Úc",
        "short_description": "Trọng lượng 250g/hộp",
        "categories": [],
        "prices": {"price": "200000", "currency_minor_unit": 0},
    })
    assert d["unit"] == "box" and d["net_content_value"] == "250" and d["net_content_unit"] == "g" and d["origin_country"] == "AU"

    pe = adapter.to_raw_payload({
        "id": 1215,
        "name": "Lựu Peru (1Kg)",
        "short_description": "Xuất xứ: Peru",
        "categories": [],
        "prices": {"price": "190000", "currency_minor_unit": 0},
    })
    assert pe["origin_country"] == "PE"

    cv = adapter.to_raw_payload({
        "id": 5077,
        "name": "Dưa lưới giống Nhật (1Kg)",
        "categories": [],
        "prices": {"price": "95000", "currency_minor_unit": 0},
    })
    assert cv["origin_country"] is None

    # Coca-Cola & can unit & honey-citron jar
    cc = adapter.to_raw_payload({
        "id": 3803,
        "name": "Coca Nhật Bản 330ml",
        "short_description": "Thành phần: Cocacola",
        "categories": [{"name": "ĐỒ UỐNG NHẬP KHẨU"}],
        "prices": {"price": "37000", "currency_minor_unit": 0},
    })
    assert cc["brand"] == "Coca-Cola" and cc["unit"] == "can" and cc["net_content_value"] == "330"

    hc = adapter.to_raw_payload({
        "id": 3770,
        "name": "Chanh Mật Ong Hàn Quốc – Hủ 1Kg",
        "short_description": "Xuất xứ: Korea",
        "categories": [{"name": "ĐỒ UỐNG NHẬP KHẨU"}],
        "prices": {"price": "165000", "currency_minor_unit": 0},
    })
    assert hc["category_code"] == "syrup_puree" and hc["unit"] == "jar" and hc["origin_country"] == "KR"

    # R3: non-Tet wine/cake baskets caught; pure fresh-fruit basket w/ SEO prose kept fresh_fruit
    w = adapter.to_raw_payload({
        "id": 7405,
        "name": "Giỏ Hoa Quả Dạm Ngõ, Tráp Dạm Ngõ",
        "short_description": "Trái cây, Rượu vang nhập khẩu sang trọng",
        "categories": [{"name": "GIỎ TRÁI CÂY"}],
        "prices": {"price": "1200000", "currency_minor_unit": 0},
    })
    assert w["category_code"] == "other_packaged" and w["is_packaged"] is True

    fb = adapter.to_raw_payload({
        "id": 1738,
        "name": "Giỏ Trái Cây Sang Trọng",
        "short_description": "Giỏ trái cây giao hàng 2H",
        "description": "tốt hơn như bánh kẹo hay rượu bia",
        "categories": [{"name": "GIỎ TRÁI CÂY"}, {"name": "GIỎ QUÀ TẾT 2027"}],
        "prices": {"price": "900000", "currency_minor_unit": 0},
    })
    assert fb["category_code"] == "fresh_fruit" and fb["is_packaged"] is False

    dj = adapter.to_raw_payload({
        "id": 3745,
        "name": "Nước Hồng Sâm Củ (Lốc 10 Chai)",
        "short_description": "Quy cách: 120ml/ chai, hộp 10 chai. Nhà sản xuất: Dajung Co., LTD – Hàn Quốc",
        "categories": [{"name": "ĐỒ UỐNG NHẬP KHẨU"}],
        "prices": {"price": "260000", "currency_minor_unit": 0},
    })
    assert dj["unit"] == "pack" and dj["net_content_value"] == "1200" and dj["net_content_unit"] == "ml" and dj["origin_country"] == "KR"


def test_traicayxanh_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Giỏ", "prices": {"price": "500000"}}]))

    with TraiCayXanhClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_traicayxanh_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
