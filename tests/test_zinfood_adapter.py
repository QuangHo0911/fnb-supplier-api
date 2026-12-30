from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.zinfood_adapter import ZinfoodAdapter
from fnb_supplier_api.connectors.zinfood_client import ZinfoodAPIError, ZinfoodClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_zinfood import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _zf_sample() -> list[dict]:
    return [
        {"id": 1, "handle": "mong-bo", "title": "Mông Bò", "product_type": "thịt bò Úc", "vendor": "Khác", "variants": [{"id": 11, "title": "Default Title", "sku": None, "price": "180000"}]},
        {"id": 2, "handle": "dui-trau-an", "title": "Đùi Trâu Ấn", "product_type": "thịt trâu", "vendor": "Zin Food", "variants": [{"id": 21, "title": "Default Title", "sku": None, "price": "134000"}]},
        {"id": 3, "handle": "pho-mai-que", "title": "Phô Mai Que", "product_type": "Đồ Ăn Nhanh", "vendor": "Zin Food", "variants": [{"id": 31, "title": "Default Title", "sku": None, "price": "50000"}]},
        {"id": 4, "handle": "ca-trich-ep-trung", "title": "Cá Trích Ép Trứng", "product_type": "hải sản", "vendor": "Zin Food", "variants": [{"id": 41, "title": "Default Title", "sku": None, "price": "75000"}]},
    ]


def test_zinfood_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _zf_sample()[:1]})
    with ZinfoodClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 1 and len(items) == 1
        with pytest.raises(ZinfoodAPIError):
            c.fetch_region_products("SGN")
    with ZinfoodClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(ZinfoodAPIError):
            c.fetch_catalog()


def test_zinfood_adapter_hg_cat_01_sp01_and_idempotency(tmp_path: Path) -> None:
    ad = ZinfoodAdapter(region_code="HCM", fetched_at=datetime(2026, 12, 30, 10, 30, tzinfo=UTC))
    payloads = [p for row in _zf_sample() for p in ad.to_raw_payloads_for_product(row)]
    assert payloads[0]["category_code"] == "frozen_meat_bulk" and payloads[0]["origin_country"] == "AU" and payloads[0]["brand"] is None
    assert payloads[1]["category_code"] == "frozen_meat_bulk" and payloads[1]["origin_country"] == "IN" and payloads[1]["brand"] is None
    assert payloads[2]["category_code"] == "butter_cheese" and payloads[2]["brand"] is None
    assert payloads[3]["category_code"] == "processed_seafood" and payloads[3]["brand"] is None

    db_file = tmp_path / "zf.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 2 and r1.quarantined_count == 2
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_zinfood_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _zf_sample()[:1]})
    orig = ZinfoodClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(ZinfoodClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM,HAN,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
