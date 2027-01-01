from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.likefruit_adapter import LikeFruitAdapter, is_likefruit_non_fnb
from fnb_supplier_api.connectors.likefruit_client import LikeFruitClient
from fnb_supplier_api.scripts.refresh_likefruit import main as refresh_main


def test_likefruit_adapter_and_discard() -> None:
    adapter = LikeFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 100,
        "name": "Táo Envy New Zealand",
        "product_type": "TRÁI CÂY",
        "variants": [{"id": 10, "title": "1kg", "price": 150000.0}],
    })
    assert pl["category_code"] == "fresh_fruit" and pl["origin_country"] == "NZ" and pl["unit"] == "kg"
    assert is_likefruit_non_fnb("Ruy băng gói quà", "TRANG TRÍ") is True
    assert is_likefruit_non_fnb("Mẫu quà tặng trái cây (Hotline : 0799.577.866)", "TRÁI CÂY") is True
    assert is_likefruit_non_fnb("KẸO CHOCOLATE - HONGA NƠ - XANH", "BÁNH KẸO") is False
    assert is_likefruit_non_fnb("Cây Đào Tươi Trưng Tết", "TRÁI CÂY") is True


def test_likefruit_r2_accuracy_guards() -> None:
    adapter = LikeFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    # Fresh fruit traps
    vt = adapter.to_raw_payload({"id": 1, "name": "Vải Trứng Phù Cừ – Hạt Nhỏ", "product_type": "TRÁI CÂY", "variants": [{"id": 1, "title": "Default Title", "price": 120000}]})
    assert vt["category_code"] == "fresh_fruit" and vt["origin_country"] == "VN"

    hs = adapter.to_raw_payload({"id": 2, "name": "Hồng socola Haoshi", "product_type": "TRÁI CÂY", "variants": [{"id": 2, "title": "Default Title", "price": 180000}]})
    assert hs["category_code"] == "fresh_fruit" and hs["is_packaged"] is False

    # Yunnan origin (not Thailand!)
    yn = adapter.to_raw_payload({"id": 3, "name": "Quýt thái Vân Nam", "product_type": "TRÁI CÂY", "variants": [{"id": 3, "title": "Default Title", "price": 90000}]})
    assert yn["origin_country"] == "CN"

    # Multi-pack & crate decimal & KG 2 500g
    ch = adapter.to_raw_payload({"id": 4, "name": "[Lốc 6 lon] Nước Sương Sáo Thạch Đen Chabaa Lon 230ml", "product_type": "", "variants": [{"id": 4, "title": "Default Title", "price": 125000}]})
    assert ch["category_code"] == "beverage_rtd" and ch["brand"] == "Chabaa" and ch["net_content_value"] == "1380"

    dh = adapter.to_raw_payload({"id": 5, "name": "Dâu Hana Mộc Châu 500g", "product_type": "TRÁI CÂY", "variants": [{"id": 5, "title": "KG 2 Mặc định", "price": 590000}]})
    assert dh["unit"] == "kg" and dh["net_content_value"] == "1" and dh["net_content_unit"] == "kg"

    cr = adapter.to_raw_payload({"id": 6, "name": "Táo Envy", "product_type": "TRÁI CÂY", "variants": [{"id": 6, "title": "Thùng 17.5 Mặc định", "price": 2500000}]})
    assert cr["unit"] == "carton" and cr["net_content_value"] == "17.5" and cr["net_content_unit"] == "kg"

    rg = adapter.to_raw_payload({"id": 7, "name": "Set Quà Cherry Cao Cấp 1–2kg", "product_type": "TRÁI CÂY", "variants": [{"id": 7, "title": "Default Title", "price": 1500000}]})
    assert rg["net_content_value"] is None

    # Brand canonical alignment (Sunview Raisins, Knorr)
    sv = adapter.to_raw_payload({"id": 8, "name": "Nho Khô Hỗn Hợp Sunview Raisin 425g", "product_type": "BÁNH KẸO", "variants": [{"id": 8, "title": "Default Title", "price": 165000}]})
    assert sv["brand"] == "Sunview Raisins"

    # R3: thanh trà, khoai lang sấy, packaged carton count vs kg, fresh carton multiplier, combo origin
    tt = adapter.to_raw_payload({"id": 9, "name": "Thanh Trà Thái Lan Vàng Ươm", "product_type": "TRÁI CÂY", "variants": [{"id": 9, "title": "Default Title", "price": 120000}]})
    assert tt["category_code"] == "fresh_fruit" and tt["is_packaged"] is False and tt["origin_country"] == "TH"

    ks = adapter.to_raw_payload({"id": 10, "name": "KHOAI LANG SẤY MẬT ONG", "product_type": "ĐỒ KHÔ", "variants": [{"id": 10, "title": "Default Title", "price": 65000}]})
    assert ks["category_code"] == "other_packaged" and ks["is_packaged"] is True

    ct = adapter.to_raw_payload({"id": 11, "name": "NƯỚC TRÁI CÂY TRẺ EM - COCOMONG", "product_type": "NƯỚC", "variants": [{"id": 11, "title": "THÙNG 24 VỊ ĐÀO", "price": 450000}]})
    assert ct["unit"] == "carton" and ct["net_content_value"] is None

    sv_ct = adapter.to_raw_payload({"id": 12, "name": "Nho Khô Hỗn Hợp Sunview Raisin 425g", "product_type": "BÁNH KẸO", "variants": [{"id": 12, "title": "THÙNG 12 Mặc định", "price": 1800000}]})
    assert sv_ct["unit"] == "carton" and sv_ct["net_content_value"] == "5100" and sv_ct["net_content_unit"] == "g"

    fr_ct = adapter.to_raw_payload({"id": 13, "name": "Quýt Túi Jolie 1kg", "product_type": "TRÁI CÂY", "variants": [{"id": 13, "title": "THÙNG (6 TÚI) 6 Mặc định", "price": 750000}]})
    assert fr_ct["unit"] == "carton" and fr_ct["net_content_value"] == "6" and fr_ct["net_content_unit"] == "kg"

    lb = adapter.to_raw_payload({"id": 14, "name": "BÁNH QUI BƠ LEIBINZ ĐỨC", "product_type": "BÁNH KẸO", "variants": [{"id": 14, "title": "combo 3 gói 3 Mặc định", "price": 150000}]})
    assert lb["origin_country"] == "DE"


def test_likefruit_client_fixed_limit_pagination() -> None:
    seen_limits: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_limits.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, content=json.dumps({"products": [{"id": 1}, {"id": 2}]}))
        return httpx.Response(200, content=json.dumps({"products": []}))

    with LikeFruitClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 2 and len(items) == 2 and all(x == "50" for x in seen_limits)


def test_likefruit_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
