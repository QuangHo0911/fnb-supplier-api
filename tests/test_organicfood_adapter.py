from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.organicfood_adapter import OrganicFoodAdapter, is_organicfood_non_fnb
from fnb_supplier_api.connectors.organicfood_client import OrganicFoodClient
from fnb_supplier_api.scripts.refresh_organicfood import main as refresh_main


def test_organicfood_adapter_house_brand_non_fnb_cats() -> None:
    adapter = OrganicFoodAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_organicfood_non_fnb("Gel tắm 98% Hữu Cơ Le Petit", "Chăm sóc cơ thể") is True
    assert is_organicfood_non_fnb("Tinh dầu hữu cơ Pura D'or 10ml", "chăm sóc nhà cửa") is True
    assert is_organicfood_non_fnb("Rau cải xanh hữu cơ 300g", "Rau Lá Hữu Cơ") is False

    hb = adapter.to_raw_payload(
        {
            "id": 1001,
            "title": "Hạt hạnh nhân hữu cơ 250g",
            "handle": "hat-hanh-nhan",
            "vendor": "Orgnaicfood.vn",
            "product_type": "Các loại hạt hữu cơ",
            "body_html": "<p>Xuất xứ: Mỹ</p>",
            "variants": [{"id": 2001, "title": "Default Title", "price": "195000"}],
        }
    )
    assert hb["source"]["source_sku"] == "OF-2001"
    assert hb["brand"] == "Organicfood.vn" and hb["brand_status"] == "house_brand"
    assert hb["category_code"] == "dried_legume_nut" and hb["origin_country"] == "US"

    veg = adapter.to_raw_payload(
        {
            "id": 1002,
            "title": "Cải thìa hữu cơ 300g",
            "handle": "cai-thia",
            "vendor": "Organicfood.vn",
            "product_type": "Rau Lá Hữu Cơ",
            "variants": [{"id": 2002, "title": "Default Title", "price": "28000"}],
        }
    )
    assert veg["category_code"] == "fresh_vegetable" and veg["brand"] is None


def test_organicfood_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1, "title": "Rau", "variants": [{"id": 11, "title": "300g", "price": "25000"}]}]}))

    with OrganicFoodClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_organicfood_r2_fixes() -> None:
    adapter = OrganicFoodAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_organicfood_non_fnb("Whole: toàn cảnh dinh dưỡng", "Sách") is True
    assert is_organicfood_non_fnb("Gói thành viên orgalife", "Gói Thành Viên") is True
    assert is_organicfood_non_fnb("Nhang khai tâm hương quế", "chăm sóc nhà cửa") is True
    assert is_organicfood_non_fnb("Nước Rửa Tay Fuwa3e", "Khác") is True

    # Canonical brand aliases
    brm = adapter.to_raw_payload({"id": 1, "title": "Yến mạch", "vendor": "Bob’s Red Mill", "product_type": "Ngũ cốc", "variants": [{"id": 11, "title": "Default Title", "price": "99000"}]})
    assert brm["brand"] == "Bob's Red Mill"
    dace = adapter.to_raw_payload({"id": 2, "title": "Gừng bột", "vendor": "Dace", "product_type": "Gia vị", "variants": [{"id": 12, "title": "Default Title", "price": "39000"}]})
    assert dace["brand"] == "DACE"

    # Substring & category fixes
    assert adapter.to_raw_payload({"id": 3, "title": "Đậu Gà hữu cơ Sotto 200g", "vendor": "Khác", "product_type": "Khác", "variants": [{"id": 13, "title": "Default Title", "price": "65000"}]})["category_code"] == "dried_legume_nut"
    assert adapter.to_raw_payload({"id": 4, "title": "Mì Ý Kem Cà Chua Thịt Cua 4P's", "vendor": "4P's", "product_type": "Khác", "variants": [{"id": 14, "title": "Default Title", "price": "120000"}]})["category_code"] == "noodle_pasta"
    assert adapter.to_raw_payload({"id": 5, "title": "Hỗn hợp táo, kiwi và cải xoăn hữu cơ đông lạnh oob - 450g", "vendor": "OOB", "product_type": "trái cây đông lạnh", "variants": [{"id": 15, "title": "Default Title", "price": "135000"}]})["category_code"] == "frozen_produce"
    assert adapter.to_raw_payload({"id": 6, "title": "Dầu trái bơ hữu cơ Mantova 250ml", "vendor": "Mantova", "product_type": "Gia vị", "variants": [{"id": 16, "title": "Default Title", "price": "185000"}]})["category_code"] == "specialty_oil"
    assert adapter.to_raw_payload({"id": 7, "title": "Giấm táo hữu cơ bragg - 473ml", "vendor": "Bragg", "product_type": "Khác", "variants": [{"id": 17, "title": "Default Title", "price": "145000"}]})["category_code"] == "vinegar_cooking_wine"
    assert adapter.to_raw_payload({"id": 8, "title": "Trà hoa bụp giấm hữu cơ Altavie 40g", "vendor": "Altavie", "product_type": "Trà", "variants": [{"id": 18, "title": "Default Title", "price": "55000"}]})["category_code"] == "coffee_tea"
    assert adapter.to_raw_payload({"id": 9, "title": "Trà Đỏ Vị Rượu Vang Mulled Wine Tarlton 100g", "vendor": "Tarlton", "product_type": "trà hữu cơ", "variants": [{"id": 19, "title": "Default Title", "price": "110000"}]})["category_code"] == "coffee_tea"
    assert adapter.to_raw_payload({"id": 10, "title": "Gà ta thả vườn - 1kg", "vendor": "Organicfood.vn", "product_type": "thịt gia cầm", "variants": [{"id": 20, "title": "Default Title", "price": "185000"}]})["category_code"] == "fresh_poultry"
    assert adapter.to_raw_payload({"id": 11, "title": "Gà tre thả vườn làm sạch - 800g/con (đông lạnh)", "vendor": "Organicfood.vn", "product_type": "thịt gia cầm", "variants": [{"id": 21, "title": "Default Title", "price": "165000"}]})["category_code"] == "frozen_meat"
    assert adapter.to_raw_payload({"id": 12, "title": "NƯỚC CHẤM MẬT THỐT NỐT HỮU CƠ PATUR", "vendor": "Patur", "product_type": "Khác", "variants": [{"id": 22, "title": "Default Title", "price": "65000"}]})["category_code"] == "sauce_condiment"
    assert adapter.to_raw_payload({"id": 13, "title": "Dầu hạt lanh hưu cơ Mantova 250ml", "vendor": "Mantova", "product_type": "Dầu Oliu", "variants": [{"id": 23, "title": "Default Title", "price": "195000"}]})["category_code"] == "specialty_oil"


def test_organicfood_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
