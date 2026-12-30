from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.biogreen_adapter import BiogreenAdapter, expand_biogreen_skus
from fnb_supplier_api.connectors.biogreen_client import BiogreenAPIError, BiogreenClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts._scope_guard import split_non_fnb_payloads
from fnb_supplier_api.scripts.refresh_biogreen import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _bgr_parent(*, pid: int = 100, name: str = "Ly giấy kraft 12oz", ptype: str = "variable") -> dict:
    return {
        "id": pid,
        "name": name,
        "type": ptype,
        "sku": "",
        "permalink": f"https://biogreen.com.vn/p-{pid}/",
        "prices": {"price": "0" if ptype == "variable" else "97200"},
        "short_description": "",
        "description": "",
        "categories": [{"id": 1, "name": "Ly Giấy"}],
    }


def _bgr_var(*, vid: int, parent: int = 100, sku: str = "dup-sku", label: str = "50 cái", price: str = "110160") -> dict:
    return {
        "id": vid,
        "parent": parent,
        "sku": sku,
        "variation": f"Số lượng: {label}",
        "permalink": f"https://biogreen.com.vn/p-{parent}/?v={vid}",
        "prices": {"price": price},
    }


def test_biogreen_client_fails_loudly_and_regions() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[_bgr_var(vid=201)])
        return httpx.Response(200, json=[_bgr_parent()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    with BiogreenClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        for rc in ("HCM", "DAD"):
            tot, items, vars_ = c.fetch_region_products(rc)
            assert tot == 1 and len(items) == 1 and len(vars_) == 1
        with pytest.raises(BiogreenAPIError):
            c.fetch_region_products("HAN")

    with BiogreenClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500, text="err"))) as c:
        with pytest.raises(BiogreenAPIError):
            c.fetch_catalog()


def test_biogreen_adapter_dedupes_skus_scope_guard_and_idempotency(tmp_path: Path) -> None:
    parent = _bgr_parent(pid=100)
    logo_item = _bgr_parent(pid=16184, name="Ống Hút Giấy Bọc Màng In Logo", ptype="simple")
    board = _bgr_parent(pid=13536, name="Thớt gỗ chữ nhật decor sushi", ptype="simple")
    vars_ = [_bgr_var(vid=201, label="50 cái"), _bgr_var(vid=202, label="100 cái")]
    expanded = expand_biogreen_skus([parent, logo_item, board], vars_)
    assert len(expanded) == 4

    t1 = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)
    payloads = [
        BiogreenAdapter(region_code=rc, fetched_at=t1).to_raw_payload(p, v)
        for rc in ("HCM", "DAD")
        for p, v in expanded
    ]
    keep, discards = split_non_fnb_payloads(payloads)
    assert len(discards) == 2 and len(keep) == 6
    # Disambiguated duplicate SKUs + HG-PACK-01 empty vessel guard
    skus_hcm = {p["source"]["source_sku"] for p in keep if p["source"]["platform"] == "biogreen_hcm"}
    assert {"dup-sku-V201", "dup-sku-V202", "BGR-13536"} == skus_hcm
    for p in keep:
        assert p["net_content_value"] is None and p["source"]["price_includes_vat"] is None

    db_file = tmp_path / "bgr.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, keep)
        assert r1.accepted_count == 6 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 6
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 6
        r2 = ingest_batch(session, keep)
        assert r2.accepted_count == 0 and r2.updated_count == 6
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 6
    engine.dispose()


def test_biogreen_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[_bgr_var(vid=201)])
        return httpx.Response(200, json=[_bgr_parent()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = BiogreenClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(BiogreenClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
