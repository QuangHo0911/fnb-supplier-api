from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.nambonmua_adapter import NamBonMuaAdapter, is_nambonmua_non_fnb
from fnb_supplier_api.connectors.nambonmua_client import NamBonMuaClient
from fnb_supplier_api.scripts.refresh_nambonmua import main as refresh_main


def test_nambonmua_adapter_and_scope() -> None:
    adapter = NamBonMuaAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pl = adapter.to_raw_payload(
        {
            "id": 1,
            "title": "Đông Trùng Hạ Thảo - Tiêu chuẩn 50 gram",
            "handle": "dtht",
            "product_type": "Trà Nấm Thảo Mộc",
            "vendor": "BQL Làng Nấm Bốn Mùa",
            "variants": [{"id": 10, "title": "18.5x9.5x9.5 cm", "price": "440000"}],
        }
    )
    assert pl["category_code"] == "other_packaged" and pl["brand"] == "Làng Nấm Bốn Mùa"
    assert pl["unit"] == "pack" and pl["net_content_value"] == "50" and pl["net_content_unit"] == "g"
    assert pl["source"]["source_sku"] == "NBM-10"
    assert is_nambonmua_non_fnb("Phôi Nấm Mối Đen", "Phôi nấm") is True
    assert is_nambonmua_non_fnb("Meo Giống Nấm Rơm", "Khác") is True
    assert is_nambonmua_non_fnb("Nấm Rơm Tươi", "Nấm tươi - 100% Hữu cơ") is False
    fresh = adapter.to_raw_payload(
        {
            "id": 2,
            "title": "Nấm Rơm Tươi Loại 1",
            "handle": "nr",
            "product_type": "Nấm tươi - 100% Hữu cơ",
            "variants": [{"id": 20, "title": "Default Title / 1 Kg", "price": "150000"}],
        }
    )
    assert fresh["category_code"] == "fresh_mushroom" and fresh["unit"] == "kg" and fresh["net_content_value"] == "1"
    adapter.to_ingest_item(
        {
            "id": 3,
            "title": "Nấm Hương Tươi",
            "handle": "nh",
            "product_type": "Khác",
            "variants": [{"id": 30, "title": "200Gr", "price": "50000"}],
        }
    )


def test_nambonmua_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "title": "Nấm", "handle": "nam", "variants": [{"id": 10, "price": "50000"}]}]}),
        )

    with NamBonMuaClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_nambonmua_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
