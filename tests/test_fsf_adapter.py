from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.fsf_adapter import FsfAdapter
from fnb_supplier_api.connectors.fsf_client import FsfClient
from fnb_supplier_api.scripts.refresh_fsf import main as refresh_main


def test_fsf_adapter_variants_and_categories() -> None:
    adapter = FsfAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pls = adapter.to_raw_payloads_for_product(
        {
            "id": 1061967020,
            "title": "Cam vàng nhập khẩu - 1kg",
            "handle": "cam-vang-nhap-khau",
            "product_type": "1.2 Trái Cây Ngoại",
            "vendor": "FS Hồ Chí Minh",
            "variants": [
                {"id": 1, "title": "Cam vàng nhập khẩu - 1kg", "price": "54400"},
                {"id": 2, "title": "Cam vàng nhập khẩu - 3kg (sỉ)", "price": "143700"},
            ],
        }
    )
    assert len(pls) == 2
    assert pls[0]["product_name"] == "Cam vàng nhập khẩu - 1kg"
    assert pls[0]["unit"] == "kg" and pls[0]["net_content_value"] == "1"
    assert pls[0]["brand"] is None
    assert pls[1]["unit"] == "pack" and pls[1]["net_content_value"] == "3"
    assert pls[0]["source"]["source_sku"] == "FSF-1"

    egg = adapter.to_raw_payloads_for_product(
        {
            "id": 1076468855,
            "title": "Trứng bắc thảo - 1 trứng",
            "handle": "trung-bac-thao",
            "product_type": "Khác",
            "variants": [
                {"id": 10, "title": "1 quả", "price": "6800"},
                {"id": 11, "title": "10 quả", "price": "63800"},
            ],
        }
    )
    assert egg[0]["category_code"] == "pickled_preserved" and egg[0]["unit"] == "pcs" and egg[0]["net_content_value"] is None
    bap = adapter.to_raw_payload(
        {
            "id": 1046448716,
            "title": "Bắp Mỹ - 1 trái",
            "handle": "bap-my",
            "product_type": "2.2 Rau hoa",
            "body_html": "* Xuất xứ : Việt Nam * Quy cách : 1 trái Bắp Mỹ",
            "variants": [{"id": 22, "title": "Default Title", "price": "11500"}],
        }
    )
    assert bap["origin_country"] == "VN"
    season = adapter.to_raw_payload(
        {
            "id": 1078602996,
            "title": "Hộp Season 3 - 500g",
            "handle": "hop-season-3",
            "product_type": "Khác",
            "variants": [{"id": 33, "title": "Default Title", "price": "75700"}],
        }
    )
    assert season["category_code"] == "fresh_fruit" and season["unit"] == "box" and season["net_content_value"] == "500"
    ichiban = adapter.to_raw_payload(
        {
            "id": 1055745648,
            "title": "Đậu hũ trứng Ichiban - cây 140g",
            "handle": "dau-hu-ichiban",
            "product_type": "2.5 Gia vị",
            "variants": [{"id": 44, "title": "Default Title", "price": "13600"}],
        }
    )
    assert ichiban["brand"] == "Ichiban" and ichiban["category_code"] == "other_packaged"
    nho = adapter.to_raw_payload(
        {
            "id": 999,
            "title": "Nho đen ngón tay - 500g",
            "handle": "nho-den",
            "product_type": "1.2 Trái Cây Ngoại",
            "variants": [{"id": 55, "title": "TPHCM", "price": "79900"}],
        }
    )
    assert nho["unit"] == "pack" and nho["net_content_value"] == "500"
    adapter.to_ingest_item(
        {
            "id": 1078603027,
            "title": "Su su gọt vỏ cắt thái lát - 500g",
            "handle": "su-su",
            "product_type": "Khác",
            "variants": [{"id": 99, "title": "Default Title", "price": "16200"}],
        }
    )


def test_fsf_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "title": "Su su", "handle": "su-su", "variants": [{"id": 10, "price": "16200"}]}]}),
        )

    with FsfClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_fsf_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
