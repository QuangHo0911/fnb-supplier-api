from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.base import (
    is_empty_container_or_machine,
    is_non_fnb_discard,
    resolve_frozen_protein_category,
    resolve_manufacturing_origin_iso2,
)
from fnb_supplier_api.adapters.cloudmart_adapter import CloudMartAdapter
from fnb_supplier_api.adapters.foodlife_adapter import FoodLifeAdapter
from fnb_supplier_api.adapters.hifood_adapter import HiFoodAdapter
from fnb_supplier_api.adapters.kamereo_adapter import KamereoAdapter
from fnb_supplier_api.adapters.topvietfood_adapter import TopVietFoodAdapter
from fnb_supplier_api.adapters.vinbar_adapter import VinbarAdapter
from fnb_supplier_api.db import Base, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.db.models import IngestionQuarantine
from fnb_supplier_api.hard_gates import clean_display_brand
from fnb_supplier_api.scripts._scope_guard import record_non_fnb_discards, split_non_fnb_payloads

NOW = datetime(2026, 12, 30, 3, 0, tzinfo=UTC)


def test_hg_brand_06_aliases_and_corp_dot() -> None:
    assert clean_display_brand("NISSI") == "Nissi"
    assert clean_display_brand("OSTERBERG") == "Osterberg"
    assert clean_display_brand("Lavie") == "La Vie"
    assert clean_display_brand("RedBull") == "Red Bull"
    assert clean_display_brand("KUNHAN") == "Kun Han"
    assert clean_display_brand("SUN UP") == "SunUp"
    assert clean_display_brand("RICH'S") == "Rich's"
    assert clean_display_brand("The Alternative Dairy Co.") == "The Alternative Dairy Co."
    assert clean_display_brand("AMI") == "Ami"
    assert clean_display_brand("OASIS") == "Oasis"
    assert clean_display_brand("IPOS") == "iPOS"
    assert clean_display_brand("WHIP-IT") == "Whip-it"
    assert clean_display_brand("YELANSHAN") == "YeLanShan"
    assert clean_display_brand("HUKOBE") == "Hukobe"
    assert clean_display_brand("GIA THỊNH PHÁT") == "Gia Thịnh Phát"
    assert clean_display_brand("BÁCH PHƯỚC SANG") == "Bách Phước Sang"
    assert clean_display_brand("HIỆP LONG") == "Hiệp Long"


def test_hg_cat_01_bulk_leakage_guards() -> None:
    assert resolve_frozen_protein_category("frozen_meat", "Mozzarella Ý", None) == "butter_cheese"
    assert resolve_frozen_protein_category("frozen_seafood", "PHI LÊ CÁ CHAY 240 G", None) == "frozen_prepared_food"
    assert resolve_frozen_protein_category("frozen_seafood", "Thanh Cua- Thanh Surimi", None) == "processed_seafood"
    assert resolve_frozen_protein_category("frozen_seafood", "Cá hồi Na Uy Fillet tươi", None) == "fresh_seafood"
    assert resolve_frozen_protein_category("frozen_seafood", "Cá hồi xông khói", None) == "processed_seafood"
    assert resolve_frozen_protein_category("frozen_meat", "Xúc xích phô mai", None) == "frozen_meat_bulk"
    assert resolve_frozen_protein_category("frozen_meat", "Sườn cừu New Zealand", None) == "frozen_meat_bulk"
    assert resolve_frozen_protein_category("frozen_meat", "Ba chỉ heo Miratorg", "Miratorg") == "frozen_meat"


def test_hg_origin_01_manufacturing_country_first() -> None:
    assert resolve_manufacturing_origin_iso2("Nhãn hiệu trà Anh Quốc, đóng gói tại U.A.E") == "AE"
    assert resolve_manufacturing_origin_iso2("Pháp – đóng chai tại Malaysia") == "MY"
    assert resolve_manufacturing_origin_iso2("Eurodeli , Đài Loan.") == "TW"
    assert resolve_manufacturing_origin_iso2("Mỹ – Brazil") is None


def test_hg_scope_01_and_empty_containers() -> None:
    assert is_non_fnb_discard("Voucher Giảm 10% khi mua 01 sữa dừa Youcoco – Cái", "Khác")
    assert is_non_fnb_discard("Combo sản phẩm decor chụp ảnh trên đá cẩm thạch")
    assert is_non_fnb_discard("SET 5 QUE CẮM TRANG TRÍ BÁNH KEM — Ngôi sao")
    assert is_non_fnb_discard("NẾN SỐ CẮM BÁNH KEM")
    assert is_non_fnb_discard("SÁCH 3 - SÁCH CAFE PHA PHIN")
    assert not is_non_fnb_discard("Gas Soda ISI (new) 10 Viên", "Gas Các Loại")
    assert not is_non_fnb_discard("LOA THÔNG BÁO CHUYỂN KHOẢN - THƯƠNG HIỆU IPOS")
    assert is_empty_container_or_machine("Hộp nhựa Duy Tân 1.5L – Cái")
    assert is_empty_container_or_machine("LON NHỰA UNIBAR NẮP XÉ 700ML (100 CÁI / THÙNG)")


def test_foodlife_regressions_pkg1() -> None:
    ad = FoodLifeAdapter(fetched_at=NOW)
    p_anch = ad.to_raw_payload({"id": 1, "name": "Phi lê cá cơm ngâm dầu Casa Rinaldi 720g (Ý)", "sku": "CASA-1", "permalink": "https://foodlife.com.vn/p1/", "prices": {"price": "876000"}, "short_description": "Thương hiệu: Casa Rinaldi<br>Giá: 876.000đ/hũ 720g (chưa bao gồm VAT 10%)", "categories": [{"name": "CÁ"}, {"name": "HẢI SẢN"}]})
    assert p_anch["category_code"] == "processed_seafood"

    p_milk = ad.to_raw_payload({"id": 2, "name": "Anchor UHT Fresh Milk (12x1L)", "sku": "", "permalink": "https://foodlife.com.vn/p2/", "prices": {"price": "47520"}, "short_description": "", "categories": [{"name": "ANCHOR"}]})
    assert p_milk["category_code"] == "milk_cream" and p_milk["brand"] == "Anchor" and p_milk["unit"] == "carton"

    p_ches = ad.to_raw_payload({"id": 3, "name": "Chesdale Hi Calcium Cheddar Cheese (24x250g)", "sku": "", "permalink": "https://foodlife.com.vn/p3/", "prices": {"price": "100000"}, "short_description": "", "categories": [{"name": "ANCHOR"}]})
    assert p_ches["brand"] == "Chesdale"

    p_shrimp = ad.to_raw_payload({"id": 4, "name": "Tôm thẻ sushi 4L (VM Sushi) 20con/khay", "sku": "", "permalink": "https://foodlife.com.vn/p4/", "prices": {"price": "118800"}, "short_description": "", "categories": [{"name": "TÔM THẺ"}]})
    assert p_shrimp["net_content_value"] is None and p_shrimp["net_content_unit"] is None

    p_bone = ad.to_raw_payload({"id": 5, "name": "Xương ống bò (Canada) — Beef Bone", "sku": "", "permalink": "https://foodlife.com.vn/p5/", "prices": {"price": "50000"}, "short_description": "Xương ống bò nhập khẩu từ Canada", "categories": [{"name": "THỊT BÒ ÚC"}]})
    assert p_bone["origin_country"] == "CA"

    p_rng = ad.to_raw_payload({"id": 6, "name": "Cá Cam 700gr-1.5kg", "sku": "", "permalink": "https://foodlife.com.vn/p6/", "prices": {"price": "90000"}, "short_description": "", "categories": [{"name": "CÁ"}]})
    assert p_rng["net_content_value"] is None

    p_sauce = ad.to_raw_payload({"id": 7, "name": "Panzani Sốt Thịt Cà Chua Extra Bolognese 425g", "sku": "", "permalink": "https://foodlife.com.vn/p7/", "prices": {"price": "80000"}, "short_description": "", "categories": [{"name": "MỲ Ý"}, {"name": "SỐT"}]})
    assert p_sauce["category_code"] == "sauce_condiment"


def test_cloudmart_regressions_pkg1() -> None:
    ad = CloudMartAdapter(region_code="DAD", fetched_at=NOW)
    p_savo = ad.to_raw_payload({"id": 3731, "name": "Trà SAVO hương Xoài (25 gói x 2g) – Hộp", "permalink": "https://cloudmart.vn/san-pham/tra-savo-goi", "prices": {"price": "35000"}, "categories": [{"name": "Trà Các Loại"}]})
    assert p_savo["unit"] == "box" and p_savo["net_content_value"] == 50.0 and p_savo["net_content_unit"] == "g"

    p_sing = ad.to_raw_payload({"id": 3617, "name": "Trà Gừng Xanh SING VIỆT (20 gói/hộp) – Hop", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "50000"}, "categories": [{"name": "Trà Các Loại"}]})
    assert p_sing["net_content_value"] is None

    p_aqua = ad.to_raw_payload({"id": 4778, "name": "Nước suối Aquafina ( 24 chai)", "permalink": "https://cloudmart.vn/san-pham/nuoc-suoi-aquafina-24-chai", "prices": {"price": "92000"}, "categories": []})
    assert p_aqua["unit"] == "carton" and p_aqua["net_content_value"] is None

    p_rb = ad.to_raw_payload({"id": 4378, "name": "Nước uống tăng lực Redbull (Việt) 250ml*24lon", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "230000"}, "categories": []})
    assert p_rb["unit"] == "carton" and p_rb["net_content_value"] == 6000.0 and p_rb["net_content_unit"] == "ml"

    p_dil = ad.to_raw_payload({"id": 4213, "name": "Trà Dilmah Peach (Đào) 30g* 20 túi – Hộp", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "50000"}, "categories": [{"name": "Trà Các Loại"}]})
    assert p_dil["net_content_value"] == 30.0 and p_dil["net_content_unit"] == "g"

    p_slug = ad.to_raw_payload({"id": 17027, "name": "Kem tươi/whipping Avonmore 1L", "permalink": "https://cloudmart.vn/san-pham/kem-tuoi-whipping-avonmore-1l-hop", "prices": {"price": "110000"}, "categories": [{"name": "Kem sữa béo Các Loại"}]})
    assert p_slug["unit"] == "box"

    p_gas = ad.to_raw_payload({"id": 4194, "name": "Gas Soda ISI (new) 10 Viên", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "120000"}, "categories": [{"name": "Gas Các Loại"}]})
    assert p_gas["category_code"] == "kitchen_consumable" and p_gas["brand"] == "iSi"


def test_vinbar_regressions_pkg1() -> None:
    ad = VinbarAdapter(fetched_at=NOW)
    p_mr = ad.to_raw_payloads_for_product({"id": 1, "title": "SIRO THƠM MAMA ROSA 700ML (12 CHAI/THÙNG) (MUA 12 CHAI GIẢM 2K/CHAI)", "vendor": "GOLDEN FARM", "product_type": "SIRO", "handle": "s", "body_html": "<p>Xuất xứ: Việt Nam</p>", "variants": [{"id": 11, "title": "Default Title", "price": "56000"}]})[0]
    assert p_mr["brand"] == "Mama Rosa" and p_mr["unit"] == "bottle" and p_mr["origin_country"] == "VN"

    p_eu = ad.to_raw_payloads_for_product({"id": 2, "title": "MẬT ONG EURODELI - 3KG", "vendor": "Việt Nam", "product_type": "Mật ong", "handle": "e", "body_html": "<p>- Xuất xứ : Eurodeli , Đài Loan.</p>", "variants": [{"id": 22, "title": "Default Title", "price": "200000"}]})[0]
    assert p_eu["origin_country"] == "TW"

    p_tea = ad.to_raw_payloads_for_product({"id": 3, "title": "TRÀ TÚI LỌC COZY VẢI (36 HỘP/THÙNG) (MUA 36 HỘP GIẢM 3K/HỘP)", "vendor": "COZY", "product_type": "TRÀ", "handle": "t", "body_html": "<p>Xuất xứ: Việt Nam</p>", "variants": [{"id": 33, "title": "Default Title", "price": "30000"}]})[0]
    assert p_tea["unit"] == "box"

    p_tofu = ad.to_raw_payloads_for_product({"id": 4, "title": "BỘT TÀU HỦ BENUSCREAM 100GR (50 HỘP/THÙNG) (MUA 50 HỘP GIẢM 1K/HỘP)", "vendor": "BENUSCream", "product_type": "Bột", "handle": "h", "body_html": "", "variants": [{"id": 44, "title": "Default Title", "price": "30000"}]})[0]
    assert p_tofu["unit"] == "box"

    p_can = ad.to_raw_payloads_for_product({"id": 5, "title": "LON NHỰA UNIBAR NẮP XÉ 700ML (100 CÁI / THÙNG)", "vendor": "UNIBAR", "product_type": "Khác", "handle": "u", "body_html": "", "variants": [{"id": 55, "title": "Default Title", "price": "100000"}]})[0]
    assert p_can["net_content_value"] is None


def test_kamereo_and_hifood_regressions_pkg2() -> None:
    kad = KamereoAdapter(region_code="HCM", fetched_at=NOW)
    p_sb = kad.to_raw_payload(
        {"supplierInternalCode": "FRU094", "uom": "BOX", "netUom": "NET_GRAM", "baseUnit": 64, "netUnit": 500, "priceV2": {"price": 99000, "vat": 5, "vatIncluded": False}, "name": "Dâu Tây Đà Lạt 64 Trái/ Hộp", "category": {"parent": {"nameLocal": "Trái Cây, Rau Củ"}, "nameLocal": "Trái Cây"}},
        {"origin": "Vietnam"},
    )
    assert p_sb["net_content_value"] == 500.0 and p_sb["net_content_unit"] == "g"

    p_beer = kad.to_raw_payload(
        {"supplierInternalCode": "D090", "uom": "CARTON", "netUom": "NET_MILLILITER", "baseUnit": 24, "netUnit": 330, "priceV2": {"price": 400000, "vat": 8, "vatIncluded": False}, "name": "[Thùng] Bia Corona Chai Thuỷ Tinh 330ml x 24 Chai", "category": {"parent": {"nameLocal": "Bia Rượu"}, "nameLocal": "Bia Chai & Lon"}},
        {"origin": "Mexico"},
    )
    assert p_beer["category_code"] == "alcohol_spirits" and p_beer["brand"] == "Corona"

    p_zero_beer = kad.to_raw_payload(
        {"supplierInternalCode": "ALC003", "uom": "CARTON", "netUom": "NET_MILLILITER", "baseUnit": 24, "netUnit": 330, "priceV2": {"price": 300000, "vat": 8, "vatIncluded": False}, "name": "[Thùng] Bia Heineken 0.0% 330ml x 24 Lon", "category": {"parent": {"nameLocal": "Bia Rượu"}, "nameLocal": "Bia Chai & Lon"}},
        {"brand": {"name": "Heineken"}, "origin": "Vietnam"},
    )
    assert p_zero_beer["category_code"] == "beverage_rtd"

    had = HiFoodAdapter(fetched_at=NOW)
    p_kk = had.to_raw_payloads_for_product({"id": 1, "name": "Nước tương đậu nành Kikkoman Singapore chai 150ml", "product_type": "Nước tương", "vendor": "Kikkoman", "summary": "Xuất xứ: Singapore", "variants": [{"id": 2, "title": "Default Title", "price": 50000, "url": "/k"}]})[0]
    assert p_kk["origin_country"] == "SG"
    p_fs = had.to_raw_payloads_for_product({"id": 3, "name": "Nước mắm Phú Quốc Khải Hoàn chai 520ml", "product_type": "Gia vị", "vendor": "Nước mắm Khải Hoàn", "summary": "Xuất xứ: Phú Quốc", "variants": [{"id": 4, "title": "Default Title", "price": 120000, "url": "/m"}]})[0]
    assert p_fs["category_code"] == "sauce_condiment" and p_fs["brand"] == "Khải Hoàn"

    # Round-2 regression guards (NFD origin, oak barrel false carton, vỉ 70g, canned tomato, Midfiled typo, tea 3in1)
    assert resolve_manufacturing_origin_iso2("Hàn quốc") == "KR"
    assert resolve_manufacturing_origin_iso2("Xuất xứ: VN") == "VN"
    assert resolve_manufacturing_origin_iso2("Sản xuất tại Việt Nam theo công nghệ Đan Mạch") == "VN"

    p_wine = had.to_raw_payloads_for_product({"id": 5, "name": "Rượu vang đỏ ủ thùng gỗ sồi 750ml", "product_type": "Rượu Vang", "vendor": "Test", "summary": "", "variants": [{"id": 6, "title": "Default Title", "price": 300000, "url": "/w"}]})[0]
    assert p_wine["unit"] == "bottle" and p_wine["net_content_value"] == 750.0 and p_wine["net_content_unit"] == "ml"

    p_tray = had.to_raw_payloads_for_product({"id": 7, "name": "Bơ lạt President (vỉ 70g)", "product_type": "Bơ", "vendor": "President", "summary": "", "variants": [{"id": 8, "title": "Default Title", "price": 50000, "url": "/b"}]})[0]
    assert p_tray["unit"] == "tray" and p_tray["net_content_value"] == 70.0 and p_tray["net_content_unit"] == "g"

    p_tom = kad.to_raw_payload(
        {"supplierInternalCode": "GRO617", "uom": "CAN", "netUom": "NET_GRAM", "baseUnit": 1, "netUnit": 400, "priceV2": {"price": 35000, "vat": 8, "vatIncluded": False}, "name": "Cà Chua Lột Vỏ Nguyên Trái 400g", "category": {"parent": {"nameLocal": "Gạo, Mì, Đồ Khô"}, "nameLocal": "Đồ Hộp"}},
        {"brand": {"name": "Cirio"}, "origin": "Italy"},
    )
    assert p_tom["category_code"] == "canned_tomato"

    fad = FoodLifeAdapter(fetched_at=NOW)
    p_mid = fad.to_raw_payload({"id": 8, "name": "Đầu thăn ngoại bò Úc Midfiled", "sku": "FL-3097", "permalink": "https://foodlife.com.vn/p8/", "prices": {"price": "350000"}, "short_description": "", "categories": [{"name": "THỊT BÒ ÚC"}]})
    assert p_mid["category_code"] == "frozen_meat" and p_mid["brand"] == "Midfield"

    p_carton = fad.to_raw_payload({"id": 9, "name": "Anchor UHT Fresh Milk (12x1L)", "sku": "FL-4131", "permalink": "https://foodlife.com.vn/p9/", "prices": {"price": "47520"}, "short_description": "", "categories": [{"name": "ANCHOR"}]})
    assert p_carton["net_content_value"] == 12.0 and p_carton["net_content_unit"] == "l"

    cad = CloudMartAdapter(region_code="DAD", fetched_at=NOW)
    p_3in1 = cad.to_raw_payload({"id": 8976, "name": "Trà sữa hòa tan 3 in 1 (18 gói x 17g) – Hộp", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "55000"}, "categories": [{"name": "Trà Các Loại"}]})
    assert p_3in1["net_content_value"] == 306.0 and p_3in1["net_content_unit"] == "g"

    p_s39 = kad.to_raw_payload(
        {"supplierInternalCode": "SEA039", "uom": "KG", "netUom": "NET_GRAM", "baseUnit": 1, "netUnit": 1000, "priceV2": {"price": 250000, "vat": 8, "vatIncluded": False}, "name": "Thịt Nghêu Luộc Đông Lạnh 700-1000 Con/Túi 1Kg", "category": {"parent": {"nameLocal": "Hải Sản"}, "nameLocal": "Nghêu & Ốc"}},
        {"origin": "Vietnam"},
    )
    assert p_s39["category_code"] == "processed_seafood"

    vad = VinbarAdapter(fetched_at=NOW)
    p_pos = vad.to_raw_payloads_for_product({"id": 1068831356, "title": "MÁY TÍNH TIỀN CẦM TAY POS B10", "vendor": "iPOS", "product_type": "MÁY TÍNH TIỀN CẦM TAY POS B10", "handle": "pos", "body_html": "", "variants": [{"id": 1156225270, "title": "Default Title", "price": "2500000"}]})[0]
    assert p_pos["category_code"] == "office_household" and p_pos["brand"] == "iPOS"

    # Round-3 surgical regression guards
    assert resolve_manufacturing_origin_iso2("Sản phẩm nổi tiếng của Pháp – đóng chai tại MONIN ASIA, KL SDN BHD Malaysia") == "MY"
    assert resolve_manufacturing_origin_iso2("Fushima là thương hiệu của Nhật Bản, Sản xuất the công nghệ Nhật và sản xuất tại Đài Loan") == "TW"
    assert is_empty_container_or_machine("Pump Syrup Longbeach 7.7ml – Cái")
    assert clean_display_brand("Baker's Choice") == "Bakers' Choice"
    assert clean_display_brand("Dalat Milk") == "Đà Lạt Milk"
    assert clean_display_brand("ISI") == "iSi"

    p_s975 = kad.to_raw_payload(
        {"supplierInternalCode": "S975", "uom": "BAG", "netUom": "NET_GRAM", "baseUnit": 1, "netUnit": 1000, "priceV2": {"price": 200000, "vat": 8, "vatIncluded": False}, "name": "Bột Sô Cô La Nguyên Chất Không Đường Puratos 1kg", "category": {"parent": {"nameLocal": "Sốt, Gia Vị"}, "nameLocal": "Gia Vị"}},
        {"brand": {"name": "Puratos"}, "origin": "Vietnam"},
    )
    assert p_s975["category_code"] == "other_packaged"

    p_g084 = kad.to_raw_payload(
        {"supplierInternalCode": "GRO084", "uom": "CARTON", "netUom": "NET_MILLILITER", "baseUnit": 20, "netUnit": 500, "priceV2": {"price": 300000, "vat": 8, "vatIncluded": False}, "name": "[Thùng] Nước Chấm Hương Nấm Nam Dương 500ml x 20 Chai", "category": {"parent": {"nameLocal": "Sốt, Gia Vị"}, "nameLocal": "Gia Vị"}},
        {"brand": {"name": "Nam Dương"}, "origin": "Vietnam"},
    )
    assert p_g084["category_code"] == "sauce_condiment"

    p_gas_vb = vad.to_raw_payloads_for_product({"id": 1018475514, "title": "GAS LÀM SODA WHIP IT - CO2 HỘP 10 VIÊN/ HỘP (36 HỘP/THÙNG)", "vendor": "Whip-it", "product_type": "Khác", "handle": "gas", "body_html": "", "variants": [{"id": 1036712660, "title": "Default Title", "price": "150000"}]})[0]
    assert p_gas_vb["category_code"] == "kitchen_consumable"

    p_ch = vad.to_raw_payloads_for_product({"id": 1021710448, "title": "TƯƠNG ỚT CHOLIMEX GÓI 10GR 800 GÓI", "vendor": "Cholimex", "product_type": "Sốt", "handle": "ch", "body_html": "", "variants": [{"id": 1043913646, "title": "Default Title", "price": "500000"}]})[0]
    assert p_ch["net_content_value"] == 8000.0 and p_ch["net_content_unit"] == "g"

    p_dil_vb = vad.to_raw_payloads_for_product({"id": 1018270394, "title": "TRÀ ĐEN DILMAH 100 TÚI LỌC", "vendor": "Dilmah", "product_type": "TRÀ", "handle": "dl", "body_html": "<p>Quy cách: 100 túi lọc/hộp</p>", "variants": [{"id": 1036205493, "title": "Default Title", "price": "90000"}]})[0]
    assert p_dil_vb["unit"] == "box"

    p_fl4006 = fad.to_raw_payload({"id": 4006, "name": "Bơ Lạt TH TrueButter (10gói x 10g) x 40 TH", "sku": "FL-4006", "permalink": "https://foodlife.com.vn/p4006/", "prices": {"price": "1188000"}, "short_description": "", "categories": [{"name": "BƠ"}]})
    assert p_fl4006["unit"] == "carton" and p_fl4006["net_content_value"] == 4000.0 and p_fl4006["net_content_unit"] == "g"


def test_batch1_tail_tvf_cloudmart_and_scope_guard_idempotent() -> None:
    tvf = TopVietFoodAdapter(fetched_at=NOW)
    p_buff = tvf.to_raw_payload({"id": 8602, "sku": "TVF-8602", "name": "Bắp cá lóc 64 Allana", "permalink": "https://topvietfood.com/bap", "prices": {"price": "180000"}, "categories": [{"name": "KHO SỈ THỰC PHẨM"}]})
    assert p_buff["category_code"] == "frozen_meat" and p_buff["brand"] == "Allana"
    p_tuna = tvf.to_raw_payload({"id": 8663, "sku": "TVF-8663", "name": "Cá ngừ bò Malaysia", "permalink": "https://topvietfood.com/ca", "prices": {"price": "120000"}, "categories": [{"name": "KHO SỈ THỰC PHẨM"}]})
    assert p_tuna["category_code"] == "frozen_seafood_bulk"
    p_oct = tvf.to_raw_payload({"id": 8766, "sku": "TVF-8766", "name": "Râu bạch tuộc", "permalink": "https://topvietfood.com/rau", "prices": {"price": "150000"}, "categories": [{"name": "KHO SỈ THỰC PHẨM"}]})
    assert p_oct["category_code"] == "frozen_seafood_bulk"
    p_drum = tvf.to_raw_payload({"id": 8715, "sku": "TVF-8715", "name": "Đủi tỏi Mountaire 667", "permalink": "https://topvietfood.com/dui", "prices": {"price": "80000"}, "categories": [{"name": "KHO SỈ THỰC PHẨM"}]})
    assert p_drum["category_code"] == "frozen_meat" and p_drum["brand"] == "Mountaire"

    cm = CloudMartAdapter(region_code="DAD", fetched_at=NOW)
    p_matcha = cm.to_raw_payload({"id": 13311, "name": "Bột Trà Xanh Neicha 100G – Gói", "permalink": "https://cloudmart.vn/san-pham/n", "prices": {"price": "65000"}, "categories": [{"name": "Bột Các Loại"}]})
    assert p_matcha["category_code"] == "coffee_tea" and p_matcha["brand"] == "Neicha"
    p_bone = cm.to_raw_payload({"id": 10671, "name": "Bột Sữa B-One Công ty MINTANA 1kg (12 gói/thùng) – Gói", "permalink": "https://cloudmart.vn/san-pham/b", "prices": {"price": "95000"}, "categories": [{"name": "Bột Các Loại"}]})
    assert p_bone["category_code"] == "syrup_puree" and p_bone["brand"] == "MINTANA"
    p_chz = cm.to_raw_payload({"id": 11294, "name": "Bột Phô Mai Verozyme 315g (50g/t)", "permalink": "https://cloudmart.vn/san-pham/c", "prices": {"price": "75000"}, "categories": [{"name": "Bột Các Loại"}]})
    assert p_chz["category_code"] == "seasoning_powder" and p_chz["brand"] == "Verozyme"
    p_pud = cm.to_raw_payload({"id": 11049, "name": "Bột Pudding TOBEE TRỨNG 500g – Gói", "permalink": "https://cloudmart.vn/san-pham/p", "prices": {"price": "85000"}, "categories": [{"name": "Bột Các Loại"}]})
    assert p_pud["category_code"] == "flour_starch" and p_pud["brand"] == "TOBEE"
    p_den = cm.to_raw_payload({"id": 15599, "name": "Muối xí muội Denfood 500g – Gói", "permalink": "https://cloudmart.vn/san-pham/d", "prices": {"price": "45000"}, "categories": [{"name": "Ăn vặt CloudMart"}]})
    assert p_den["category_code"] == "salt" and p_den["brand"] == "Denfood"
    p_ag = cm.to_raw_payload({"id": 5019, "name": "Thạch Agar Pha Lê Đài Loan", "permalink": "https://cloudmart.vn/san-pham/a", "prices": {"price": "55000"}, "categories": [{"name": "Nguyên liệu pha chế"}]})
    assert p_ag["category_code"] == "topping_bubble_tea" and p_ag["brand"] is None
    p_coc = cm.to_raw_payload({"id": 15927, "name": "Cơm dừa sấy mịn Youcoco 1kg (10 gói/ thùng) – Gói", "permalink": "https://cloudmart.vn/san-pham/co", "prices": {"price": "120000"}, "categories": [{"name": "Bột Các Loại"}]})
    assert p_coc["category_code"] == "other_packaged" and p_coc["brand"] == "Youcoco"

    # HG-SCOPE-01 shared CLI helper: real source_key + idempotent on repeat refresh
    v_item = cm.to_raw_payload({"id": 99999, "name": "Voucher Giảm 10% khi mua sữa dừa Youcoco – Cái", "permalink": "https://cloudmart.vn/san-pham/v", "prices": {"price": "1000"}, "categories": []})
    keep, disc = split_non_fnb_payloads([p_matcha, v_item])
    assert len(keep) == 1 and len(disc) == 1
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        assert record_non_fnb_discards(session, disc) == 1
        assert record_non_fnb_discards(session, disc) == 0
        row = session.query(IngestionQuarantine).filter_by(status="discarded").one()
        assert row.source_key == "sku:CM-99999"
    engine.dispose()
