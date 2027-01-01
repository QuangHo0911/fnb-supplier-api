from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.rautuoi247_adapter import RauTuoi247Adapter
from fnb_supplier_api.connectors.rautuoi247_client import RauTuoi247Client
from fnb_supplier_api.scripts.refresh_rautuoi247 import main as refresh_main


def test_rautuoi247_adapter_variants_and_ranges() -> None:
    adapter = RauTuoi247Adapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pls = adapter.to_raw_payloads_for_product(
        {
            "id": 68379196,
            "name": "Bao tử heo tươi 1 bộ 600-850g",
            "product_type": "Thịt Heo-Nội tạng",
            "vendor": "Chợ Đầu Mối",
            "url": "/thit-heo-bao-tu-heo-tuoi-600-850g",
            "variants": [{"id": 184268530, "title": "Default Title", "price": 155000.0, "sku": None}],
        }
    )
    assert len(pls) == 1
    p = pls[0]
    assert p["category_code"] == "fresh_meat"
    assert p["brand"] is None
    assert p["net_content_value"] is None  # range 600-850g must not fabricate exact weight
    assert p["unit"] == "pcs"
    assert p["source"]["raw_price"] == 155000
    assert p["source"]["price_includes_vat"] is None

    # Multi-variant must parse variant title FIRST, not base product name
    mv = adapter.to_raw_payloads_for_product(
        {
            "id": 1,
            "name": "Đậu que vườn ngon (100gr)",
            "product_type": "Rau xanh",
            "url": "/dau-que",
            "variants": [
                {"id": 10, "title": "100gr", "price": 8000.0},
                {"id": 11, "title": "500gr", "price": 39000.0},
                {"id": 12, "title": "1000gr", "price": 78000.0},
            ],
        }
    )
    assert [x["net_content_value"] for x in mv] == ["100", "500", "1000"]

    # Approx weight ("khoảng" / "~") must NOT claim exact weight or per-kg unit
    ap = adapter.to_raw_payloads_for_product(
        {
            "id": 2,
            "name": "Giò heo trước tươi ~1.6kg",
            "product_type": "Thịt Heo-Xương",
            "url": "/gio-heo",
            "variants": [{"id": 20, "title": "Default Title", "price": 320000.0}],
        }
    )[0]
    assert ap["unit"] == "pcs" and ap["net_content_value"] is None
    ap2 = adapter.to_raw_payloads_for_product(
        {
            "id": 3,
            "name": "Quả Bí Xanh (khoảng 1kg)",
            "product_type": "Củ Quả",
            "url": "/bi-xanh",
            "variants": [{"id": 30, "title": "Default Title", "price": 17000.0}],
        }
    )[0]
    assert ap2["unit"] == "pcs" and ap2["net_content_value"] is None
    adapter.to_ingest_item(
        {
            "id": 68379196,
            "name": "Ba rọi heo tươi 300g",
            "product_type": "Thịt Heo tươi",
            "url": "/ba-roi",
            "variants": [{"id": 1, "title": "Default Title", "price": 66000.0, "sku": None}],
        }
    )


def test_rautuoi247_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "name": "Cải ngọt", "variants": [{"id": 10, "price": 15000}]}]}),
        )

    with RauTuoi247Client(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_rautuoi247_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
