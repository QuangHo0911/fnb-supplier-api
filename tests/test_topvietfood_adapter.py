from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.topvietfood_adapter import TopVietFoodAdapter
from fnb_supplier_api.connectors.topvietfood_client import TopVietFoodAPIError, TopVietFoodClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_topvietfood import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _tvf_record(
    *,
    pid: int = 9624,
    name: str = "Thăn 67 nguyên cây (1kg)",
    sku: str = "01030102-1",
    price: str = "159000",
    short_desc: str = "Lõi thăn bò Ấn (mã 67) (Giá đã bao gồm VAT)",
    categories: list[dict] | None = None,
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": sku,
        "permalink": f"https://topvietfood.com/san-pham/p-{pid}/",
        "prices": {"price": price, "currency_code": "VND"},
        "short_description": short_desc,
        "description": "",
        "categories": categories if categories is not None else [{"id": 228, "name": "THỊT TRÂU"}],
        "brands": [],
    }


def test_topvietfood_client_fails_loudly_and_checks_total() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_tvf_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    with TopVietFoodClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1

    inc_handler = lambda _req: httpx.Response(200, json=[_tvf_record()], headers={"X-WP-Total": "5", "X-WP-TotalPages": "1"})
    with TopVietFoodClient(delay_sec=0.0, transport=httpx.MockTransport(inc_handler)) as c:
        with pytest.raises(TopVietFoodAPIError):
            c.fetch_region_products("DAD")

    err_handler = lambda _req: httpx.Response(503, text="down")
    with TopVietFoodClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(TopVietFoodAPIError):
            c.fetch_region_products("DAD")


def test_topvietfood_adapter_zero_fabrication_and_idempotent(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 3, 0, tzinfo=UTC)
    adapter = TopVietFoodAdapter(fetched_at=t1)

    # 1. Explicit "(Giá đã bao gồm VAT)" without % -> vat_rate stays None (zero fabrication!)
    p_vat = adapter.to_raw_payload(_tvf_record())
    assert p_vat["source"]["price_includes_vat"] is True
    assert p_vat["vat_rate"] is None
    assert p_vat["brand"] is None
    assert p_vat["unit"] == "kg" and p_vat["net_content_value"] == 1.0
    assert p_vat["origin_country"] == "IN"

    # 2. Branded zero-price item -> accepted with unit_price=None
    p_brand = adapter.to_raw_payload(
        _tvf_record(
            pid=8611,
            name="Ba chỉ heo Miratorg",
            sku="MIR-1",
            price="0",
            short_desc="",
            categories=[{"id": 225, "name": "THỊT HEO"}],
        )
    )
    assert p_brand["brand"] == "Miratorg"
    assert p_brand["source"]["raw_price"] is None
    assert p_brand["source"]["price_includes_vat"] is None

    # 3. Vietnamese "1 lạng" -> 100g
    p_lang = adapter.to_raw_payload(
        _tvf_record(pid=2435, name="Cá hồi Nauy cắt lát (1 lạng)", sku="1105001", price="34900", short_desc="", categories=[{"id": 230, "name": "CÁ-HẢI SẢN"}])
    )
    assert p_lang["unit"] == "pack" and p_lang["net_content_value"] == 100.0 and p_lang["net_content_unit"] == "g"
    assert p_lang["origin_country"] == "NO"

    # 4. Round 2 regressions: thái lát != TH, Bắp ngọt Mỹ grown in VN, multi-origin line -> None, weight range -> None
    p_thai = adapter.to_raw_payload(
        _tvf_record(pid=2344, name="Ba chỉ heo cắt dải (500gr)", sku="PVN237", price="79000", short_desc="cắt thái lát sẵn")
    )
    assert p_thai["origin_country"] is None

    p_corn = adapter.to_raw_payload(
        _tvf_record(pid=2489, name="Bắp ngọt Mỹ (1kg)", sku="PVN156", price="71000", short_desc="Bắp ngọt Mỹ được trồng tại Việt Nam dựa trên giống ngô ngọt của Mỹ.")
    )
    assert p_corn["origin_country"] == "VN"

    p_multi = adapter.to_raw_payload(
        _tvf_record(pid=4507, name="Ba chỉ heo có sườn Nga", sku="TVF-4507", price="0", short_desc="Xuất xứ: Nga, Brazil, EU, Canada, Mỹ Thương hiệu: Miratorg, VLMK, APK")
    )
    assert p_multi["origin_country"] is None and p_multi["brand"] is None

    p_rng = adapter.to_raw_payload(
        _tvf_record(pid=2374, name="Bắp hoa 60S (1-1.5kg)", sku="TVF-2374", price="0", short_desc="")
    )
    assert p_rng["net_content_value"] is None and p_rng["net_content_unit"] is None

    p_b_an = adapter.to_raw_payload(
        _tvf_record(pid=2376, name="Ba chỉ bò Ấn thái cuộn (500gr)", sku="TVF-2376", price="115000", short_desc="")
    )
    assert p_b_an["origin_country"] == "IN"

    p_tyson = adapter.to_raw_payload(_tvf_record(pid=8933, name="Má đùi gà Tyson", sku="TVF-8933", price="0", short_desc=""))
    assert p_tyson["brand"] == "Tyson"

    # Indian Ocean ("Ấn Độ Dương") must NOT match India ("IN")!
    p_ocean = adapter.to_raw_payload(
        _tvf_record(pid=2428, name="Cá cam (1kg)", sku="PVN203", price="93000", short_desc="vùng biển của Ấn Độ Dương hay Thái Bình Dương")
    )
    assert p_ocean["origin_country"] is None

    db_file = tmp_path / "tvf.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p_vat, p_brand, p_lang])
        assert r1.accepted_count == 3 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        vat_bulk = session.scalar(select(Offer).where(Offer.source_sku == "01030102-1"))
        assert vat_bulk is not None and vat_bulk.category_code == "frozen_meat_bulk" and vat_bulk.brand_status == "unbranded"
        brand_req = session.scalar(select(Offer).where(Offer.source_sku == "MIR-1"))
        assert brand_req is not None and brand_req.category_code == "frozen_meat" and brand_req.brand == "Miratorg"
        lang_bulk = session.scalar(select(Offer).where(Offer.source_sku == "1105001"))
        assert lang_bulk is not None and lang_bulk.category_code == "frozen_seafood_bulk"
        r2 = ingest_batch(session, [p_brand])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_topvietfood_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_tvf_record(pid=8611, price="0", name="Ba chỉ heo Miratorg", categories=[{"id": 225, "name": "THỊT HEO"}])], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = TopVietFoodClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(TopVietFoodClient, "__init__", patched_init)

    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
