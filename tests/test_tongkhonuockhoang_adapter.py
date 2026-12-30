from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.tongkhonuockhoang_adapter import TongKhoNuocKhoangAdapter
from fnb_supplier_api.connectors.tongkhonuockhoang_client import TongKhoNuocKhoangAPIError, TongKhoNuocKhoangClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_tongkhonuockhoang import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _tk_record(
    *,
    pid: int = 1033,
    name: str = "NƯỚC REVIVE BÙ KHOÁNG 500ML",
    price: str = "175000",
    desc: str = "Quy cách: 24 chai/thùng. Giá sản phẩm đã bao gồm thuế theo luật hiện hành.",
    cat: str = "NƯỚC REVIVE",
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": f"https://tongkhonuockhoang.vn/p-{pid}/",
        "prices": {"price": price},
        "short_description": desc,
        "description": "",
        "categories": [{"id": 1, "name": cat}],
    }


def test_tongkhonuockhoang_client_fails_loudly_and_regions() -> None:
    ok_handler = lambda _req: httpx.Response(200, json=[_tk_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with TongKhoNuocKhoangClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        assert c.fetch_region_products("DAD") == (0, [])
        tot, items = c.fetch_region_products("HAN")
        assert tot == 1 and len(items) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with TongKhoNuocKhoangClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(TongKhoNuocKhoangAPIError):
            c.fetch_region_products("HAN")


def test_tongkhonuockhoang_adapter_aliases_packs_vat_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    adapter = TongKhoNuocKhoangAdapter(fetched_at=t1)

    p_rev = adapter.to_raw_payload(_tk_record())
    assert p_rev["brand"] == "Revive" and p_rev["unit"] == "carton" and p_rev["net_content_value"] == 12.0 and p_rev["net_content_unit"] == "l"
    assert p_rev["source"]["price_includes_vat"] is True and p_rev["vat_rate"] is None

    # Copy-paste boilerplate guard on Vital 19L (must NOT become 24 x 19L!)
    p_vit = adapter.to_raw_payload(_tk_record(pid=403, name="Nước Khoáng Vital Bình 19 Lít", price="60000", desc="Đóng gói: Thùng 24 chai", cat="Nước Khoáng Vital"))
    assert p_vit["unit"] == "bottle" and p_vit["net_content_value"] == 19.0 and p_vit["net_content_unit"] == "l"
    assert p_vit["source"]["price_includes_vat"] is None

    # Canonical La Vie alias + dispenser machine guard
    p_lav = adapter.to_raw_payload(_tk_record(pid=558, name="LAVIE PREMIUN 400ML", price="160000", desc="(20 CHAI/THÙNG)", cat="Nước Khoáng Lavie"))
    assert p_lav["brand"] == "La Vie" and p_lav["unit"] == "carton" and p_lav["net_content_value"] == 8.0

    p_disp = adapter.to_raw_payload(_tk_record(pid=490, name="CÂY NƯỚC NÓNG LẠNH KAROFI", price="3300000", desc="", cat="Cây Nóng Lạnh"))
    assert p_disp["category_code"] == "office_household" and p_disp["brand"] == "Karofi" and p_disp["net_content_value"] is None

    p_gift = adapter.to_raw_payload(_tk_record(pid=731, name="Quà Tết 2024", price="350000", desc="", cat=""))
    assert p_gift["category_code"] is None

    # Revive "Số lượng: 24 chai/thùng", Vital 397 "Sản xuất tại: Việt Nam", Tiền Hải 330ml copy-paste guard
    p_rev2 = adapter.to_raw_payload(_tk_record(pid=1038, name="NƯỚC REVIVE BÙ KHOÁNG VỊ CHANH MUỐI 390ML", price="170000", desc="Số lượng: 24 chai/thùng", cat="NƯỚC REVIVE"))
    assert p_rev2["net_content_value"] == 9.36 and p_rev2["net_content_unit"] == "l"

    p_vit397 = adapter.to_raw_payload(_tk_record(pid=397, name="Nước Khoáng Vital Chai 1500ml", price="90000", desc="Đóng gói: Thùng 12 chai – Sản xuất tại: Việt Nam", cat="Nước Khoáng Vital"))
    assert p_vit397["origin_country"] == "VN" and p_vit397["net_content_value"] == 18.0

    p_th384 = adapter.to_raw_payload(_tk_record(pid=384, name="Nước khoáng Tiền Hải 330 ml", price="75000", desc="500 ml, số lượng 24 chai/thùng", cat="Nước Khoáng Tiền Hải"))
    assert p_th384["net_content_value"] is None

    db_file = tmp_path / "tknk.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p_rev, p_vit, p_lav, p_disp, p_gift])
        assert r1.accepted_count == 4 and r1.quarantined_count == 1
        off = session.scalar(select(Offer).where(Offer.source_sku == "TKNK-1033"))
        assert off is not None and off.total_price == Decimal("175000") and off.unit_price is None
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
        r2 = ingest_batch(session, [p_rev, p_vit])
        assert r2.accepted_count == 0 and r2.updated_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
    engine.dispose()


def test_tongkhonuockhoang_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_tk_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = TongKhoNuocKhoangClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(TongKhoNuocKhoangClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
