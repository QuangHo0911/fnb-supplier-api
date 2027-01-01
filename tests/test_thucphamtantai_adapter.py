from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.thucphamtantai_adapter import ThucPhamTanTaiAdapter
from fnb_supplier_api.connectors.thucphamtantai_client import ThucPhamTanTaiClient
from fnb_supplier_api.scripts.refresh_thucphamtantai import main as refresh_main


def test_thucphamtantai_expand_variable_and_simple() -> None:
    adapter = ThucPhamTanTaiAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    var_row = {
        "id": 15314,
        "type": "variable",
        "name": "Khoai lang mật",
        "permalink": "https://thucphamtantai.com/khoai-lang-mat/",
        "categories": [{"name": "Rau - Củ - Quả"}],
        "prices": {"price": "29500", "currency_minor_unit": 0},
        "_variations_detail": [
            {"id": 15315, "parent": 15314, "variation": "Qui cách: 1kg", "prices": {"price": "49000", "currency_minor_unit": 0}},
            {"id": 15316, "parent": 15314, "variation": "Qui cách: 500gr", "prices": {"price": "29500", "currency_minor_unit": 0}},
        ],
    }
    pls = adapter.expand_product(var_row)
    assert len(pls) == 2
    assert pls[0]["source"]["source_sku"] == "TT-15315"
    assert (pls[0]["unit"], pls[0]["net_content_value"], pls[0]["net_content_unit"]) == ("kg", "1", "kg")
    assert (pls[1]["unit"], pls[1]["net_content_value"], pls[1]["net_content_unit"]) == ("pack", "500", "g")
    assert pls[0]["category_code"] == "fresh_vegetable"

    adapter.to_ingest_item(
        {
            "id": 37212,
            "type": "simple",
            "name": "Ớt Hiểm Đỏ",
            "permalink": "https://thucphamtantai.com/ot-hiem-do/",
            "categories": [{"name": "Gia Vị"}],
            "prices": {"price": "39000", "currency_minor_unit": 0},
        }
    )


def test_thucphamtantai_client_fetches_variations_with_limit() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(
                200,
                headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
                content=json.dumps([{"id": 15315, "parent": 15314, "variation": "Qui cách: 1kg", "prices": {"price": "49000"}}]),
            )
        return httpx.Response(
            200,
            headers={"X-WP-Total": "2", "X-WP-TotalPages": "1"},
            content=json.dumps([{"id": 15314, "type": "variable", "name": "Khoai", "prices": {"price": "0"}}]),
        )

    with ThucPhamTanTaiClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM", limit=1)
    assert total == 2 and len(items) == 1
    assert len(items[0]["_variations_detail"]) == 1


def test_thucphamtantai_r2_category_brand_unit_fixes() -> None:
    adapter = ThucPhamTanTaiAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    cases = [
        (3451, "Bột Mì Hoa Ngọc Lan", ["Thực Phẩm Khô"], "flour_starch", "Hoa Ngọc Lan"),
        (14107, "Gia vị bún riêu", ["Gia Vị"], "spice_dry", None),
        (15655, "Khoai Mì - 1kg", ["Rau - Củ - Quả"], "fresh_vegetable", None),
        (15537, "Ngải Bún - 200g", ["Gia Vị"], "fresh_herb", None),
        (3890, "Whipping Cream – 1Lít", ["Gia Vị"], "milk_cream", None),
        (14241, "SYRUP TEISSEIRE VANILLA", ["Gia Vị"], "syrup_puree", "Teisseire"),
        (3706, "Cream Chesse Anchor", ["Gia Vị"], "butter_cheese", "Anchor"),
        (15153, "Nước ép táo Vfresh", [], "beverage_rtd", "Vfresh"),
        (16073, "Trứng Gà Ba Huân - Vỉ", ["Gia Cầm"], "fresh_egg", "Ba Huân"),
        (16492, "Ba Rọi Xông Khói - Loại: Visan", ["Thực Phẩm Khô"], "processed_meat", "Vissan"),
        (15465, "Rosemery ( Hương Thảo ) - 100g", ["Rau - Củ - Quả"], "fresh_herb", None),
        (3726, "Dầu Mè Con Két", ["Gia Vị"], "specialty_oil", "Con Két"),
        (16384, "Cá Hú - 1kg, Không đầu", ["Thuỷ Sản"], "fresh_seafood", None),
        (15619, "Củ Kiệu Tươi - 200g", ["Gia Vị"], "fresh_vegetable", None),
        (15989, "Củ Sắn - 1kg", ["Trái Cây"], "fresh_vegetable", None),
        (15935, "Táo Đỏ Việt Nam - 1kg", ["Trái Cây"], "fresh_fruit", None),
        (3452, "Bột Mì Táo Đỏ", ["Thực Phẩm Khô"], "flour_starch", "Táo Đỏ"),
        (16503, "Dưa Chuột Ngâm Giấm - 1kg", ["Thực Phẩm Sơ Chế"], "pickled_preserved", None),
        (14462, "Ớt Batri - 100g", ["Gia Vị"], "fresh_herb", None),
    ]
    for pid, name, cats, exp_cat, exp_brand in cases:
        pl = adapter.to_raw_payload(
            {
                "id": pid,
                "type": "simple",
                "name": name,
                "permalink": f"https://thucphamtantai.com/?p={pid}",
                "categories": [{"name": c} for c in cats],
                "prices": {"price": "35000", "currency_minor_unit": 0},
            }
        )
        assert pl["category_code"] == exp_cat, f"{name}: got {pl['category_code']} != {exp_cat}"
        assert pl["brand"] == exp_brand, f"{name}: got {pl['brand']} != {exp_brand}"

    egg = adapter.to_raw_payload(
        {
            "id": 16073,
            "type": "simple",
            "name": "Trứng Gà Ba Huân - Vỉ",
            "permalink": "https://thucphamtantai.com/?p=16073",
            "categories": [{"name": "Gia Cầm"}],
            "prices": {"price": "35000", "currency_minor_unit": 0},
        }
    )
    assert egg["unit"] == "tray" and egg["net_content_value"] is None


def test_thucphamtantai_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
