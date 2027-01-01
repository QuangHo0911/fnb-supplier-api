from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.yuthfarmandfoods_adapter import YuthFarmAdapter, is_yuthfarm_non_fnb
from fnb_supplier_api.connectors.yuthfarmandfoods_client import YuthFarmClient
from fnb_supplier_api.scripts.refresh_yuthfarmandfoods import main as refresh_main


def test_yuthfarm_adapter_and_scope() -> None:
    adapter = YuthFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 1,
            "title": "Hạt mix dinh dưỡng Yuth Foods (hộp 300g/10 gói 30g) [Giao hàng toàn quốc]",
            "handle": "hat-mix",
            "product_type": "Yuth Foods",
            "vendor": "Yuth Foods",
            "variants": [{"id": 10, "title": "Default Title", "price": "120000"}],
        }
    )
    assert pl["category_code"] == "other_packaged" and pl["brand"] == "Yuth Foods"
    assert pl["unit"] == "box" and pl["net_content_value"] == "300"
    assert pl["source"]["source_sku"] == "YFF-10"
    assert is_yuthfarm_non_fnb("Cây giống mận Hồng MST", "Cây Chậu") is True
    assert is_yuthfarm_non_fnb("Na Thạch Uyển", "Trái cây Việt Nam") is False
    kg = adapter.to_raw_payload(
        {
            "id": 2,
            "title": "Na Sầu Riêng hộp Premium 2 trái",
            "handle": "na",
            "product_type": "Khác",
            "variants": [{"id": 20, "title": "Kg", "price": "300000"}],
        }
    )
    assert kg["category_code"] == "fresh_fruit" and kg["unit"] == "kg" and kg["net_content_value"] == "1"
    # Sentinel 1 VND -> None, kg range -> pcs, (kg) -> kg 1, cultivar body_html != origin
    one_vnd = adapter.to_raw_payload(
        {
            "id": 9,
            "title": "Arugula",
            "handle": "arugula",
            "product_type": "Rau củ quả",
            "body_html": "Giống Nhãn Xuồng có xuất xứ từ Thái Lan và được trồng tại VN",
            "variants": [{"id": 90, "title": "100g", "price": "1"}],
        }
    )
    assert one_vnd["source"]["raw_price"] is None and one_vnd["origin_country"] is None
    rng = adapter.to_raw_payload(
        {"id": 10, "title": "Dưa hấu - trái 5-6kg", "handle": "dh", "product_type": "SP Tết Yuth Farm", "variants": [{"id": 91, "title": "Default Title", "price": "350000"}]}
    )
    assert rng["unit"] == "pcs" and rng["net_content_value"] is None
    pkg_kg = adapter.to_raw_payload(
        {"id": 11, "title": "Sầu Riêng giống Musang King - (kg)", "handle": "sr", "product_type": "Khác", "variants": [{"id": 92, "title": "Default Title", "price": "200000"}]}
    )
    assert pkg_kg["category_code"] == "fresh_fruit" and pkg_kg["unit"] == "kg" and pkg_kg["net_content_value"] == "1"
    adapter.to_ingest_item(
        {
            "id": 3,
            "title": "Cam sành",
            "handle": "cam-sanh",
            "product_type": "Trái cây Việt Nam",
            "variants": [{"id": 30, "title": "Default Title", "price": "49000"}],
        }
    )


def test_yuthfarm_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "title": "Cam", "handle": "cam", "variants": [{"id": 10, "price": "49000"}]}]}),
        )

    with YuthFarmClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_yuthfarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
