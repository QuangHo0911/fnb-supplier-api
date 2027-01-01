from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.chosachaloha_adapter import ChoSachAlohaAdapter, is_chosachaloha_non_fnb
from fnb_supplier_api.connectors.chosachaloha_client import ChoSachAlohaClient
from fnb_supplier_api.scripts.refresh_chosachaloha import main as refresh_main


def test_chosachaloha_adapter_tail_weight() -> None:
    adapter = ChoSachAlohaAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 6093,
            "name": "Mực ống câu mi nơ (2-3 con/1kg) &#8211; 500gr",
            "permalink": "https://chosachaloha.vn/muc/",
            "prices": {"price": "225000", "currency_minor_unit": 0},
            "categories": [{"name": "Hải sản tươi"}],
        }
    )
    assert pl["category_code"] == "fresh_seafood" and pl["unit"] == "pack" and pl["net_content_value"] == "500"
    assert pl["source"]["source_sku"] == "ALH-6093"
    adapter.to_ingest_item(
        {
            "id": 6093,
            "name": "Mực ống câu mi nơ (2-3 con/1kg) – 500gr",
            "permalink": "https://chosachaloha.vn/muc/",
            "prices": {"price": "225000", "currency_minor_unit": 0},
            "categories": [{"name": "Hải sản tươi"}],
        }
    )


def test_chosachaloha_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Rau", "prices": {"price": "15000"}}]))

    with ChoSachAlohaClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_chosachaloha_fixes_non_fnb_units_categories_brand() -> None:
    adapter = ChoSachAlohaAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    assert is_chosachaloha_non_fnb("Nhang Quế – 1 hộp") is True
    assert is_chosachaloha_non_fnb("Rau muống – 500gr") is False

    # Bare trailing kg
    pl_kg = adapter.to_raw_payload(
        {
            "id": 222,
            "name": "Cải bẹ xanh – kg",
            "permalink": "https://chosachaloha.vn/cai/",
            "prices": {"price": "35000", "currency_minor_unit": 0},
            "categories": [{"name": "Rau ăn lá"}],
        }
    )
    assert (pl_kg["unit"], pl_kg["net_content_value"], pl_kg["net_content_unit"]) == ("kg", "1", "kg")

    # Typo 300grmá
    pl_typo = adapter.to_raw_payload(
        {
            "id": 200,
            "name": "Mồng tơi – 300grmá",
            "permalink": "https://chosachaloha.vn/mong-toi/",
            "prices": {"price": "18000", "currency_minor_unit": 0},
            "categories": [{"name": "Rau ăn lá"}],
        }
    )
    assert (pl_typo["unit"], pl_typo["net_content_value"], pl_typo["net_content_unit"]) == ("pack", "300", "g")

    # Brand + category fixes
    pl_brand = adapter.to_raw_payload(
        {
            "id": 615,
            "name": "Đậu đỏ Tâm Hiền – 500gr",
            "permalink": "https://chosachaloha.vn/dau-do/",
            "prices": {"price": "45000", "currency_minor_unit": 0},
            "categories": [{"name": "Ngũ cốc"}],
        }
    )
    assert pl_brand["category_code"] == "dried_legume_nut" and pl_brand["brand"] == "Tâm Hiền" and pl_brand["brand_status"] == "branded"

    pl_gio = adapter.to_raw_payload(
        {
            "id": 3188,
            "name": "Giò Sống – 500gr",
            "permalink": "https://chosachaloha.vn/gio-song/",
            "prices": {"price": "95000", "currency_minor_unit": 0},
            "categories": [{"name": "Thực phẩm chế biến"}],
        }
    )
    assert pl_gio["category_code"] == "processed_meat"

    pl_nep = adapter.to_raw_payload(
        {
            "id": 605,
            "name": "Nếp Cái Hoa Vàng – 1kg",
            "permalink": "https://chosachaloha.vn/nep/",
            "prices": {"price": "55000", "currency_minor_unit": 0},
            "categories": [{"name": "Ngũ cốc"}],
        }
    )
    assert pl_nep["category_code"] == "rice_grain"

    pl_mang = adapter.to_raw_payload(
        {
            "id": 630,
            "name": "Măng chua – 500gr",
            "permalink": "https://chosachaloha.vn/mang/",
            "prices": {"price": "30000", "currency_minor_unit": 0},
            "categories": [{"name": "Thực phẩm"}],
        }
    )
    assert pl_mang["category_code"] == "pickled_preserved"

    pl_khoai = adapter.to_raw_payload(
        {
            "id": 2539,
            "name": "Khoai lang – kg",
            "permalink": "https://chosachaloha.vn/khoai/",
            "prices": {"price": "40000", "currency_minor_unit": 0},
            "categories": [{"name": "Trái cây"}],
        }
    )
    assert pl_khoai["category_code"] == "fresh_vegetable" and pl_khoai["unit"] == "kg"


def test_chosachaloha_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
