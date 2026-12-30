from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.kotavn_adapter import KotavnAdapter
from fnb_supplier_api.connectors.kotavn_client import KotavnAPIError, KotavnClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_kotavn import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _kt_rec(*, pid: int = 1, name: str = "Siro Davinci 750ml", price: str = "200000", cat: str = "Golden Farm") -> dict:
    return {
        "id": pid,
        "name": name,
        "type": "simple",
        "sku": "",
        "permalink": f"https://kotavn.com/p-{pid}/",
        "prices": {"price": price},
        "short_description": "",
        "description": "",
        "categories": [{"id": 1, "name": cat}],
    }


def test_kotavn_client_fails_loudly_and_regions() -> None:
    handler = lambda _req: httpx.Response(200, json=[_kt_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with KotavnClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items, vars_ = c.fetch_region_products("HCM")
        assert tot == 1 and len(items) == 1 and vars_ == []
        with pytest.raises(KotavnAPIError):
            c.fetch_region_products("HAN")

    with KotavnClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500, text="err"))) as c:
        with pytest.raises(KotavnAPIError):
            c.fetch_catalog()


def test_kotavn_adapter_brands_equipment_and_idempotency(tmp_path: Path) -> None:
    ad = KotavnAdapter(fetched_at=datetime(2026, 12, 30, 9, 30, tzinfo=UTC))
    recs = [
        _kt_rec(pid=1),  # HG-BRAND-07: DaVinci in title beats Golden Farm WP category!
        _kt_rec(pid=2, name="Bình xịt kem ISI 500ml", price="1500000", cat="Bình xịt kem"),
        _kt_rec(pid=3, name="Whipping cream Anchor 200ml", price="60000", cat="Bơ, kem, sữa, phô mai"),
        _kt_rec(pid=4, name="Cà Phê Phin Trung Nguyên Chinh Phục S 500G", price="120000", cat="Cà phê"),
        _kt_rec(pid=5, name="Khuôn Tim Inox 6 x 16cm", price="30000", cat="Dụng cụ làm bánh"),
        _kt_rec(pid=6, name="Monin Trà Xanh 700ml", price="210000", cat="Monin"),
        _kt_rec(pid=7, name="Mứt Chunky Tắc Muối 1kg", price="168000", cat="Sinh Tố - Mứt pha chế"),
        _kt_rec(pid=8, name="BỘT MILK FOAM MUỐI BIỂN DANS 500G", price="100000", cat="Bột pha chế"),
        _kt_rec(pid=9, name="Thạch rau câu trứng 4 màu Dou Xian hũ 2.5Kg", price="70000", cat="Thạch Trái Cây"),
        _kt_rec(pid=10, name="Bột Rau Câu Jelly Sóc Vàng ( 10 gói/hộp x 12gr )", price="55000", cat="Bột pha chế"),
        _kt_rec(pid=11, name="Trà Gừng Túi Lọc Cozy 25 Túi", price="40000", cat="Trà Túi Lọc"),
        _kt_rec(pid=12, name="Máy pha cà phê Casadio Undici A1", price="0", cat="Máy móc"),
        _kt_rec(pid=13, name="Mật Ong Gấu Xuân Lộc 650ml", price="110000", cat="Syrup + Sauce + Đường"),
        _kt_rec(pid=14, name="ANN 500gr", price="0", cat="Trà Lá"),
        _kt_rec(pid=15, name="Menu A4", price="45000", cat="Menu"),
        _kt_rec(pid=16, name="Kệ Úp Ly Nhựa Xéo 9 Ngăn", price="90000", cat="Kệ úp ly"),
        _kt_rec(pid=17, name="Hộp Đập Bã Cà Phê Inox", price="180000", cat="Dụng cụ pha chế"),
        _kt_rec(pid=18, name="Thau Trộn Bột Inox 20cm", price="65000", cat="Dụng cụ làm bánh"),
        _kt_rec(pid=19, name="Dao Cắt Thạch & Rau Củ Cán Đen", price="30000", cat="Dụng cụ pha chế"),
    ]
    recs[13]["description"] = "Trà đen Bergamot ANN"
    payloads = [ad.to_raw_payload(r) for r in recs]
    assert payloads[0]["brand"] == "DaVinci" and payloads[0]["category_code"] == "syrup_puree" and payloads[0]["net_content_value"] == "750"
    assert payloads[0]["source"]["price_includes_vat"] is False
    assert payloads[1]["brand"] == "iSi" and payloads[1]["category_code"] == "kitchen_equipment" and payloads[1]["net_content_value"] is None
    assert payloads[2]["brand"] == "Anchor" and payloads[2]["category_code"] == "milk_cream"
    assert payloads[3]["brand"] == "Trung Nguyên" and payloads[3]["category_code"] == "coffee_tea" and payloads[3]["net_content_value"] == "500"
    assert payloads[4]["brand"] is None and payloads[4]["category_code"] == "kitchen_equipment"
    assert payloads[5]["brand"] == "Monin" and payloads[5]["category_code"] == "syrup_puree"
    assert payloads[6]["brand"] == "Chunky" and payloads[6]["category_code"] == "syrup_puree"
    assert payloads[7]["brand"] == "Dans" and payloads[7]["category_code"] == "milk_cream"
    assert payloads[8]["brand"] == "DOUXIAN" and payloads[8]["category_code"] == "topping_bubble_tea"
    assert payloads[9]["brand"] == "Sóc Vàng" and payloads[9]["unit"] == "box" and payloads[9]["net_content_value"] == "120"
    assert payloads[10]["brand"] == "Cozy" and payloads[10]["category_code"] == "coffee_tea" and payloads[10]["unit"] != "bag"
    assert payloads[11]["brand"] == "Casadio" and payloads[11]["category_code"] == "kitchen_equipment"
    assert payloads[12]["brand"] == "Xuân Lộc" and payloads[12]["category_code"] == "sugar_sweetener"
    assert payloads[13]["brand"] is None  # SP-01: distributor name ANN != verified brand
    assert payloads[14]["category_code"] == "office_household"
    assert all(payloads[i]["category_code"] == "kitchen_equipment" for i in (15, 16, 17, 18))

    db_file = tmp_path / "kt.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 12 and r1.quarantined_count == 7
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 12
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 12
    engine.dispose()


def test_kotavn_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_kt_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = KotavnClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(KotavnClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
