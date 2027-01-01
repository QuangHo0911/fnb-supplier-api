from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.vinfruits_adapter import VinFruitsAdapter
from fnb_supplier_api.connectors.vinfruits_client import VinFruitsClient
from fnb_supplier_api.scripts.refresh_vinfruits import main as refresh_main


def test_vinfruits_adapter_variants_and_origin() -> None:
    adapter = VinFruitsAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    row = {
        "id": 73627,
        "type": "variable",
        "name": "Giỏ Trái Cây Yêu Thương",
        "permalink": "https://vinfruits.com/gio/",
        "categories": [{"name": "Giỏ Quà Trái Cây"}, {"name": "Trái cây Mỹ"}],
        "short_description": "Xuất hóa đơn VAT cho doanh nghiệp.",
        "_variations_detail": [
            {"id": 74976, "parent": 73627, "variation": "Quy Cách: 1KG", "prices": {"price": "500000", "currency_minor_unit": 0}},
            {"id": 74977, "parent": 73627, "variation": "Quy Cách: Khay 2Kg", "prices": {"price": "950000", "currency_minor_unit": 0}},
        ],
    }
    pls = adapter.expand_product(row)
    assert len(pls) == 2
    assert pls[0]["source"]["source_sku"] == "VF-74976"
    # Multi-origin gift baskets stay origin_country=None & unit=pcs!
    assert pls[0]["origin_country"] is None
    assert (pls[0]["unit"], pls[0]["net_content_value"], pls[0]["net_content_unit"]) == ("pcs", "1", "kg")
    assert (pls[1]["unit"], pls[1]["net_content_value"], pls[1]["net_content_unit"]) == ("pcs", "2", "kg")
    assert pls[0]["source"]["price_includes_vat"] is None

    # Title origin beats conflicting Woo category!
    dz = adapter.to_raw_payload({"id": 69989, "type": "simple", "name": "Táo Dazzle New Zealand", "categories": [{"name": "Trái cây Nhật Bản"}], "prices": {"price": "200000"}})
    assert dz["origin_country"] == "NZ"

    # Dried nuts, brands, house brand, Sweet Box
    nt = adapter.to_raw_payload({"id": 70531, "type": "simple", "name": "Hạt Dẻ Cười", "categories": [{"name": "Hạt sấy khô"}], "prices": {"price": "190000"}})
    assert nt["category_code"] == "dried_legume_nut" and nt["is_packaged"] is True
    sv = adapter.to_raw_payload({"id": 70012, "type": "simple", "name": "Nho Khô Vàng Sunview", "categories": [{"name": "Trái cây khô"}], "prices": {"price": "155000"}})
    assert sv["brand"] == "Sunview Raisins" and sv["category_code"] == "other_packaged"
    vf = adapter.to_raw_payload({"id": 72674, "type": "simple", "name": "Mít Sấy Giòn", "categories": [{"name": "Trái cây khô"}], "short_description": "Sản phẩm thương hiệu VinFruits", "prices": {"price": "55000"}})
    assert vf["brand"] == "VinFruits" and vf["brand_status"] == "house_brand"
    sb = adapter.to_raw_payload({"id": 73552, "type": "simple", "name": "Sweet Box Tình Yêu 8/3", "categories": [{"name": "GIFT BOX"}], "prices": {"price": "850000"}})
    assert sb["unit"] == "box"


def test_vinfruits_client_fetches_variations() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 74976, "parent": 73627, "variation": "Quy Cách: 1KG", "prices": {"price": "500000"}}]))
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 73627, "type": "variable", "name": "Giỏ", "prices": {"price": "0"}}]))

    with VinFruitsClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items[0]["_variations_detail"]) == 1


def test_vinfruits_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
