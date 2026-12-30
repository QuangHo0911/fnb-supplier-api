from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.phuocvihoian_adapter import PhuocViHoiAnAdapter
from fnb_supplier_api.connectors.phuocvihoian_client import PhuocViHoiAnAPIError, PhuocViHoiAnClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_phuocvihoian import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _pv_record(
    *,
    pid: int = 2064,
    name: str = "Thùng Nước Mắm Nhĩ Cá Cơm Phước Vị – An Toàn",
    price: str = "870000",
    short_desc: str = "Thương hiệu: Phước Vị<br>Xuất xứ: Hội An<br>Quy cách: Thùng 6 chai<br>Dung tích: 1.2 lít",
    permalink: str = "https://phuocvihoian.com/san-pham/thung-nuoc-mam/",
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": permalink,
        "prices": {"price": price, "currency_code": "VND"},
        "short_description": short_desc,
        "description": "",
        "categories": [{"id": 1, "name": "Mắm Nhĩ Phước Vị"}],
        "brands": [],
    }


def test_phuocvihoian_client_fails_loudly_and_regions() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_pv_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    with PhuocViHoiAnClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        assert c.fetch_region_products("HAN") == (0, [])
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with PhuocViHoiAnClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(PhuocViHoiAnAPIError):
            c.fetch_region_products("DAD")

    inc_handler = lambda _req: httpx.Response(200, json=[_pv_record()], headers={"X-WP-Total": "3", "X-WP-TotalPages": "1"})
    with PhuocViHoiAnClient(delay_sec=0.0, transport=httpx.MockTransport(inc_handler)) as c:
        with pytest.raises(PhuocViHoiAnAPIError):
            c.fetch_region_products("DAD")


def test_phuocvihoian_adapter_packs_vat_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    adapter = PhuocViHoiAnAdapter(fetched_at=t1)

    p_carton = adapter.to_raw_payload(_pv_record())
    assert p_carton["unit"] == "carton"
    assert p_carton["net_content_value"] == 7.2 and p_carton["net_content_unit"] == "l"
    assert p_carton["brand_status"] == "house_brand" and p_carton["brand"] == "Phước Vị Hội An"
    assert p_carton["origin_country"] == "VN"
    assert p_carton["source"]["price_includes_vat"] is None

    p_mix = adapter.to_raw_payload(
        _pv_record(
            pid=2072,
            name="Combo Mắm Truyền Thống Phước Vị – Bộ 6 Chai",
            price="450000",
            short_desc="– 2 chai mắm nhĩ cá cơm 1.200ml/chai.<br>– 2 chai mắm nêm Hội An 330ml/chai.<br>– 2 chai mắm cái Hội An 330ml/chai.",
        )
    )
    assert p_mix["unit"] == "set" and p_mix["net_content_value"] == 3.72 and p_mix["net_content_unit"] == "l"

    p_combo3 = adapter.to_raw_payload(
        _pv_record(pid=260, name="Combo 3 Chai Mắm Nêm Hội An Phước Vị (330ml/Chai)", price="135000", short_desc="Quy cách: chai 330ml")
    )
    assert p_combo3["unit"] == "set" and p_combo3["net_content_value"] == 990.0 and p_combo3["net_content_unit"] == "ml"

    db_file = tmp_path / "pv.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p_carton, p_mix, p_combo3])
        assert r1.accepted_count == 3 and r1.quarantined_count == 0
        offer = session.scalar(select(Offer).where(Offer.source_sku == "PVHA-2064"))
        assert offer is not None
        assert offer.unit_price is None and offer.total_price is None
        assert offer.source_raw_price == Decimal("870000")
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        r2 = ingest_batch(session, [p_carton])
        assert r2.accepted_count == 0 and r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_phuocvihoian_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_pv_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = PhuocViHoiAnClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(PhuocViHoiAnClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
