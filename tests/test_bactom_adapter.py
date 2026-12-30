from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.bactom_adapter import BactomAdapter
from fnb_supplier_api.connectors.bactom_client import BactomAPIError, BactomClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_bactom import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _bt_record(*, pid: int = 1, name: str = "Sữa Mục Đồng hữu cơ – Chai 900ml", price: str = "79000", cat: str = "Hàng khô", sd: str = "") -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": f"https://bactom.com/p-{pid}/",
        "prices": {"price": price},
        "short_description": sd,
        "categories": [{"id": 1, "name": cat}],
    }


def test_bactom_client_fails_loudly_and_regions() -> None:
    handler = lambda _req: httpx.Response(200, json=[_bt_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with BactomClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 1 and len(items) == 1
        with pytest.raises(BactomAPIError):
            c.fetch_region_products("HCM")

    with BactomClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(502, text="bad"))) as c:
        with pytest.raises(BactomAPIError):
            c.fetch_catalog()


def test_bactom_adapter_title_overrides_origin_and_idempotency(tmp_path: Path) -> None:
    ad = BactomAdapter(fetched_at=datetime(2026, 12, 30, 8, 0, tzinfo=UTC))
    recs = [
        _bt_record(pid=2424),
        _bt_record(pid=3547, name="Chả mỡ mộc lợn bản", price="324000", cat="Rau an toàn"),
        _bt_record(pid=1250, name="Khoai lang giống Nhật Đà Lạt", price="55000", cat="Rau củ hữu cơ"),
        _bt_record(pid=1207, name="Cà chua Hà Lan", price="52000", cat="Rau củ hữu cơ"),
        _bt_record(pid=1311, name="Cá hồi fillet Nauy", price="824000", cat="Hải sản vùng miền", sd="Nhập trực tiếp từ Nauy"),
        _bt_record(pid=6406, name="Nho sữa Y Tý", price="586000", cat="Trái cây theo mùa"),
    ]
    payloads = [ad.to_raw_payload(r) for r in recs]
    assert payloads[0]["category_code"] == "milk_cream" and payloads[0]["brand"] == "Mục Đồng" and payloads[0]["net_content_value"] == "900"
    assert payloads[1]["category_code"] == "processed_meat" and payloads[1]["brand"] is None
    assert payloads[2]["origin_country"] == "VN"
    assert payloads[3]["origin_country"] is None
    assert payloads[4]["origin_country"] == "NO"
    assert payloads[5]["category_code"] == "fresh_fruit" and payloads[5]["origin_country"] == "VN"

    db_file = tmp_path / "bt.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 5 and r1.quarantined_count == 1
        assert session.scalar(select(func.count(Offer.offer_id))) == 5
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 5 and r2.quarantined_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 5
    engine.dispose()


def test_bactom_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_bt_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = BactomClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(BactomClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
