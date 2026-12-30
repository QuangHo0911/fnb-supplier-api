from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.queenpack_adapter import QueenpackAdapter
from fnb_supplier_api.connectors.queenpack_client import QueenpackAPIError, QueenpackClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_queenpack import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _qp_rec(*, pid: int = 11804, name: str = "Ly giấy/ cốc giấy trắng 480ml – QP-CG16", price: str = "660") -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": f"https://www.queenpack.com.vn/p-{pid}/",
        "prices": {"price": price},
        "short_description": "",
        "description": "",
        "categories": [{"id": 1, "name": "Hộp đựng thức ăn"}],
    }


def test_queenpack_client_fails_loudly_and_regions() -> None:
    handler = lambda _req: httpx.Response(200, json=[_qp_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with QueenpackClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        for rc in ("HN", "HCM"):
            tot, items = c.fetch_region_products(rc)
            assert tot == 1 and len(items) == 1
        with pytest.raises(QueenpackAPIError):
            c.fetch_region_products("DAD")

    with QueenpackClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(503, text="down"))) as c:
        with pytest.raises(QueenpackAPIError):
            c.fetch_catalog()


def test_queenpack_adapter_hg_pack_01_multi_region_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)
    payloads = [
        QueenpackAdapter(region_code=rc, fetched_at=t1).to_raw_payload(_qp_rec())
        for rc in ("HAN", "HCM")
    ]
    for p, plat in zip(payloads, ("queenpack_han", "queenpack_hcm"), strict=True):
        assert p["source"]["platform"] == plat
        assert p["brand"] == "Queen Pack" and p["brand_status"] == "house_brand"
        assert p["unit"] == "pcs" and p["net_content_value"] is None
        assert p["source"]["price_includes_vat"] is None

    # Per-kg bag + explicit excl-VAT 10% + Made in Vietnam
    kg_rec = _qp_rec(pid=11819, name="1KG Túi zip bạc 1kg (1000ml)", price="93000")
    kg_p = QueenpackAdapter(region_code="HAN", fetched_at=t1).to_raw_payload(kg_rec)
    assert kg_p["unit"] == "kg" and kg_p["net_content_value"] == "1" and kg_p["net_content_unit"] == "kg"

    vat_rec = _qp_rec(pid=2786, name="Tô giấy kraft 1000ml", price="1150")
    vat_rec["description"] = "Made in Vietnam. Lưu ý: Báo giá chưa bao gồm 10% VAT và phí vận chuyển."
    vat_p = QueenpackAdapter(region_code="HAN", fetched_at=t1).to_raw_payload(vat_rec)
    assert vat_p["origin_country"] == "VN" and vat_p["source"]["price_includes_vat"] is False
    assert vat_p["vat_status"] == "taxable" and vat_p["vat_rate"] == 10

    db_file = tmp_path / "qp.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 2 and r1.quarantined_count == 0
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_queenpack_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_qp_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = QueenpackClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(QueenpackClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
