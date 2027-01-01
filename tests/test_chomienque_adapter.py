from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.chomienque_adapter import ChoMienQueAdapter
from fnb_supplier_api.connectors.chomienque_client import ChoMienQueClient
from fnb_supplier_api.scripts.refresh_chomienque import main as refresh_main


def test_chomienque_adapter_categories_brands_units() -> None:
    adapter = ChoMienQueAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = adapter.to_raw_payload({
        "id": 1,
        "name": "Rau om hữu cơ - Kg",
        "alias": "rau-om",
        "product_type": "RAU GIA VỊ",
        "variants": [{"id": 10, "title": "Default Title", "price": 25000.0}],
    })
    assert veg["category_code"] == "fresh_herb" and veg["unit"] == "kg" and veg["net_content_value"] == "1"

    tea = adapter.to_raw_payload({
        "id": 2,
        "name": "TPO - Sữa hạt sen (10 túi x20g) NEW",
        "product_type": "SỮA VÀ BỘT NGŨ CỐC",
        "variants": [{"id": 20, "title": "Default Title", "price": 120000.0}],
    })
    assert tea["category_code"] == "flour_starch" and tea["net_content_value"] == "200" and tea["net_content_unit"] == "g"

    bean = adapter.to_raw_payload({
        "id": 3,
        "name": "Đậu gà hữu cơ Markal PN - 500gr",
        "product_type": "ĐẬU DINH DƯỠNG",
        "variants": [{"id": 30, "title": "Default Title", "price": 85000.0}],
    })
    assert bean["category_code"] == "dried_legume_nut" and bean["brand"] == "Markal" and bean["net_content_value"] == "500"
    assert bean["source"]["price_includes_vat"] is True


def test_chomienque_r2_accuracy_guards() -> None:
    adapter = ChoMienQueAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    # C'LaVie canonical matches lsplace_preview.db
    cl = adapter.to_raw_payload({
        "id": 4,
        "name": "Đường mía hữu cơ C’ LaVie 350g",
        "product_type": "GIA VỊ",
        "variants": [{"id": 40, "title": "Default Title", "price": 65000.0}],
    })
    assert cl["brand"] == "C'LaVie" and cl["category_code"] == "sugar_sweetener"

    # fresh_meat (not non-existent fresh_pork)
    pk = adapter.to_raw_payload({
        "id": 5,
        "name": "Nạc Dăm QL (Thịt đầu rồng)",
        "product_type": "THỊT HEO",
        "variants": [{"id": 50, "title": "Default Title", "price": 180000.0}],
    })
    assert pk["category_code"] == "fresh_meat" and pk["is_packaged"] is False

    # Cultivar trap: Khoai lang tím Úc is NOT AU
    kl = adapter.to_raw_payload({
        "id": 6,
        "name": "Khoai Lang Tím Úc Hữu Cơ",
        "product_type": "CỦ QUẢ",
        "variants": [{"id": 60, "title": "Default Title", "price": 55000.0}],
    })
    assert kl["origin_country"] is None

    # Dầu Dừa 1L, Chả Cá Lã Vọng, Nếp cái hoa vàng, Muối Hồng Himalaya
    oil = adapter.to_raw_payload({
        "id": 7,
        "name": "Dầu Dừa Hữu Cơ Vietcoco 1L",
        "product_type": "GIA VỊ",
        "variants": [{"id": 70, "title": "Default Title", "price": 250000.0}],
    })
    assert oil["category_code"] == "cooking_oil" and oil["brand"] == "Vietcoco" and oil["unit"] == "bottle" and oil["net_content_value"] == "1" and oil["net_content_unit"] == "l"

    fc = adapter.to_raw_payload({
        "id": 8,
        "name": "Chả Cá Lã Vọng TOH - 350gr",
        "product_type": "CÁ",
        "variants": [{"id": 80, "title": "Default Title", "price": 145000.0}],
    })
    assert fc["category_code"] == "processed_seafood" and fc["is_packaged"] is True

    rc = adapter.to_raw_payload({
        "id": 9,
        "name": "Nếp cái hoa vàng hữu cơ - Túi 1Kg",
        "product_type": "BÚN, MIẾN, PHỞ, NUI, MÌ",
        "variants": [{"id": 90, "title": "Default Title", "price": 75000.0}],
    })
    assert rc["category_code"] == "rice_grain" and rc["is_packaged"] is False

    sl = adapter.to_raw_payload({
        "id": 10,
        "name": "Muối Hồng Himalaya Anbio",
        "content": "Khai thác từ Pakistan. Khối lượng tịnh: 500g",
        "product_type": "GIA VỊ",
        "variants": [{"id": 100, "title": "Default Title", "price": 60000.0}],
    })
    assert sl["category_code"] == "salt" and sl["brand"] == "Anbio" and sl["origin_country"] == "PK" and sl["net_content_value"] == "500"

    assert tea_powder_check(adapter)


def tea_powder_check(adapter: ChoMienQueAdapter) -> bool:
    p = adapter.to_raw_payload({
        "id": 11,
        "name": "TPO - Sữa hạt sen Dotha Lotus 250g",
        "product_type": "SỮA VÀ BỘT NGŨ CỐC",
        "variants": [{"id": 110, "title": "Default Title", "price": 120000.0}],
    })
    return p["category_code"] == "flour_starch" and p["brand"] == "Dotha Lotus"


def test_chomienque_client_fixed_limit_pagination() -> None:
    seen_limits: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_limits.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, content=json.dumps({"products": [{"id": 1}, {"id": 2}]}))
        return httpx.Response(200, content=json.dumps({"products": []}))

    with ChoMienQueClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 2 and len(items) == 2 and all(x == "50" for x in seen_limits)


def test_chomienque_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
