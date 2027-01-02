from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.namanmarket_adapter import NamAnMarketAdapter, is_namanmarket_non_fnb
from fnb_supplier_api.connectors.namanmarket_client import NamAnMarketClient
from fnb_supplier_api.scripts.refresh_namanmarket import main as refresh_main


def test_namanmarket_adapter_rules() -> None:
    adapter = NamAnMarketAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Vendor is country of origin, NOT brand!
    straw = adapter.to_raw_payload({"id": 1, "title": "Dâu Tây Hasfarm (Size 18-22 Trái/Hộp)", "product_type": "Khác", "vendor": "Vietnam", "variants": [{"id": 10, "title": "HOP", "price": "189900"}]})
    assert straw["category_code"] == "fresh_fruit" and straw["brand"] is None and straw["origin_country"] == "VN" and straw["unit"] == "box"

    choc = adapter.to_raw_payload({"id": 2, "title": "Sô-Cô-La Specially For You Ritter Sport 126,4G (Hp)", "product_type": "Khác", "vendor": "Germany", "variants": [{"id": 20, "title": "HOP", "price": "234900"}]})
    assert choc["brand"] == "Ritter Sport" and choc["origin_country"] == "DE" and choc["net_content_value"] == "126.4"

    # Variant weight "300G" overrides parent title "5.7kg"
    beef = adapter.to_raw_payload({"id": 3, "title": "Thăn ngoại bò Úc tươi MB4+ Portoro 5.7kg", "product_type": "Khác", "vendor": "Australia", "variants": [{"id": 30, "title": "300G", "price": "539970"}]})
    assert beef["category_code"] == "fresh_meat" and beef["origin_country"] == "AU" and beef["net_content_value"] == "300" and beef["net_content_unit"] == "g"

    assert is_namanmarket_non_fnb("Bàn chải đánh răng Colgate", "Bàn chải đánh răng") is True
    assert is_namanmarket_non_fnb("Mouthwash Whitening President 250Ml", "Khác") is True
    assert is_namanmarket_non_fnb("Bơ Dưỡng Thể Vitamin C Tree Hut 240G", "Khác") is True
    assert is_namanmarket_non_fnb("Zipper Bag Eufood Size L 20Pcs", "Khác") is True
    assert is_namanmarket_non_fnb("Kitchen Towels Kirkland 160Sheets", "Khác") is True
    assert is_namanmarket_non_fnb("Anchor Band Anyband 8Pcs/Tray", "Khác") is True
    assert is_namanmarket_non_fnb("Giỏ Mây Lót Vải Tam Long 32X23X16", "Khác") is True
    assert is_namanmarket_non_fnb("Plastic Bags Nam An", "Khác") is True
    # Rescue palm flower nectar drink (NOT perfume!)
    assert is_namanmarket_non_fnb("Nước Hoa Thốt Nốt Tươi Palmania 230Ml", "Khác") is False
    nectar = adapter.to_raw_payload({"id": 4, "title": "Nước Hoa Thốt Nốt Tươi Palmania 230Ml", "product_type": "Khác", "vendor": "Palmania", "variants": [{"id": 40, "title": "LON", "price": "30900"}]})
    assert nectar["category_code"] == "beverage_rtd" and nectar["unit"] == "can"

    # Dairy butter must go to butter_cheese with Président brand (not fresh_fruit!)
    butter = adapter.to_raw_payload({"id": 5, "title": "Bơ Nhạt President 250G", "product_type": "Khác", "vendor": "France", "variants": [{"id": 50, "title": "Hộp", "price": "208900"}]})
    assert butter["category_code"] == "butter_cheese" and butter["brand"] == "Président" and butter["origin_country"] == "FR"

    # Avocado stays fresh_fruit
    avo = adapter.to_raw_payload({"id": 6, "title": "Bơ 034 500G", "product_type": "Khác", "vendor": "Vietnam", "variants": [{"id": 60, "title": "Pack", "price": "59000"}]})
    assert avo["category_code"] == "fresh_fruit" and avo["is_packaged"] is False

    # Reversed multipacks, unspaced rtc, and ERP case suffix
    m1 = adapter.to_raw_payload({"id": 7, "title": "Sữa Chua Dâu Tây Meiji 90Gx4", "product_type": "Khác", "vendor": "Thailand", "variants": [{"id": 70, "title": "Lốc", "price": "56900"}]})
    assert m1["net_content_value"] == "360" and m1["net_content_unit"] == "g" and m1["category_code"] == "milk_cream"
    m2 = adapter.to_raw_payload({"id": 8, "title": "Bơ Nhạt Anchor 7Gx10", "product_type": "Khác", "vendor": "New Zealand", "variants": [{"id": 80, "title": "Vỉ", "price": "61900"}]})
    assert m2["net_content_value"] == "70" and m2["net_content_unit"] == "g" and m2["category_code"] == "butter_cheese" and m2["brand"] == "Anchor"
    m3 = adapter.to_raw_payload({"id": 9, "title": "Tương Cà Chua Heinz 120gx24", "product_type": "Khác", "vendor": "Thailand", "variants": [{"id": 90, "title": "Gói", "price": "18900"}]})
    assert m3["net_content_value"] == "120" and m3["net_content_unit"] == "g"
    rtc = adapter.to_raw_payload({"id": 10, "title": "Hỗn Hợp Bông Cải, Cà Rốt Sơ Chế Hasfarm Greens 200Grtc", "product_type": "Khác", "vendor": "Vietnam", "variants": [{"id": 100, "title": "HOP", "price": "67900"}]})
    assert rtc["category_code"] == "other_packaged" and rtc["net_content_value"] == "200" and rtc["net_content_unit"] == "g"
    # Cherry tomato, dried oregano, snow mushroom, English unit titles
    ct = adapter.to_raw_payload({"id": 11, "title": "Cherry Tomato 250G", "product_type": "Khác", "vendor": "Vietnam", "variants": [{"id": 110, "title": "Box", "price": "35000"}]})
    assert ct["category_code"] == "fresh_vegetable" and ct["unit"] == "box"
    ore = adapter.to_raw_payload({"id": 12, "title": "Lá Kinh Giới Atlas Garden 15G", "product_type": "Khác", "vendor": "Germany", "variants": [{"id": 120, "title": "Hũ", "price": "45900"}]})
    assert ore["category_code"] == "spice_dry" and ore["unit"] == "jar"
    snow = adapter.to_raw_payload({"id": 13, "title": "Nấm Tuyết Phú Gia 40G", "product_type": "Khác", "vendor": "Vietnam", "variants": [{"id": 130, "title": "KHAY", "price": "39900"}]})
    assert snow["category_code"] == "dried_legume_nut" and snow["unit"] == "tray"
    # Unmapped country variants
    ge = adapter.to_raw_payload({"id": 14, "title": "Org Pure Cornelian Cherry Juice Georgia'S Natural 200Ml", "product_type": "Khác", "vendor": "Geogria", "variants": [{"id": 140, "title": "Bottle", "price": "99000"}]})
    assert ge["origin_country"] == "GE" and ge["unit"] == "bottle" and ge["category_code"] == "beverage_rtd"
    # R5 regressions: rescue sponge cake & coconut oil Cocovie; pecan/hồ đào & cà chua cắt nhỏ out of fresh_*
    assert is_namanmarket_non_fnb("Traditional French Sponge Cakes Mini Madeleines St Michel 175G", "Khác") is False
    assert is_namanmarket_non_fnb("Extra Virgin Coconut Oil Cocovie 450Ml", "Khác") is False
    assert is_namanmarket_non_fnb("Scrub Daddy Sponge", "Khác") is True
    assert is_namanmarket_non_fnb("Sáp Khử Mùi Odes", "Khác") is True
    assert is_namanmarket_non_fnb("Pin AA Energizer", "Khác") is True
    pecan = adapter.to_raw_payload({"id": 15, "title": "Hạt Hồ Đào Pete 100G", "product_type": "Khác", "vendor": "USA", "variants": [{"id": 150, "title": "Túi", "price": "120000"}]})
    assert pecan["category_code"] == "dried_legume_nut"
    pomi = adapter.to_raw_payload({"id": 16, "title": "Cà Chua Cắt Nhỏ Pomi 500G", "product_type": "Khác", "vendor": "Italy", "variants": [{"id": 160, "title": "Box", "price": "65000"}]})
    assert pomi["category_code"] == "pickled_preserved"


def test_namanmarket_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with NamAnMarketClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=5)
    assert total == 1 and len(items) == 1


def test_namanmarket_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
