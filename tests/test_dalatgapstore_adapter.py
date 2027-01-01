from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.dalatgapstore_adapter import DalatGapStoreAdapter
from fnb_supplier_api.connectors.dalatgapstore_client import DalatGapStoreClient
from fnb_supplier_api.scripts.refresh_dalatgapstore import main as refresh_main


def test_dalatgapstore_adapter_variants_and_nfc() -> None:
    adapter = DalatGapStoreAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    pls = adapter.to_raw_payloads_for_product(
        {
            "id": 25918623,
            "name": "Cá Hồi Fillet Na Uy (phần đuôi)",
            "product_type": "CÁ BIỂN",
            "vendor": "NK Na Uy",
            "url": "/ca-hoi-fillet",
            "variants": [
                {"id": 1, "title": "300g", "price": 218700.0},
                {"id": 2, "title": "kg", "price": 729000.0},
            ],
        }
    )
    assert len(pls) == 2
    assert pls[0]["category_code"] == "fresh_seafood"
    assert pls[0]["origin_country"] == "NO"
    assert pls[0]["brand"] is None
    assert pls[0]["unit"] == "pack" and pls[0]["net_content_value"] == "300"
    assert pls[0]["source"]["source_sku"] == "DGS-1"
    assert pls[1]["unit"] == "kg" and pls[1]["net_content_value"] == "1"
    assert pls[1]["source"]["source_sku"] == "DGS-2"
    adapter.to_ingest_item(
        {
            "id": 25918623,
            "name": "Bí Bơ Mật Baby",
            "product_type": "RAU A\u0306N HOA QUA\u0309",
            "vendor": "DalatGAP Store",
            "url": "/bi-bo",
            "variants": [{"id": 3, "title": "1kg", "price": 89000.0}],
        }
    )
    # Multi-kg -> pack, multipack -> total g, colliding merchant SKU ignored, Khoai Sọ -> fresh_vegetable
    chuoi = adapter.to_raw_payload(
        {"id": 7894319, "name": "Chuối Laba", "product_type": "TRÁI CÂY VIỆT NAM", "variants": [{"id": 19391607, "sku": "DUP", "title": "2kg", "price": 64000.0}]}
    )
    assert chuoi["unit"] == "pack" and chuoi["net_content_value"] == "2" and chuoi["source"]["source_sku"] == "DGS-19391607"
    ngucoc = adapter.to_raw_payload(
        {"id": 11332711, "name": "Ngũ Cốc Nguyên Chất", "product_type": "NGŨ CỐC", "variants": [{"id": 99, "sku": "DUP", "title": "12 gói x 22g", "price": 69000.0}]}
    )
    assert ngucoc["unit"] == "pack" and ngucoc["net_content_value"] == "264" and ngucoc["net_content_unit"] == "g"
    khoaiso = adapter.to_raw_payload(
        {"id": 22087787, "name": "Khoai Sọ Gọt Vỏ", "product_type": "HẠT", "variants": [{"id": 88, "title": "400g", "price": 41000.0}]}
    )
    assert khoaiso["category_code"] == "fresh_vegetable" and khoaiso["is_packaged"] is False
    heinz = adapter.to_raw_payload(
        {"id": 9949480, "name": "Tương Ớt Heinz", "product_type": "GIA VỊ", "content": "<p>Đóng chai tiện dụng</p>", "variants": [{"id": 77, "title": "300g", "price": 40000.0}]}
    )
    assert heinz["brand"] == "Heinz" and heinz["category_code"] == "sauce_condiment" and heinz["unit"] == "bottle"
    bap_my = adapter.to_raw_payload(
        {"id": 1, "name": "Bắp Mỹ", "product_type": "RAU ĂN HOA QUẢ", "variants": [{"id": 66, "title": "trái", "price": 15000.0}]}
    )
    assert bap_my["origin_country"] is None
    frozen = adapter.to_raw_payload(
        {"id": 2, "name": "Cồi Sò Điệp", "product_type": "CÁ BIỂN", "content": "Bảo quản đông lạnh", "variants": [{"id": 55, "title": "200g", "price": 139650.0}]}
    )
    assert frozen["category_code"] == "frozen_seafood_bulk"
    hat_sen = adapter.to_raw_payload(
        {"id": 206619, "name": "Hạt Sen", "product_type": "HẠT", "variants": [{"id": 44, "title": "200g", "price": 69000.0}]}
    )
    assert hat_sen["category_code"] == "fresh_vegetable" and hat_sen["is_packaged"] is False
    giam = adapter.to_raw_payload(
        {"id": 3, "name": "Giấm Táo Heinz", "product_type": "GIA VỊ", "content": "Xuất xứ: Mỹ", "variants": [{"id": 33, "title": "473ml", "price": 97000.0}]}
    )
    assert giam["category_code"] == "vinegar_cooking_wine" and giam["origin_country"] == "US" and giam["source"]["price_includes_vat"] is True


def test_dalatgapstore_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            content=json.dumps({"products": [{"id": 1, "name": "Bí", "variants": [{"id": 10, "price": 89000}]}]}),
        )

    with DalatGapStoreClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_dalatgapstore_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
