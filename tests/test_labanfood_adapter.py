from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.labanfood_adapter import LabanfoodAdapter, expand_labanfood_skus
from fnb_supplier_api.connectors.labanfood_client import LabanfoodAPIError, LabanfoodClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_labanfood import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _lbf_rec(*, pid: int = 1, name: str = "Thịt má trâu Ấn Độ M21 Allana", price: str = "0", cat: str = "Thịt trâu Ấn Độ", suffix: str = "") -> dict:
    return {
        "id": pid,
        "name": name,
        "type": "simple",
        "sku": "",
        "permalink": f"https://labanfood.com/p-{pid}/",
        "prices": {"price": price},
        "price_html": f'<span class="devvn_woocommerce_price_suffix">{suffix}</span>' if suffix else "",
        "short_description": "",
        "categories": [{"id": 1, "name": cat}],
    }


def test_labanfood_client_fails_loudly_and_regions() -> None:
    handler = lambda _req: httpx.Response(200, json=[_lbf_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with LabanfoodClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        for rc in ("DAD", "HN", "HCM"):
            tot, items, vars_ = c.fetch_region_products(rc)
            assert tot == 1 and len(items) == 1 and vars_ == []
        with pytest.raises(LabanfoodAPIError):
            c.fetch_region_products("SGP")

    with LabanfoodClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500, text="err"))) as c:
        with pytest.raises(LabanfoodAPIError):
            c.fetch_catalog()


def test_labanfood_adapter_hg_cat_01_pack_origin_and_idempotency(tmp_path: Path) -> None:
    ad = LabanfoodAdapter(region_code="DAD", fetched_at=datetime(2026, 12, 30, 8, 30, tzinfo=UTC))
    recs = [
        _lbf_rec(pid=17613),
        _lbf_rec(pid=18417, name="Phô mai tảng Mozzarella DMK 2.5kg", price="165000", cat="Thực phẩm Merci", suffix="/Kg"),
        _lbf_rec(pid=17440, name="Tàu hủ basa Agifish (túi 1kg)", price="104760", cat="Ăn vặt - Thả lẩu"),
        _lbf_rec(pid=18567, name="Cá nục Nhật đóng gói size 200-400g", price="35000", cat="Thủy - Hải Sản đóng gói", suffix="/500g"),
        _lbf_rec(pid=12614, name="Ba chỉ bò Mỹ/ Canada nguyên tấm", price="0", cat="Thịt bò Mỹ"),
        _lbf_rec(pid=18402, name="Ba chỉ bò Canada JBS/ Diamon", price="205000", cat="Thịt bò Canada", suffix="/kg"),
        _lbf_rec(pid=17607, name="Bắp cá lóc trâu Ấn Độ M64 Allana", price="0", cat="Thịt trâu Ấn Độ"),
        _lbf_rec(pid=18413, name="Lạp xưởng nướng đá phô mai Merci 500g", price="71000", cat="Thực phẩm Merci", suffix="/hộp"),
    ]
    payloads = [ad.to_raw_payload(r) for r in recs]
    assert payloads[0]["category_code"] == "frozen_meat" and payloads[0]["brand"] == "Allana" and payloads[0]["origin_country"] == "IN"
    # Suffix /Kg overrides "2.5kg" block weight!
    assert payloads[1]["category_code"] == "butter_cheese" and payloads[1]["brand"] == "DMK" and payloads[1]["unit"] == "kg" and payloads[1]["net_content_value"] == "1"
    assert payloads[2]["category_code"] == "processed_seafood" and payloads[2]["unit"] == "bag" and payloads[2]["brand"] == "Agifish"
    # Suffix /500g overrides range "200-400g"!
    assert payloads[3]["category_code"] == "frozen_seafood_bulk" and payloads[3]["unit"] == "pack" and payloads[3]["net_content_value"] == "500" and payloads[3]["origin_country"] == "JP"
    assert payloads[4]["origin_country"] is None and payloads[4]["origin_region"] is not None
    assert payloads[5]["brand"] is None  # dual-brand slash held pending
    assert payloads[6]["category_code"] == "frozen_meat"  # NOT frozen_seafood!
    assert payloads[7]["category_code"] == "processed_meat" and payloads[7]["unit"] == "box"  # NOT butter_cheese!

    db_file = tmp_path / "lbf.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 6 and r1.quarantined_count == 2
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 6 and r2.quarantined_count == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 6
    engine.dispose()


def test_labanfood_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_lbf_rec()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = LabanfoodClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(LabanfoodClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HAN,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
