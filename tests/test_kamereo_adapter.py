from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.kamereo_adapter import KamereoAdapter
from fnb_supplier_api.connectors.kamereo_client import KamereoAPIError, KamereoClient
from fnb_supplier_api.db import (
    Base,
    Offer,
    OfferPriceHistory,
    create_db_engine,
    create_session_factory,
    seed_starter_categories,
)
from fnb_supplier_api.scripts.refresh_kamereo import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _sample_record(
    *,
    pid: str = "prod-1",
    sku: str = "GRO289",
    name: str = "[Bao] Gạo ST25 Plus Neptune 5kg x 5 Gói",
    uom: str = "SACK",
    base_unit: float = 5,
    net_unit: float = 5,
    net_uom: str = "NET_KILOGRAM",
    price_excl: int = 679000,
    vat: int = 5,
    parent_cat: str = "Gạo, Mì, Đồ Khô",
    child_cat: str = "Gạo",
    origin: str = "Vietnam",
) -> dict:
    return {
        "id": pid,
        "supplierInternalCode": sku,
        "name": name,
        "uom": uom,
        "baseUnit": base_unit,
        "netUnit": net_unit,
        "netUom": net_uom,
        "price": round(price_excl * (1 + vat / 100)),
        "priceV2": {"price": price_excl, "originalPrice": price_excl, "vat": vat, "vatIncluded": False},
        "category": {"name": child_cat, "nameLocal": child_cat, "parent": {"name": parent_cat, "nameLocal": parent_cat}},
        "origin": origin,
        "inStock": True,
        "supplier": {"id": 654, "name": "KAMEREO"},
    }


def test_kamereo_client_sends_x_custom_header_and_fails_loudly() -> None:
    seen_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("X-CustomHeader"))
        rc = request.headers.get("X-CustomHeader")
        if rc == "DAD":
            return httpx.Response(200, json={"data": {"productSearch": None}})
        price = 91000 if rc == "HN" else 95000
        return httpx.Response(
            200,
            json={
                "data": {
                    "productSearch": {
                        "totalResults": 1,
                        "totalPage": 1,
                        "data": [_sample_record(pid="a389", sku="A389", price_excl=price)],
                    }
                }
            },
        )

    with KamereoClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as client:
        total_hcm, hcm = client.fetch_region_products("HCM")
        total_hn, hn = client.fetch_region_products("HN")
        total_dad, dad = client.fetch_region_products("DAD")

    assert seen_headers == ["HCM", "HN", "DAD"]
    assert total_hcm == 1 and hcm[0]["priceV2"]["price"] == 95000
    assert total_hn == 1 and hn[0]["priceV2"]["price"] == 91000
    assert total_dad == 0 and dad == []

    # Fails loudly on HTTP 500 or GraphQL errors
    err_transport = httpx.MockTransport(lambda _req: httpx.Response(500, text="boom"))
    with KamereoClient(delay_sec=0.0, transport=err_transport) as client:
        with pytest.raises(KamereoAPIError):
            client.fetch_region_products("HCM")

    gql_err = httpx.MockTransport(lambda _req: httpx.Response(200, json={"errors": [{"message": "bad query"}]}))
    with KamereoClient(delay_sec=0.0, transport=gql_err) as client:
        with pytest.raises(KamereoAPIError):
            client.fetch_region_products("HCM")


def test_kamereo_adapter_units_decimal_brands_and_idempotent_refresh(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 1, 0, tzinfo=UTC)
    t2 = datetime(2026, 12, 30, 2, 0, tzinfo=UTC)

    sitemap = {"GRO289": "https://kamereo.vn/products/bao-gao-st25-plus-neptune-5kg-x-5-goi-GRO289"}
    adapter_hcm = KamereoAdapter(region_code="HCM", sitemap_urls=sitemap, fetched_at=t1)
    adapter_hn = KamereoAdapter(region_code="HN", sitemap_urls={}, fetched_at=t1)

    items = [
        # 25kg sack Neptune (branded)
        adapter_hcm.to_raw_payload(
            _sample_record(),
            {"brand": {"name": "Neptune"}, "origin": "Vietnam", "nameLocal": {"vi": "[Bao] Gạo ST25 Plus Neptune 5kg x 5 Gói"}},
        ),
        # New unit PAIL + oil (branded)
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p2", sku="OIL25", name="Dầu Cái Lân 25kg", uom="PAIL", base_unit=1, net_unit=25,
                net_uom="NET_KILOGRAM", price_excl=900000, vat=8, parent_cat="Sốt, Gia Vị", child_cat="Dầu Ăn",
            ),
            {"brand": {"name": "Cái Lân"}, "origin": "Vietnam"},
        ),
        # New units BLOCK, ROLL, SET + Option A non-food categories
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p3", sku="BLK1", name="Bơ Lạt Tấm Anchor 1kg", uom="BLOCK", base_unit=1, net_unit=1,
                net_uom="NET_KILOGRAM", price_excl=250000, vat=8, parent_cat="Bơ Sữa", child_cat="Bơ",
            ),
            {"brand": {"name": "Anchor"}, "origin": "New Zealand"},
        ),
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p4", sku="ROL1", name="Màng Bọc Thực Phẩm EUFood", uom="ROLL", base_unit=1, net_unit=1,
                net_uom="NET_INVALID", price_excl=120000, vat=8, parent_cat="Tiện Ích Nhà Bếp", child_cat="Đồ Dùng Bếp",
            ),
            {"brand": {"name": "EUFood"}, "origin": "Vietnam"},
        ),
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p5", sku="SET1", name="Bộ Bấm Kim Thiên Long", uom="SET", base_unit=1, net_unit=1,
                net_uom="NET_INVALID", price_excl=45000, vat=8, parent_cat="Tiện Ích Nhà Bếp", child_cat="Văn Phòng Phẩm",
            ),
            {"brand": {"name": "Thiên Long"}, "origin": "Vietnam"},
        ),
        # Unbranded pureed herb -> fresh_herb OPTIONAL passes!
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p6", sku="HRB1", name="Hành Tím Xay", uom="PACK", base_unit=1, net_unit=500,
                net_uom="NET_GRAM", price_excl=25000, vat=5, parent_cat="Trái Cây, Rau Củ", child_cat="Nguyên Liệu Xay Nhuyễn",
            ),
            {"brand": None, "origin": "Vietnam"},
        ),
        # K208 HN exact unrounded Decimal total_price = 15000.3
        adapter_hn.to_raw_payload(
            _sample_record(
                pid="p7", sku="K208", name="Ớt Chuông Đỏ Đà Lạt 200g", uom="PACK", base_unit=1, net_unit=200,
                net_uom="NET_GRAM", price_excl=14286, vat=5, parent_cat="Trái Cây, Rau Củ", child_cat="Rau Củ Tươi",
            ),
            {"brand": None, "origin": "Vietnam"},
        ),
        # House brand Kamereo
        adapter_hcm.to_raw_payload(
            _sample_record(
                pid="p8", sku="KMR1", name="Khăn Giấy Kamereo", uom="PACK", base_unit=1, net_unit=1,
                net_uom="NET_INVALID", price_excl=15000, vat=8, parent_cat="Tiện Ích Nhà Bếp", child_cat="Giấy Cuộn & Hộp Đựng",
            ),
            {"brand": {"name": "Kamereo"}, "origin": "Vietnam"},
        ),
    ]

    db_file = tmp_path / "sync.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    sf = create_session_factory(engine)
    with sf() as session:
        assert seed_starter_categories(session) == 45
        r1 = ingest_batch(session, items)
        assert r1.accepted_count == 8 and r1.quarantined_count == 0

        gro = session.scalar(select(Offer).where(Offer.source_sku == "GRO289"))
        assert gro is not None and gro.net_content_value == 25.0 and gro.net_content_unit == "kg"
        k208 = session.scalar(select(Offer).where(Offer.source_sku == "K208"))
        assert k208 is not None and str(k208.total_price) == "15000.3"
        kmr = session.scalar(select(Offer).where(Offer.source_sku == "KMR1"))
        assert kmr is not None and kmr.brand_status == "house_brand" and kmr.category_code == "kitchen_consumable"

        # Second refresh with same prices at t2 -> updated=8, accepted=0, NO extra history rows!
        adapter_hcm_2 = KamereoAdapter(region_code="HCM", sitemap_urls=sitemap, fetched_at=t2)
        item_same = adapter_hcm_2.to_raw_payload(
            _sample_record(),
            {"brand": {"name": "Neptune"}, "origin": "Vietnam"},
        )
        r2 = ingest_batch(session, [item_same])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 8
    engine.dispose()


def test_refresh_cli_dry_run_does_not_create_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("sitemap.xml"):
            xml = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://kamereo.vn/products/x-GRO289</loc></url></urlset>'
            return httpx.Response(200, content=xml)
        payload = json.loads(request.content.decode())
        if "batchProducts" in payload.get("query", ""):
            return httpx.Response(200, json={"data": {"p0": {"id": "p1", "supplierInternalCode": "GRO289", "origin": "Vietnam", "brand": {"name": "Neptune"}, "nameLocal": {"vi": "[Bao] Gạo Neptune"}, "category": {"nameLocal": "Gạo", "parent": {"nameLocal": "Gạo, Mì, Đồ Khô"}}}}})
        return httpx.Response(200, json={"data": {"productSearch": {"totalResults": 1, "totalPage": 1, "data": [_sample_record(pid="p1")]}}})

    orig_init = KamereoClient.__init__

    def patched_init(self, *args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(fake_handler)
        kwargs["delay_sec"] = 0.0
        orig_init(self, *args, **kwargs)

    monkeypatch.setattr(KamereoClient, "__init__", patched_init)
    target_db = tmp_path / "should_not_exist.db"
    code = refresh_main(["--regions", "HCM,DAD", "--db-url", f"sqlite:///{target_db}", "--dry-run"])
    assert code == 0
    assert not target_db.exists()
