from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.tamfruit_adapter import TamFruitAdapter
from fnb_supplier_api.connectors.tamfruit_client import TamFruitClient
from fnb_supplier_api.scripts.refresh_tamfruit import main as refresh_main


def test_tamfruit_adapter_rules() -> None:
    adapter = TamFruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Variable fruit expands with exact weights and attribute-based origin
    exp = adapter.expand_product({
        "id": 903,
        "name": "Táo Dazzle",
        "categories": [{"name": "Trái cây"}],
        "_resolved_variations": [
            {"id": 1229, "prices": {"price": "99500", "currency_minor_unit": 0}, "attributes": [{"name": "Thương hiệu", "value": "new-zealand"}, {"name": "Trọng lượng", "value": "mini-0-5kg"}]},
            {"id": 1230, "prices": {"price": "199000", "currency_minor_unit": 0}, "attributes": [{"name": "Thương hiệu", "value": "new-zealand"}, {"name": "Trọng lượng", "value": "nho-01kg"}]},
        ],
    })
    assert len(exp) == 2
    assert exp[0]["origin_country"] == "NZ" and exp[0]["net_content_value"] == "0.5" and exp[0]["net_content_unit"] == "kg"
    assert exp[1]["unit"] == "kg" and exp[1]["source"]["raw_price"] == 199000

    # Mooncake / wine hampers packaged & unbranded (quarantined)
    mc = adapter.to_raw_payload({"id": 3560, "name": "Hộp quà bánh trung thu ht333", "prices": {"price": "800000", "currency_minor_unit": 0}})
    assert mc["category_code"] == "bread_bakery" and mc["is_packaged"] is True and mc["origin_country"] is None
    wn = adapter.to_raw_payload({"id": 1124, "name": "Giỏ trái cây kèm rượu vang ht26", "prices": {"price": "1500000", "currency_minor_unit": 0}})
    assert wn["category_code"] == "other_packaged" and wn["is_packaged"] is True

    # Zero price -> None + VAT=False
    zp = adapter.to_raw_payload({"id": 2597, "name": "Nho sữa Hàn Quốc", "prices": {"price": "0", "currency_minor_unit": 0}})
    assert zp["source"]["raw_price"] is None and zp["origin_country"] == "KR" and zp["source"]["price_includes_vat"] is False

    # R2: bird's nest, tobacco/wine hampers, attributes[].terms origin & weight, description origin & cherry box weight, typo "Hôp"
    yn = adapter.to_raw_payload({"id": 2512, "name": "Giỏ yến xào ht233", "categories": [{"name": "Giỏ Yến"}], "prices": {"price": "350000", "currency_minor_unit": 0}})
    assert yn["category_code"] == "other_packaged" and yn["is_packaged"] is True
    dn = adapter.to_raw_payload({"id": 1656, "name": "Giỏ trái cây dạm ngõ ht131", "description": "gồm Trái cây nhập khẩu Rượu vang Trà, Thuốc lá", "prices": {"price": "2500000", "currency_minor_unit": 0}})
    assert dn["category_code"] == "other_packaged" and dn["is_packaged"] is True
    tr_attr = adapter.to_raw_payload({"id": 893, "name": "Táo Envy S88", "attributes": [{"name": "Thương hiệu", "terms": [{"name": "Mỹ", "slug": "my"}]}], "prices": {"price": "199000", "currency_minor_unit": 0}})
    assert tr_attr["origin_country"] == "US"
    bb = adapter.to_raw_payload({"id": 1052, "name": "Việt quất", "attributes": [{"name": "Hộp nhựa", "terms": [{"name": "70gram"}]}], "prices": {"price": "0", "currency_minor_unit": 0}})
    assert bb["unit"] == "box" and bb["net_content_value"] == "70" and bb["net_content_unit"] == "g"
    hc = adapter.to_raw_payload({"id": 1596, "name": "Hộp quà Cherry", "description": "Hộp Quà Cherry 1kg", "prices": {"price": "799000", "currency_minor_unit": 0}})
    assert hc["unit"] == "box" and hc["net_content_value"] == "1" and hc["net_content_unit"] == "kg"
    hp = adapter.to_raw_payload({"id": 2710, "name": "Hôp quà trái cây ht248", "prices": {"price": "500000", "currency_minor_unit": 0}})
    assert hp["unit"] == "box"


def test_tamfruit_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "type": "simple"}]))

    with TamFruitClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_tamfruit_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
