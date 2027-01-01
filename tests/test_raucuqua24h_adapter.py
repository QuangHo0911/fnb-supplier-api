from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.raucuqua24h_adapter import RauCuQua24hAdapter, is_raucuqua24h_non_fnb
from fnb_supplier_api.connectors.raucuqua24h_client import RauCuQua24hClient
from fnb_supplier_api.scripts.refresh_raucuqua24h import main as refresh_main


def test_raucuqua24h_adapter_rules() -> None:
    adapter = RauCuQua24hAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Dried persimmon must be packaged (not fresh_fruit) and unbranded (pending)
    hd = adapter.to_raw_payload({
        "id": 100475222,
        "name": "Hồng treo gió Cầu Đất kem dẻo hộp 500g",
        "product_type": "Trái cây",
        "vendor": "G27 GREEN FARM",
        "variants": [{"id": 1, "title": "Default Title", "price": 180000.0}],
    })
    assert hd["category_code"] == "other_packaged" and hd["is_packaged"] is True and hd["brand"] is None and hd["origin_country"] == "VN"

    # Multi-box variant
    mb = adapter.expand_product({
        "id": 100475233,
        "name": "Bộ đôi quà hồng Cầu Đất",
        "product_type": "Trái cây",
        "vendor": "G27 GREEN FARM",
        "variants": [{"id": 2, "title": "2 hộp 500g", "price": 340000.0}],
    })[0]
    assert mb["unit"] == "pack" and mb["net_content_value"] == "1" and mb["net_content_unit"] == "kg"

    # Packaged tea
    tr = adapter.to_raw_payload({
        "id": 101024322,
        "name": "Matcha Zen túi 500g",
        "product_type": "Trà ô long - Matcha",
        "vendor": "Tằng Vĩnh An",
        "variants": [{"id": 3, "title": "Default Title", "price": 250000.0}],
    })
    assert tr["category_code"] == "coffee_tea" and tr["brand"] == "Tằng Vĩnh An" and tr["net_content_value"] == "500"

    # Fresh egg vs salted egg
    eg = adapter.to_raw_payload({"id": 4, "name": "Trứng gà ta lớn sét 5", "product_type": "Bách hóa online", "vendor": "G27 GREEN FARM", "variants": [{"id": 40, "price": 25000.0}]})
    assert eg["category_code"] == "fresh_egg" and eg["is_packaged"] is False
    se = adapter.to_raw_payload({"id": 5, "name": "Trứng vịt muối 1 trái", "product_type": "Bách hóa online", "vendor": "G27 GREEN FARM", "variants": [{"id": 50, "price": 6000.0}]})
    assert se["category_code"] == "other_packaged" and se["is_packaged"] is True

    # Dried mushrooms & beans packaged
    nm = adapter.to_raw_payload({"id": 6, "name": "Nấm hương khô khoảng 45g", "product_type": "Nấm - Măng", "vendor": "G27 GREEN FARM", "variants": [{"id": 60, "price": 45000.0}]})
    assert nm["category_code"] == "other_packaged" and nm["is_packaged"] is True

    # Ginseng capsule supplement discarded
    assert is_raucuqua24h_non_fnb("Thông đỏ hoàng gia Hàn Quốc", "Viên uống, thông đỏ") is True
    assert is_raucuqua24h_non_fnb("Đậu đũa baby khoảng 400g", "Rau ăn quả") is False

    # Origin trap guard
    kl = adapter.to_raw_payload({"id": 7, "name": "Khoai lang nhật 500g", "product_type": "Các loại củ - Khoai", "vendor": "G27 GREEN FARM", "variants": [{"id": 70, "price": 20000.0}]})
    assert kl["origin_country"] is None

    # DKG ginseng liquid + multi-pack no-space + split VAT=False
    dg = adapter.to_raw_payload({"id": 8, "name": "RED BOMB ENERGY UP (150ml x 10 túi) - Daedong", "product_type": "Nước hồng sâm, thạch sâm", "vendor": "Daedong Korea Ginseng (DKG)", "variants": [{"id": 80, "price": 600000.0}]})
    assert dg["brand"] == "Daedong Korea Ginseng" and dg["origin_country"] == "KR" and dg["net_content_value"] == "1500" and dg["net_content_unit"] == "ml"
    assert dg["source"]["price_includes_vat"] is False

    # R2: no-space multi-pack, Set 7 gói 10g, Bao Loc tea VN, false US/JP/KR/TW guards, fresh pepper, drinks, gift-set capsule discard
    mp1 = adapter.to_raw_payload({"id": 9, "name": "Nước hắc sâm HQ 60ml*30gói/hộp", "product_type": "Hắc sâm Hàn Quốc", "vendor": "Daedong Korea Ginseng (DKG)", "variants": [{"id": 90, "price": 900000.0}]})
    assert mp1["net_content_value"] == "1800" and mp1["net_content_unit"] == "ml" and mp1["category_code"] == "beverage_rtd"
    mp2 = adapter.to_raw_payload({"id": 10, "name": "Cao hồng sâm 100g*3lọ/hộp", "product_type": "Cao hồng sâm", "vendor": "Daedong Korea Ginseng (DKG)", "variants": [{"id": 100, "price": 900000.0}]})
    assert mp2["net_content_value"] == "300" and mp2["net_content_unit"] == "g"
    mp3 = adapter.expand_product({"id": 11, "name": "Set Matcha Việt 7 gói 10g", "product_type": "Trà ô long - Matcha", "vendor": "Tằng Vĩnh An", "variants": [{"id": 110, "title": "Set 7 gói 10g", "price": 100000.0}]})[0]
    assert mp3["net_content_value"] == "70" and mp3["net_content_unit"] == "g" and mp3["origin_country"] == "VN" and mp3["source"]["price_includes_vat"] is True

    tea = adapter.to_raw_payload({"id": 12, "name": "Trà Đông Phương Mỹ Nhân gói 100g", "product_type": "Trà ô long - Matcha", "vendor": "Tằng Vĩnh An", "variants": [{"id": 120, "price": 200000.0}]})
    assert tea["origin_country"] == "VN"
    assert adapter.to_raw_payload({"id": 13, "name": "Xà lách Mỹ Iceberg 1 cây", "product_type": "Rau ăn lá", "vendor": "G27 GREEN FARM", "variants": [{"id": 130, "price": 25000.0}]})["origin_country"] is None
    assert adapter.to_raw_payload({"id": 14, "name": "Đậu Cove Nhật 500g", "product_type": "Rau ăn quả", "vendor": "G27 GREEN FARM", "variants": [{"id": 140, "price": 25000.0}]})["origin_country"] is None
    assert adapter.to_raw_payload({"id": 15, "name": "Bắp mỹ (một cặp)", "product_type": "Trái cây", "vendor": "G27 GREEN FARM", "variants": [{"id": 150, "price": 25000.0}]})["category_code"] == "fresh_vegetable"
    assert adapter.to_raw_payload({"id": 16, "name": "Hạt Tiêu lốp tươi - 90g", "product_type": "Củ quả hạt gia vị", "vendor": "G27 GREEN FARM", "variants": [{"id": 160, "price": 30000.0}]})["category_code"] == "fresh_herb"
    assert adapter.to_raw_payload({"id": 17, "name": "Củ cải cắt sợi muối khô khoảng 100g", "product_type": "Sản phẩm sơ chế", "vendor": "G27 GREEN FARM", "variants": [{"id": 170, "price": 20000.0}]})["category_code"] == "other_packaged"
    assert is_raucuqua24h_non_fnb("Set Diên Niên 4 - DKG", "Set quà sâm Hàn Quốc", summary="Món 1. Viên uống trẻ hóa SA-NMN 15000") is True
    assert is_raucuqua24h_non_fnb("Quả Bồ kết", "Rau rừng - Cây thảo dược") is True
    assert adapter.to_raw_payload({"id": 18, "name": "Cải bó xôi", "product_type": "Rau ăn lá", "vendor": "G27 GREEN FARM", "variants": [{"id": 180, "price": 20000.0}]})["supplier"]["secondary_phones"] == ["+84386573068"]


def test_raucuqua24h_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with RauCuQua24hClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_raucuqua24h_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
