from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.lesfruitmart_adapter import LesFruitMartAdapter, is_lesfruitmart_non_fnb
from fnb_supplier_api.connectors.lesfruitmart_client import LesFruitMartClient
from fnb_supplier_api.scripts.refresh_lesfruitmart import main as refresh_main


def test_lesfruitmart_adapter_and_discard() -> None:
    adapter = LesFruitMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload({
        "id": 100,
        "name": "Nho Xanh Mỹ (1kg)",
        "categories": [{"name": "TRÁI CÂY NHẬP KHẨU"}],
        "short_description": "Giá tiền chưa bao gồm phí VAT",
        "prices": {"price": "250000", "currency_minor_unit": 0},
    })
    assert pl["source"]["price_includes_vat"] is False and pl["origin_country"] == "US" and pl["unit"] == "kg"
    assert is_lesfruitmart_non_fnb("test", "test") is True
    assert is_lesfruitmart_non_fnb("DDSA8", None, None) is True
    assert is_lesfruitmart_non_fnb("DDSA8", None, 250000) is False


def test_lesfruitmart_r2_accuracy_guards() -> None:
    adapter = LesFruitMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    tet = adapter.to_raw_payload({
        "id": 3780,
        "name": "Heritage Red Gift Set",
        "categories": [{"name": "Quà tặng tết 2027"}],
        "short_description": "Trà ô long, cà phê, bánh quy, socola Ferrero Rocher",
        "prices": {"price": "1500000", "currency_minor_unit": 0},
    })
    assert tet["category_code"] == "other_packaged" and tet["is_packaged"] is True

    mx = adapter.to_raw_payload({
        "id": 612,
        "name": "SET FRUIT MIX 06 – TRÁI CÂY DÂU/CHERRY CHILE",
        "short_description": "Cherry 3J cùng dâu Mộc Châu",
        "categories": [],
        "prices": {"price": "500000", "currency_minor_unit": 0},
    })
    assert mx["origin_country"] is None

    m = adapter.to_raw_payload({
        "id": 2753,
        "name": "DƯA SỮA NHẬT",
        "description": "1.5KG/QUẢ",
        "categories": [],
        "prices": {"price": "190000", "currency_minor_unit": 0},
    })
    assert m["origin_country"] is None and m["net_content_value"] == "1.5" and m["net_content_unit"] == "kg"

    kr = adapter.to_raw_payload({
        "id": 583,
        "name": "KOREAN MILK GRAPES BOX",
        "categories": [],
        "prices": {"price": "450000", "currency_minor_unit": 0},
    })
    assert kr["origin_country"] == "KR"


def test_lesfruitmart_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "name": "Gift"}]))

    with LesFruitMartClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_lesfruitmart_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
