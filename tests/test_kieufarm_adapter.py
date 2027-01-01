from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.kieufarm_adapter import KieuFarmAdapter, is_kieufarm_non_fnb
from fnb_supplier_api.connectors.kieufarm_client import KieuFarmClient
from fnb_supplier_api.scripts.refresh_kieufarm import main as refresh_main


def test_kieufarm_adapter_rules() -> None:
    adapter = KieuFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    gb = adapter.to_raw_payload({
        "id": 37848805,
        "name": "[GIFT BOX] HỘP QUÀ TẶNG DƯA LÊ BẠCH NGỌC",
        "product_type": "Gift box",
        "variants": [{"id": 1, "title": "Default Title", "price": 450000.0}],
    })
    assert gb["category_code"] == "fresh_fruit" and gb["unit"] == "box" and gb["brand"] is None

    vg = adapter.to_raw_payload({
        "id": 35361986,
        "name": "Bí DHA Kieufarm - 1kg",
        "product_type": "Rau củ",
        "variants": [{"id": 2, "title": "Default Title", "price": 0.0}],
    })
    assert vg["category_code"] == "fresh_vegetable" and vg["unit"] == "kg" and vg["source"]["raw_price"] is None

    # Origin trap guards
    hm = adapter.to_raw_payload({"id": 3, "name": "Dưa Hấu Hắc Mỹ Nhân_KIEUFARM", "variants": [{"id": 30, "price": 0.0}]})
    assert hm["origin_country"] is None
    jp = adapter.to_raw_payload({"id": 4, "name": "Dưa lưới ruột xanh Ichiba giống Nhật", "variants": [{"id": 40, "price": 0.0}]})
    assert jp["origin_country"] is None
    vn = adapter.to_raw_payload({"id": 5, "name": "BƠ 034 LÂM ĐỒNG", "product_type": "Bơ 034", "variants": [{"id": 50, "price": 0.0}]})
    assert vn["origin_country"] == "VN"

    # Strict agricultural supply discards
    assert is_kieufarm_non_fnb("Combo Nhà Màng Trọn Gói 1.000m² Kieufarm", None) is True
    assert is_kieufarm_non_fnb("Phân bón vi lượng Micro Combi Kieufarm", None) is True
    assert is_kieufarm_non_fnb("Hạt giống dưa lưới KF - V75", "Vật tư nông nghiệp") is True
    assert is_kieufarm_non_fnb("Mật rỉ đường chai 1 lít_KIEUFARM", None) is True
    assert is_kieufarm_non_fnb("Xoài Cát Chu Vàng", None) is False
    assert is_kieufarm_non_fnb("Dưa lưới Huỳnh Long", None) is False
    assert is_kieufarm_non_fnb("Dưa lưới ruột xanh Ichiba giống Nhật", None) is False
    assert is_kieufarm_non_fnb("Đu đủ giống Nhật Kieufarm - 1kg", None) is False
    assert is_kieufarm_non_fnb("Lưới chắn côn trùng 50 mesh", None) is True
    assert is_kieufarm_non_fnb("Ống tưới nhỏ giọt 16mm", None) is True
    assert vn["supplier"]["secondary_phones"] == ["1900633527"]
    dd = adapter.to_raw_payload({"id": 6, "name": "Đu đủ giống Nhật Kieufarm - 1kg", "summary": "Xuất xứ: Nhật Bản. Sản xuất tại : Bà Rịa - Vũng Tàu, Việt Nam.", "variants": [{"id": 60, "price": 0.0}]})
    assert dd["origin_country"] == "VN"
    gb2 = adapter.to_raw_payload({"id": 7, "name": "[GIFT BOX] HỘP QUÀ TẶNG DƯA LÊ BẠCH NGỌC", "summary": "Quy cách : 5kg/thùng.", "variants": [{"id": 70, "price": 450000.0, "weight": 5.0, "weight_unit": "kg"}]})
    assert gb2["unit"] == "box" and gb2["net_content_value"] == "5" and gb2["net_content_unit"] == "kg"
    xc = adapter.to_raw_payload({"id": 8, "name": "Xoài Cát Chu Vàng", "content": "Đồng Tháp", "variants": [{"id": 80, "price": 69000.0, "weight": 1.0, "weight_unit": "kg"}]})
    assert xc["unit"] == "kg" and xc["net_content_value"] == "1" and xc["origin_country"] == "VN"


def test_kieufarm_client_pagination() -> None:
    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.params.get("limit", ""))
        page = int(req.url.params.get("page", "1"))
        return httpx.Response(200, content=json.dumps({"products": [{"id": 1}]} if page == 1 else {"products": []}))

    with KieuFarmClient(transport=httpx.MockTransport(handler), delay_sec=0.0, limit_per_page=50) as client:
        total, items = client.fetch_region_products("HCM", limit=3)
    assert total == 1 and len(items) == 1 and all(x == "50" for x in seen)


def test_kieufarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
