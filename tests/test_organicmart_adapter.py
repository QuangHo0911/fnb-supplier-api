from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.organicmart_adapter import OrganicMartAdapter, is_organicmart_non_fnb
from fnb_supplier_api.connectors.organicmart_client import OrganicMartClient
from fnb_supplier_api.scripts.refresh_organicmart import main as refresh_main


def test_organicmart_adapter_and_discard() -> None:
    adapter = OrganicMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 1,
        "name": "Cải bó xôi hữu cơ 300g",
        "product_type": "Rau quả",
        "vendor": "",
        "variants": [{"id": 10, "title": "Default Title", "price": 35000.0}],
    })
    assert pl["category_code"] == "fresh_vegetable" and pl["net_content_value"] == "300"
    mk = adapter.to_raw_payload({
        "id": 2,
        "name": "Bột mì hữu cơ Markal 1kg",
        "product_type": "Đồ khô",
        "vendor": "Markal",
        "variants": [{"id": 20, "title": "Default Title", "price": 95000.0}],
    })
    assert mk["category_code"] == "flour_starch" and mk["brand"] == "Markal"
    assert is_organicmart_non_fnb("Nước rửa chén hữu cơ", None) is True
    assert is_organicmart_non_fnb("Nước rửa bình sữa", None) is True
    assert is_organicmart_non_fnb("Nhang quế Phổ Nghi Hương", None) is True

    # R2: brand canonical alignments, mushroom/tofu/export traps
    ec = adapter.to_raw_payload({"id": 3, "name": "Nước Hạnh Nhân Hữu Cơ 1L", "product_type": "Sữa", "vendor": "EcoMil", "variants": [{"id": 30, "title": "Default Title", "price": 90000.0}]})
    assert ec["brand"] == "Ecomil" and ec["unit"] == "bottle"

    sh = adapter.to_raw_payload({"id": 4, "name": "Muối Tre 300gr SAHU", "product_type": "Gia Vị", "vendor": "SAHU", "variants": [{"id": 40, "title": "Default Title", "price": 80000.0}]})
    assert sh["brand"] == "Sahu" and sh["category_code"] == "salt"

    ms = adapter.to_raw_payload({"id": 5, "name": "Nấm đùi gà tươi 300g", "product_type": "", "vendor": "", "variants": [{"id": 50, "title": "Default Title", "price": 45000.0}]})
    assert ms["category_code"] == "fresh_mushroom"

    tf = adapter.to_raw_payload({"id": 6, "name": "Đậu Hũ Hữu Cơ 300g", "product_type": "", "vendor": "", "variants": [{"id": 60, "title": "Default Title", "price": 30000.0}]})
    assert tf["unit"] == "pack" and tf["category_code"] == "other_packaged"

    kl = adapter.to_raw_payload({"id": 7, "name": "Khoai Lang Nhật 1kg", "product_type": "Rau quả", "vendor": "", "variants": [{"id": 70, "title": "Default Title", "price": 45000.0}]})
    assert kl["origin_country"] is None

    # R3: non-F&B wash leak, category ordering regressions, oils, dried foods, gift basket content guard
    assert is_organicmart_non_fnb("Dung dịch ngâm rửa thực phẩm Fuwa3e - 1l", None) is True
    assert adapter.to_raw_payload({"id": 8, "name": "Quýt đường lão hữu cơ 1kg", "product_type": "Trái cây", "vendor": "", "variants": [{"id": 80, "title": "Default Title", "price": 55000.0}]})["category_code"] == "fresh_fruit"
    assert adapter.to_raw_payload({"id": 9, "name": "Bắp Nếp Organic 300gr", "product_type": "Rau quả", "vendor": "", "variants": [{"id": 90, "title": "Default Title", "price": 25000.0}]})["category_code"] == "fresh_vegetable"
    assert adapter.to_raw_payload({"id": 10, "name": "DẦU XỊT TRÁI BƠ MANTOVA 147ML", "product_type": "", "vendor": "", "variants": [{"id": 100, "title": "Default Title", "price": 150000.0}]})["category_code"] == "cooking_oil"
    assert adapter.to_raw_payload({"id": 11, "name": "Dầu Extra Virgin Olive Hữu Cơ Mani 250ml", "product_type": "", "vendor": "", "variants": [{"id": 110, "title": "Default Title", "price": 200000.0}]})["category_code"] == "cooking_oil"
    assert adapter.to_raw_payload({"id": 12, "name": "GIẤM GẠO HỮU CƠ PBFARM - 200ml", "product_type": "", "vendor": "", "variants": [{"id": 120, "title": "Default Title", "price": 60000.0}]})["category_code"] == "vinegar_cooking_wine"
    assert adapter.to_raw_payload({"id": 13, "name": "SỮA CHUA YẾN MẠCH HỮU CƠ CHO BÉ VỊ CHUỐI BABYBIO - gói 85gr", "product_type": "", "vendor": "", "variants": [{"id": 130, "title": "Default Title", "price": 50000.0}]})["category_code"] == "milk_cream"
    assert adapter.to_raw_payload({"id": 14, "name": "SỮA ĐẶC THUẦN CHAY KHÔNG ĐƯỜNG SAMUI 320G", "product_type": "", "vendor": "", "variants": [{"id": 140, "title": "Default Title", "price": 75000.0}]})["category_code"] == "milk_cream"
    assert adapter.to_raw_payload({"id": 15, "name": "Ngũ cốc Tami KHÔNG ĐƯỜNG - 900gr", "product_type": "", "vendor": "", "variants": [{"id": 150, "title": "Default Title", "price": 180000.0}]})["category_code"] == "other_packaged"
    assert adapter.to_raw_payload({"id": 16, "name": "VIÊN UỐNG CỎ LÚA MÌ DFS - 250 viên", "product_type": "", "vendor": "", "variants": [{"id": 160, "title": "Default Title", "price": 320000.0}]})["category_code"] == "other_packaged"
    assert adapter.to_raw_payload({"id": 17, "name": "BÔNG LAN TRỨNG MUỐI STEPHANIE - 165G", "product_type": "", "vendor": "", "variants": [{"id": 170, "title": "Default Title", "price": 65000.0}]})["category_code"] == "bread_bakery"
    assert adapter.to_raw_payload({"id": 18, "name": "CROISSANT HẠNH NHÂN STEPHANIE - 85G", "product_type": "", "vendor": "", "variants": [{"id": 180, "title": "Default Title", "price": 45000.0}]})["category_code"] == "bread_bakery"
    assert adapter.to_raw_payload({"id": 19, "name": "Rong biển hữu cơ tách muối cho bé Alvins 15g", "product_type": "", "vendor": "", "variants": [{"id": 190, "title": "Default Title", "price": 55000.0}]})["category_code"] == "dried_seaweed"
    assert adapter.to_raw_payload({"id": 20, "name": "Nấm Hương Sấy Giòn Vị Rong Biển Cay 50g", "product_type": "", "vendor": "", "variants": [{"id": 200, "title": "Default Title", "price": 65000.0}]})["category_code"] == "other_packaged"
    assert adapter.to_raw_payload({"id": 21, "name": "THANH HẠT DINH DƯỠNG FRESHIE VỊ MÈ ĐỒI RONG BIỂN - hộp 6 thanh", "product_type": "", "vendor": "", "variants": [{"id": 210, "title": "Default Title", "price": 90000.0}]})["category_code"] == "dried_legume_nut"
    gb = adapter.to_raw_payload({"id": 22, "name": "GIỎ QUÀ TRÁI CÂY", "content": "Bao gồm trà Sonnentor và Sokfarm", "product_type": "", "vendor": "", "variants": [{"id": 220, "title": "Default Title", "price": 1500000.0}]})
    assert gb["brand"] is None and gb["brand_status"] == "unbranded"


def test_organicmart_client_fixed_limit_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with OrganicMartClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_organicmart_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
