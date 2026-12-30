from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.redapron_adapter import RedapronAdapter, is_redapron_non_fnb
from fnb_supplier_api.connectors.redapron_client import RedapronAPIError, RedapronClient
from fnb_supplier_api.db import Base, IngestionQuarantine, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts._scope_guard import record_non_fnb_discards
from fnb_supplier_api.scripts.refresh_redapron import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _ra_sample() -> list[dict]:
    return [
        {"id": 1, "handle": "chateau-d-yquem-375", "title": "Chateau d'Yquem, Sauternes, 37.5cl", "product_type": "Rượu vang ngọt", "vendor": "Chateau d'Yquem", "body_html": "<p>XUẤT XỨ: Bordeaux, Pháp</p>", "variants": [{"id": 11, "title": "Default Title", "sku": "0900001", "price": "5900000"}]},
        {"id": 2, "handle": "chateau-d-yquem-750", "title": "Château d Yquem, Sauternes 2018", "product_type": "Rượu vang ngọt", "vendor": "Château d Yquem", "body_html": "", "variants": [{"id": 12, "title": "Default Title", "sku": "0900002", "price": "12000000"}]},
        {"id": 3, "handle": "box-2btls", "title": "Hộp da xanh 2 chai kèm phụ kiện (Chỉ bán kèm rượu)", "product_type": "Hộp quà", "vendor": "Red Apron", "body_html": "", "variants": [{"id": 13, "title": "Default Title", "sku": "BOX2", "price": "200000"}]},
        {"id": 4, "handle": "voucher-1m", "title": "E-Gift Voucher 1.000.000 VND", "product_type": "Sản phẩm khác", "vendor": "Red Apron", "body_html": "", "variants": [{"id": 14, "title": "Default Title", "sku": "GC1M", "price": "1000000"}]},
        {"id": 5, "handle": "combo-dinner", "title": "Combo rượu vang - Dinner For Two", "product_type": "Combo rượu vang", "vendor": "Mix Brands", "body_html": "", "variants": [{"id": 15, "title": "Default Title", "sku": "CMB1", "price": "1650000"}]},
        {"id": 6, "handle": "luxardo-cherries", "title": "Luxardo Candied Cherries In Marasca Cherry Syrup, Glass Jar of 400G", "product_type": "Sản phẩm khác", "vendor": "Luxardo", "body_html": "", "variants": [{"id": 16, "title": "Default Title", "sku": "LUX400", "price": "690000"}]},
        {"id": 7, "handle": "clement-sirop", "title": "Clement, Sucre de Canne Sirop, Martinique", "product_type": "Sản phẩm khác", "vendor": "Rhum Clement", "body_html": "", "variants": [{"id": 17, "title": "Default Title", "sku": "CLM1", "price": "420000"}]},
    ]


def test_redapron_client_fails_loudly_and_regions() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        pg = req.url.params.get("page", "1")
        return httpx.Response(200, json={"products": _ra_sample()[:2] if pg == "1" else []})

    with RedapronClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 2 and len(items) == 2
        with pytest.raises(RedapronAPIError):
            c.fetch_region_products("SGN_BAD")
    with RedapronClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(RedapronAPIError):
            c.fetch_region_products("HCM")


def test_redapron_adapter_brands_volumes_scope_and_idempotency(tmp_path: Path) -> None:
    ad = RedapronAdapter(region="HAN", fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    keep, disc = [], []
    for row in _ra_sample():
        pls = ad.to_raw_payloads_for_product(row)
        (disc if is_redapron_non_fnb(row["title"], row["product_type"]) else keep).extend(pls)
    assert len(disc) == 2 and {d["source"]["source_sku"] for d in disc} == {"BOX2", "GC1M"}
    # Internal brand canonicalization + cl->ml + explicit origin
    assert keep[0]["brand"] == "Château d'Yquem" and keep[1]["brand"] == "Château d'Yquem"
    assert keep[0]["net_content_value"] == "375" and keep[0]["net_content_unit"] == "ml"
    assert keep[0]["origin_country"] == "FR"
    assert keep[1]["net_content_value"] is None and keep[1]["origin_country"] is None
    assert keep[2]["brand"] is None  # Mix Brands -> BRAND_REQUIRED pending
    assert keep[3]["category_code"] == "canned_veg_fruit" and keep[3]["unit"] == "jar" and keep[3]["net_content_value"] == "400"
    assert keep[4]["category_code"] == "syrup_puree" and keep[4]["origin_country"] == "FR"
    assert keep[0]["source"]["price_includes_vat"] is True

    # Round 2 regressions: VAT incl, œ ligature, Sasicaia, HG-BRAND-07, Bottega 0, combo pack, Franken-record
    r2 = [
        {"id": 20, "handle": "sasicaia", "title": "Tenuta San Guido, Sassicaia 2021", "product_type": "Rượu vang đỏ", "vendor": "Sasicaia", "body_html": "", "variants": [{"id": 201, "sku": "0100425.21", "price": "10000000"}]},
        {"id": 21, "handle": "gros", "title": "Domaine Gros Frere et Soeur", "product_type": "Rượu vang đỏ", "vendor": "Domaine Gros Frere et Sœur", "body_html": "", "variants": [{"id": 211, "sku": "0909001", "price": "2000000"}]},
        {"id": 22, "handle": "scavino", "title": "Paolo Scavino, Barolo", "product_type": "Rượu vang đỏ", "vendor": "Domaine Sylvain Morey", "body_html": "", "variants": [{"id": 221, "sku": "0101150.21", "price": "3000000"}]},
        {"id": 23, "handle": "bottega-0", "title": "Bottega 0 Rose (Bottega Zero, Nồng độ dưới 0.5%)", "product_type": "Rượu vang nổ", "vendor": "Bottega", "body_html": "", "variants": [{"id": 231, "sku": "0700110", "price": "500000"}]},
        {"id": 24, "handle": "combo-cyt", "title": "Combo rượu vang trắng Concha Y Toro - Chardonnay", "product_type": "Rượu vang trắng", "vendor": "Concha y Toro", "body_html": "", "variants": [{"id": 241, "sku": "WCCYT1", "price": "900000"}]},
        {"id": 25, "handle": "franken", "title": "Bonneau du Martray, Corton Charlemagne Grand Cru, Magnum 1.5L", "product_type": "Rượu vang đỏ", "vendor": "Pio Cesare", "body_html": "", "variants": [{"id": 251, "sku": "0902083.01", "price": "52900000"}]},
    ]
    out_r2 = [ad.to_raw_payload(x) for x in r2]
    assert out_r2[0]["brand"] == "Sassicaia"
    assert out_r2[1]["brand"] == "Domaine Gros Frère et Soeur"
    assert out_r2[2]["brand"] == "Paolo Scavino"
    assert out_r2[3]["category_code"] == "beverage_rtd"
    assert out_r2[4]["unit"] == "pack"
    assert out_r2[5]["brand"] is None

    db_file = tmp_path / "ra.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r1.accepted_count == 4 and r1.quarantined_count == 1
        r2 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r2.accepted_count == 0 and r2.updated_count == 4
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
        assert session.scalar(select(func.count(IngestionQuarantine.id))) == 3
    engine.dispose()


def test_redapron_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda req: httpx.Response(200, json={"products": _ra_sample()[:1] if req.url.params.get("page", "1") == "1" else []})
    orig = RedapronClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(RedapronClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
