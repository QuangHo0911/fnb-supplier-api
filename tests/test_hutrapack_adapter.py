from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.hutrapack_adapter import HutrapackAdapter
from fnb_supplier_api.connectors.hutrapack_client import HutrapackAPIError, HutrapackClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_hutrapack import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _htp_record(*, pid: int = 8457, name: str = "Ly Giấy 2 Lớp Kraft Trắng 500ml – 16oz", price: str = "980") -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": f"https://hutrapack.com/p-{pid}/",
        "prices": {"price": price},
        "short_description": "Hỗ trợ xuất hóa đơn VAT.",
        "description": "",
        "categories": [{"id": 1, "name": "Ly Giấy"}],
    }


def test_hutrapack_client_fails_loudly_and_regions() -> None:
    ok_handler = lambda _req: httpx.Response(200, json=[_htp_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with HutrapackClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        for rc in ("HCM", "HAN", "DAD"):
            tot, items = c.fetch_region_products(rc)
            assert tot == 1 and len(items) == 1
        with pytest.raises(HutrapackAPIError):
            c.fetch_region_products("SGP")

    err_handler = lambda _req: httpx.Response(503, text="down")
    with HutrapackClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(HutrapackAPIError):
            c.fetch_catalog()


def test_hutrapack_adapter_hg_pack_01_multi_region_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    payloads = [
        HutrapackAdapter(region_code=rc, fetched_at=t1).to_raw_payload(_htp_record())
        for rc in ("HCM", "HAN", "DAD")
    ]
    for p, plat in zip(payloads, ("hutrapack_hcm", "hutrapack_han", "hutrapack_dad"), strict=True):
        assert p["source"]["platform"] == plat
        assert p["category_code"] == "kitchen_consumable"
        assert p["brand"] == "Hutrapack" and p["brand_status"] == "house_brand"
        # HG-PACK-01: empty cup capacity 500ml MUST NOT populate net_content!
        assert p["unit"] == "pcs" and p["net_content_value"] is None and p["net_content_unit"] is None
        assert p["source"]["price_includes_vat"] is None

    db_file = tmp_path / "htp.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 3 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_hutrapack_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_htp_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = HutrapackClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(HutrapackClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM,HAN,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
