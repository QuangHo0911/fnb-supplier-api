from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.tamvietsupply_adapter import TamVietSupplyAdapter
from fnb_supplier_api.connectors.tamvietsupply_client import TamVietSupplyAPIError, TamVietSupplyClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_tamvietsupply import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _parent_simple() -> dict:
    return {
        "id": 7251,
        "type": "simple",
        "name": "Nước Xả Vải Công Nghiệp – KongKam Hương Bông Ấm",
        "sku": "",
        "permalink": "https://tamvietsupply.vn/product/kongkam/",
        "prices": {"price": "1200000"},
        "short_description": "Quy cách: Can 20 lít<br>Xuất xứ: Hàn Quốc<br>Nhà sản xuất: HB Global Co., Ltd.",
        "description": "",
        "categories": [{"id": 1, "name": "Chất tẩy ngành giặt là"}],
    }


def _parent_var() -> dict:
    return {
        "id": 2005,
        "type": "variable",
        "name": "Bột tẩy trắng vải màu Ultra Light – Tâm Việt Supply",
        "sku": "",
        "permalink": "https://tamvietsupply.vn/product/ultra-light/",
        "prices": {"price": "1950000"},
        "short_description": "Quy cách: Can 20kg<br>Xuất xứ: UltraChem Korea – Hàn Quốc",
        "description": "",
        "categories": [{"id": 1, "name": "Chất tẩy ngành giặt là"}],
    }


def _variation() -> dict:
    return {
        "id": 2008,
        "parent": 2005,
        "type": "variation",
        "sku": "UCLLIGH",
        "variation": "Trọng lượng: Can 20kg (18.75L)",
        "permalink": "https://tamvietsupply.vn/product/ultra-light/?attribute_pa_trong-luong=can-20kg",
        "prices": {"price": "1950000"},
    }


def test_tamvietsupply_client_fails_loudly_and_regions() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[_variation()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_parent_simple(), _parent_var()], headers={"X-WP-Total": "2", "X-WP-TotalPages": "1"})

    with TamVietSupplyClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_catalog("HAN") == (0, [], [])
        assert c.fetch_region_catalog("DAD") == (0, [], [])
        tot, parents, vars_ = c.fetch_region_catalog("HCM")
        assert tot == 2 and len(parents) == 2 and len(vars_) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with TamVietSupplyClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(TamVietSupplyAPIError):
            c.fetch_region_catalog("HCM")


def test_tamvietsupply_adapter_powder_liquid_origin_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    adapter = TamVietSupplyAdapter(fetched_at=t1)
    payloads = adapter.to_raw_payloads_for_catalog([_parent_simple(), _parent_var()], [_variation()])
    assert len(payloads) == 2

    p_simple = payloads[0]
    assert p_simple["brand"] == "KongKam"
    assert p_simple["origin_country"] == "KR"
    assert p_simple["unit"] == "pail" and p_simple["net_content_value"] == 20.0 and p_simple["net_content_unit"] == "l"
    assert p_simple["source"]["price_includes_vat"] is None

    p_powder = payloads[1]
    assert p_powder["brand"] == "UltraChem Korea"
    assert p_powder["origin_country"] == "KR"
    assert p_powder["unit"] == "pail" and p_powder["net_content_value"] == 20.0 and p_powder["net_content_unit"] == "kg"
    assert p_powder["source"]["source_sku"] == "UCLLIGH"

    # HG-ORIGIN-01: fragrance from USA, manufactured by Ultrachem Korea -> KR!
    p_chem = {
        **_parent_var(),
        "id": 2018,
        "name": "Nước xịt thơm Chemfra",
        "short_description": "Xuất xứ : Hương liệu nhập khẩu từ USA, sản xuất bởi Ultrachem Korea",
        "description": "Nhà sản xuất: UltraChem Korea",
    }
    res_chem = adapter.to_raw_payloads_for_catalog([p_chem], [{**_variation(), "id": 2021, "parent": 2018, "variation": "Trọng lượng: Can 5L"}])[0]
    assert res_chem["origin_country"] == "KR"
    assert res_chem["brand"] == "UltraChem Korea"
    assert res_chem["net_content_value"] == 5.0 and res_chem["net_content_unit"] == "l"

    # Cross-reference leak guard: "thay vì KongKam" in body must NOT overwrite "Nhà sản xuất: Korea Ultra Chem"
    p_xref = {
        **_parent_var(),
        "id": 3517,
        "name": "Ultra Grease — Chất Tẩy Dầu Mỡ",
        "short_description": "Nhà sản xuất: Korea Ultra Chem — Hàn Quốc",
        "description": "Nên dùng thay vì KongKam Softener.",
    }
    res_xref = adapter.to_raw_payloads_for_catalog([p_xref], [{**_variation(), "id": 3552, "parent": 3517, "sku": "UCLGRES"}])[0]
    assert res_xref["brand"] == "UltraChem Korea"

    # Zero-fabrication origin guard: "Korea" ONLY in brand name "Ultra Chem Korea" must NOT emit origin="KR"
    p_no_org = {
        **_parent_var(),
        "id": 2072,
        "name": "Chất tẩy sàn Ultra Pearl Strip",
        "short_description": "Sản phẩm từ Ultra Chem Korea uy tín.",
        "description": "",
    }
    res_no_org = adapter.to_raw_payloads_for_catalog([p_no_org], [{**_variation(), "id": 2074, "parent": 2072, "sku": "UCLPETRIP"}])[0]
    assert res_no_org["brand"] == "UltraChem Korea" and res_no_org["origin_country"] is None and res_no_org["origin_region"] is None

    # Goodmaid 20L override over generic reused Woo variation "Can 20kg (18.75L)"
    p_gm = {
        **_parent_var(),
        "id": 3845,
        "name": "Extra Soft",
        "short_description": "Dung tích: 20 Lít (can công nghiệp). Nhà sản xuất: Goodmaid Chemicals (Malaysia)",
        "description": "",
    }
    res_gm = adapter.to_raw_payloads_for_catalog([p_gm], [{**_variation(), "id": 3853, "parent": 3845, "sku": "GOOEXSOF"}])[0]
    assert res_gm["brand"] == "Goodmaid PRO" and res_gm["origin_country"] == "MY" and res_gm["net_content_value"] == 20.0 and res_gm["net_content_unit"] == "l"

    db_file = tmp_path / "tvs.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 2 and r1.quarantined_count == 0
        offer = session.scalar(select(Offer).where(Offer.source_sku == "UCLLIGH"))
        assert offer is not None and offer.source_raw_price == Decimal("1950000") and offer.unit_price is None
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_tamvietsupply_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[_variation()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_parent_simple(), _parent_var()], headers={"X-WP-Total": "2", "X-WP-TotalPages": "1"})

    orig = TamVietSupplyClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(TamVietSupplyClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM,HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
