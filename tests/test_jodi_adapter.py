from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.jodi_adapter import JodiAdapter
from fnb_supplier_api.connectors.jodi_client import JodiClient
from fnb_supplier_api.scripts.refresh_jodi import main as refresh_main


def test_jodi_adapter_basic() -> None:
    adapter = JodiAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 1,
        "name": "Táo Envy Mỹ",
        "product_type": "Táo",
        "variants": [{"id": 10, "title": "1kg", "price": 180000.0}],
    })
    assert pl["category_code"] == "fresh_fruit" and pl["origin_country"] == "US" and pl["unit"] == "kg"
    assert pl["source"]["price_includes_vat"] is False


def test_jodi_r2_accuracy_guards() -> None:
    adapter = JodiAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    tea = adapter.to_raw_payload({"id": 2, "name": "Trà Vinatea Olong Lon Đỏ 80g", "product_type": "Trà/cafe", "variants": [{"id": 20, "title": "Default Title", "price": 90000.0}]})
    assert tea["category_code"] == "coffee_tea" and tea["brand"] == "Vinatea" and tea["unit"] == "can" and tea["net_content_value"] == "80"

    w = adapter.to_raw_payload({"id": 3, "name": "T27_Hộp Rượu Vang Ý - 2 chai", "content": "Nhà sản xuất: Botter Winery, Puglia, Ý", "product_type": "Quà Tết 2027", "variants": [{"id": 30, "title": "Default Title", "price": 990000.0}]})
    assert w["category_code"] == "alcohol_spirits" and w["brand"] == "Botter"

    st = adapter.to_raw_payload({"id": 4, "name": "Dâu tây Hàn Quốc hộp 330g", "product_type": "Dâu", "variants": [{"id": 40, "title": "Thùng 4 hộp", "price": 1020000.0}]})
    assert st["unit"] == "carton" and st["net_content_value"] == "1320" and st["net_content_unit"] == "g"

    dt = adapter.to_raw_payload({"id": 5, "name": "Chà là khô nguyên cành Isarel 500g", "product_type": "Đồ khô", "variants": [{"id": 50, "title": "Thùng 12 Mặc định", "price": 1950000.0}]})
    assert dt["unit"] == "carton" and dt["net_content_value"] == "6000" and dt["origin_country"] == "IL"

    envy = adapter.to_raw_payload({"id": 6, "name": "Táo Envy", "product_type": "Táo", "variants": [{"id": 60, "title": "S100/KG", "price": 179000.0}]})
    assert envy["unit"] == "kg" and envy["net_content_value"] == "1"

    sw = adapter.to_raw_payload({"id": 7, "name": "Rong Biển Thượng Hạng Hàn Quốc", "content": "Khối lượng: 64g", "product_type": "Đồ khô", "variants": [{"id": 70, "title": "Default Title", "price": 90000.0}]})
    assert sw["category_code"] == "dried_seaweed" and sw["net_content_value"] == "64"

    # R3: multi-brand hamper must not inherit Vinatea; "sinh nhật" must not match JP; Thùng 15kg; 120ml/chai 10 chai/hộp
    hm = adapter.to_raw_payload({"id": 8, "name": "T27KHL001 - Giỏ Quà Tết 2027", "content": "Rượu Chivas, Bánh Danisa, Trà Vinatea", "product_type": "Quà Tết 2027", "variants": [{"id": 80, "title": "Default Title", "price": 2290000.0}]})
    assert hm["category_code"] == "other_packaged" and hm["brand"] is None

    sn = adapter.to_raw_payload({"id": 9, "name": "Hộp quà trái cây mừng sinh nhật HLJ10", "product_type": "Hộp quà", "variants": [{"id": 90, "title": "Default Title", "price": 900000.0}]})
    assert sn["origin_country"] is None

    ct = adapter.to_raw_payload({"id": 10, "name": "Lê Nâu Hàn Quốc", "product_type": "Lê", "variants": [{"id": 100, "title": "Thùng 15kg", "price": 1200000.0}]})
    assert ct["unit"] == "carton" and ct["net_content_value"] == "15" and ct["net_content_unit"] == "kg"

    gs = adapter.to_raw_payload({"id": 11, "name": "Nước Nhân Sâm Nguyên Củ Hàn Quốc-Đỏ", "content": "120ml/chai, 10 chai/1 hộp", "product_type": "Đồ khô", "variants": [{"id": 110, "title": "Hộp 10 Chai", "price": 250000.0}]})
    assert gs["unit"] == "box" and gs["net_content_value"] == "1200" and gs["net_content_unit"] == "ml"


def test_jodi_client_fixed_limit_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with JodiClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_jodi_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
