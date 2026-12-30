from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.mrrocoffee_adapter import MrrocoffeeAdapter
from fnb_supplier_api.connectors.mrrocoffee_client import MrrocoffeeAPIError, MrrocoffeeClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_mrrocoffee import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _mr_sample() -> list[dict]:
    return [
        {
            "id": 1,
            "handle": "combo-ca-phe-bot-phin-robusta-1kg-phin-ly",
            "title": "Combo 1kg cà phê bột Phin Mộc 100% Robusta + phin + ly thuỷ tinh",
            "product_type": "Cà phê Bột Nguyên Chất",
            "vendor": "Mr.Ro Coffee",
            "variants": [{"id": 11, "title": "1kg bột + 1 phin + 1 ly", "sku": "MR-CB-1KG", "price": "315000", "grams": 1225}],
        },
        {
            "id": 2,
            "handle": "phin-inox-cao-cap",
            "title": "Phin pha cà phê cao cấp",
            "product_type": "Cà phê Bột Nguyên Chất",
            "vendor": "Mr.Ro Coffee",
            "variants": [{"id": 21, "title": "Phin Inox Cao Cấp", "sku": "MR-DC-PHIN-170ML", "price": "35000", "grams": 20}],
        },
        {
            "id": 3,
            "handle": "ca-phe-phin-giay-americano",
            "title": "Cà phê phin giấy Americano",
            "product_type": "Cà phê Bột Nguyên Chất",
            "vendor": "Mr.Ro Coffee",
            "variants": [{"id": 31, "title": "Phin giấy", "sku": "MR-BG-AM-8X10G", "price": "135000", "grams": 300}],
        },
    ]


def test_mrrocoffee_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _mr_sample()[:1]})
    with MrrocoffeeClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1
        assert c.fetch_region_products("HCM") == (0, [])
        with pytest.raises(MrrocoffeeAPIError):
            c.fetch_region_products("SGN")
    with MrrocoffeeClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(MrrocoffeeAPIError):
            c.fetch_region_products("DAD")


def test_mrrocoffee_adapter_packs_equipment_and_idempotency(tmp_path: Path) -> None:
    ad = MrrocoffeeAdapter(fetched_at=datetime(2026, 12, 30, 10, 0, tzinfo=UTC))
    payloads = [p for row in _mr_sample() for p in ad.to_raw_payloads_for_product(row)]
    assert payloads[0]["unit"] == "set" and payloads[0]["net_content_value"] == "1" and payloads[0]["net_content_unit"] == "kg"
    assert payloads[1]["category_code"] == "kitchen_equipment" and payloads[1]["net_content_value"] is None and payloads[1]["origin_country"] is None
    assert payloads[2]["unit"] == "box" and payloads[2]["net_content_value"] == "80" and payloads[2]["net_content_unit"] == "g"

    db_file = tmp_path / "mr.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 3 and r1.quarantined_count == 0
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_mrrocoffee_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _mr_sample()[:1]})
    orig = MrrocoffeeClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(MrrocoffeeClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
