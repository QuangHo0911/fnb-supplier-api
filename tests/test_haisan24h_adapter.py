from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.haisan24h_adapter import HaiSan24HAdapter
from fnb_supplier_api.connectors.haisan24h_client import HaiSan24HAPIError, HaiSan24HClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_haisan24h import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _hs_parent(
    *,
    pid: int = 3698,
    ptype: str = "simple",
    name: str = "Cua Y5 Cà Mau tươi sống",
    price: str = "650000",
    sku: str = "CUA-Y5",
    short_desc: str = "Quy cách: 450–700g/con, ~2 con/kg",
    cat: str = "CUA - GHẸ",
) -> dict:
    return {
        "id": pid,
        "type": ptype,
        "name": name,
        "sku": sku,
        "permalink": f"https://haisan24h.com.vn/p-{pid}/",
        "prices": {"price": price},
        "short_description": short_desc,
        "categories": [{"id": 1, "name": cat}],
    }


def _hs_var() -> dict:
    return {
        "id": 5302,
        "parent": 1072,
        "type": "variation",
        "sku": "",
        "variation": "Size cua: 2 con/kg",
        "permalink": "https://haisan24h.com.vn/cua-gach/?attribute_pa_size=2",
        "prices": {"price": "650000"},
    }


def test_haisan24h_client_fails_loudly_and_regions() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[_hs_var()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
        return httpx.Response(
            200,
            json=[_hs_parent(), _hs_parent(pid=1072, ptype="variable", sku="")],
            headers={"X-WP-Total": "2", "X-WP-TotalPages": "1"},
        )

    with HaiSan24HClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_catalog("HCM") == (0, [], [])
        assert c.fetch_region_catalog("DAD") == (0, [], [])
        tot, parents, vars_ = c.fetch_region_catalog("HAN")
        assert tot == 2 and len(parents) == 2 and len(vars_) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with HaiSan24HClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(HaiSan24HAPIError):
            c.fetch_region_catalog("HAN")


def test_haisan24h_adapter_hg_cat_01_origin_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    adapter = HaiSan24HAdapter(fetched_at=t1)
    parents = [
        _hs_parent(),
        _hs_parent(pid=1072, ptype="variable", name="Cua Gạch Son Cà Mau", sku=""),
        _hs_parent(pid=2523, name="Chân cua hoàng đế đông lạnh", sku="", short_desc="đã luộc chín rồi cấp đông, 1.650.000đ/kg", cat="HẢI SẢN ĐÔNG LẠNH"),
        _hs_parent(pid=1316, name="Mực Lá Phú Quốc", sku="", short_desc="Hàng đông lạnh, cấp đông ngay khi mực còn sống, 550.000đ/kg", cat="MỰC CÁC LOẠI"),
        {**_hs_parent(pid=2317, name="Chả mực", sku="", short_desc="Chả mực Hạ Long 550.000đ/kg", cat="HẢI SẢN ĐÔNG LẠNH"), "description": "chả kiểu Hạ Long"},
        _hs_parent(pid=1061, name="Cua hoàng đế Alaska", sku="", short_desc="1.750.000đ/kg", cat="CUA - GHẸ"),
    ]
    payloads = adapter.to_raw_payloads_for_catalog(parents, [_hs_var()])
    by_sku = {p["source"]["source_sku"]: p for p in payloads}

    assert by_sku["CUA-Y5"]["category_code"] == "fresh_seafood" and by_sku["CUA-Y5"]["origin_country"] == "VN"
    assert by_sku["HS24-5302"]["unit"] == "kg" and by_sku["HS24-5302"]["net_content_value"] == 1.0
    assert by_sku["HS24-2523"]["category_code"] == "processed_seafood"  # HG-CAT-01 pre-boiled!
    assert by_sku["HS24-1316"]["category_code"] == "frozen_seafood_bulk"  # short_description says đông lạnh!
    assert by_sku["HS24-2317"]["category_code"] == "processed_seafood" and by_sku["HS24-2317"]["origin_country"] is None
    assert by_sku["HS24-1061"]["origin_country"] is None  # Do NOT guess US for Alaska!

    db_file = tmp_path / "hs24.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 4 and r1.quarantined_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 4
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
    engine.dispose()


def test_haisan24h_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, json=[], headers={"X-WP-Total": "0", "X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_hs_parent()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = HaiSan24HClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(HaiSan24HClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
