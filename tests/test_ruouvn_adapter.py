from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.ruouvn_adapter import RuouvnAdapter
from fnb_supplier_api.connectors.ruouvn_client import RuouvnAPIError, RuouvnClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_ruouvn import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _rvn_sample() -> list[dict]:
    return [
        {"id": 1, "sku": "RV1", "name": "Rượu Macallan 18 Double Cask", "permalink": "https://ruouvn.com/m18/", "prices": {"price": "9500000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Macallan"}], "short_description": "Thương hiệu Rượu VN – Uống là Mê", "description": ""},
        {"id": 2, "sku": "RV2", "name": "Rượu Glenfiddich 12 Sherry Cask", "permalink": "https://ruouvn.com/gf12/", "prices": {"price": "1", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Glenfiddich"}], "short_description": "", "description": ""},
        {"id": 3, "sku": "RV3", "name": "Rượu Braes of Glenlivet 27 Năm", "permalink": "https://ruouvn.com/bg27/", "prices": {"price": "17780000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu The Glenlivet"}], "short_description": "", "description": "Dung tích: 700 ml"},
        {"id": 4, "sku": "", "name": "Rượu vang Senac Red Không Cồn", "permalink": "https://ruouvn.com/sr/", "prices": {"price": "139900", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Không Cồn"}], "short_description": "", "description": ""},
        {"id": 5, "sku": "RV5", "name": "Hộp quà An Khang 2027", "permalink": "https://ruouvn.com/hq/", "prices": {"price": "900000", "currency_minor_unit": 0}, "categories": [{"name": "Hộp Quà Tết"}], "short_description": "Thương hiệu Rượu VN", "description": ""},
        {"id": 6, "sku": "RV6", "name": "Rượu Vang Undurraga Cabernet", "permalink": "https://ruouvn.com/u/", "prices": {"price": "350000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Chile"}], "short_description": "", "description": "Thương hiệu: Undurraga Màu sắc: Vang đỏ"},
        {"id": 7, "sku": "RV7", "name": "Rượu vang Château Cos D'estournel 2018", "permalink": "https://ruouvn.com/ce/", "prices": {"price": "7000000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Pháp"}], "short_description": "", "description": ""},
        {"id": 8, "sku": "RV8", "name": "Vang Chile Toro De Piedra Cabernet Sauvignon", "permalink": "https://ruouvn.com/tdp/", "prices": {"price": "549000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Chile"}], "short_description": "Thương hiệu Rượu VN", "description": "Thương hiệu: Toro De Piedra Nhà sản xuất: Vina Requingua"},
        {"id": 9, "sku": "RV9", "name": "Rượu vang Bồ Đào Nha Montes De Lá Reserva", "permalink": "https://ruouvn.com/mdl/", "prices": {"price": "1190000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Bồ Đào Nha"}], "short_description": "", "description": ""},
        {"id": 10, "sku": "RV10", "name": "Rượu vang Rocca Amarone della Valpolicella", "permalink": "https://ruouvn.com/ra/", "prices": {"price": "1200000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Chile"}], "short_description": "", "description": "Xuất xứ: Ý"},
        {"id": 11, "sku": "RV11", "name": "Rượu Vang Pháp Château Cheval Blanc 2016", "permalink": "https://ruouvn.com/ccb/", "prices": {"price": "19000000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Pháp"}], "short_description": "", "description": ""},
        {"id": 12, "sku": "RV12", "name": "Vang Comte Senard Corton Grand Cru Clos des Meix Monopole", "permalink": "https://ruouvn.com/cs/", "prices": {"price": "4000000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Pháp"}], "short_description": "Thương hiệu Rượu VN – Uống là Mê", "description": "Thương hiệu: Domaine Comte Senard"},
        {"id": 13, "sku": "RV13", "name": "Rượu vang Pháp Château Daugay Saint-Émilion Grand Cru", "permalink": "https://ruouvn.com/cd/", "prices": {"price": "1500000", "currency_minor_unit": 0}, "categories": [], "short_description": "", "description": "Xuất xứ: Vang đỏ Pháp"},
    ]


def test_ruouvn_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json=_rvn_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with RuouvnClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1
        with pytest.raises(RuouvnAPIError):
            c.fetch_region_products("INVALID")
    with RuouvnClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(RuouvnAPIError):
            c.fetch_region_products("HCM")


def test_ruouvn_adapter_sp04_low_price_brands_vat_and_idempotency(tmp_path: Path) -> None:
    ad = RuouvnAdapter(region="HAN", fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    pls = [ad.to_raw_payload(r) for r in _rvn_sample()]
    assert pls[0]["brand"] == "Macallan" and pls[0]["source"]["price_includes_vat"] is None and pls[0]["source"]["raw_price"] == "9500000"
    # Corrupted admin truncated price (1 ₫) must NOT be ingested or multiplied.
    assert pls[1]["brand"] == "Glenfiddich" and pls[1]["source"]["raw_price"] is None
    assert pls[2]["brand"] == "Braes of Glenlivet" and pls[2]["net_content_value"] == "700" and pls[2]["net_content_unit"] == "ml"
    assert pls[3]["category_code"] == "beverage_rtd" and pls[3]["brand"] == "Senac" and pls[3]["source"]["source_sku"] == "RVN-4"
    # Retailer self-label "Rượu VN" must NOT leak as brand -> quarantined BRAND_REQUIRED.
    assert pls[4]["brand"] is None and pls[4]["unit"] == "box"
    assert pls[5]["brand"] == "Undurraga"
    assert pls[6]["brand"] == "Château Cos d'Estournel"
    assert pls[7]["brand"] == "Toro De Piedra"
    assert pls[8]["brand"] == "Montes De Lá" and pls[8]["origin_country"] == "PT"
    assert pls[9]["origin_country"] == "IT"
    assert pls[10]["brand"] == "Chateau Cheval Blanc"
    assert pls[11]["brand"] == "Domaine Comte Senard"
    assert pls[12]["origin_country"] == "FR"

    db_file = tmp_path / "rvn.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, pls)
        assert r1.accepted_count == 11 and r1.quarantined_count == 2
        r2 = ingest_batch(session, pls)
        assert r2.accepted_count == 0 and r2.updated_count == 11
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 11
    engine.dispose()


def test_ruouvn_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json=_rvn_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = RuouvnClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(RuouvnClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
