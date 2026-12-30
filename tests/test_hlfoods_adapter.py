from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.hlfoods_adapter import HLFoodsAdapter
from fnb_supplier_api.connectors.hlfoods_client import HLFoodsAPIError, HLFoodsClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_hlfoods import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _hl_record(
    *,
    pid: int = 1468,
    name: str = "Cam Ai Cập",
    price: str = "1000000",
    short_desc: str = "Đơn vị tính: Thùng 15 kg<br>Xuất sứ: Ai Cập",
    cat: str = "Cam",
    sku: str = "",
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": sku,
        "permalink": f"https://hlfoods.vn/san-pham/p-{pid}/",
        "prices": {"price": price},
        "short_description": short_desc,
        "categories": [{"id": 1, "name": cat}],
    }


def test_hlfoods_client_fails_loudly_and_regions() -> None:
    ok_handler = lambda _req: httpx.Response(200, json=[_hl_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with HLFoodsClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        assert c.fetch_region_products("HAN") == (0, [])
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with HLFoodsClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(HLFoodsAPIError):
            c.fetch_region_products("DAD")


def test_hlfoods_adapter_hg_cat_01_origin_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    adapter = HLFoodsAdapter(fetched_at=t1)

    p_cam = adapter.to_raw_payload(_hl_record())
    assert p_cam["category_code"] == "fresh_fruit"
    assert p_cam["origin_country"] == "EG"
    assert p_cam["unit"] == "carton" and p_cam["net_content_value"] == 15.0 and p_cam["net_content_unit"] == "kg"
    assert p_cam["source"]["price_includes_vat"] is None

    # HG-CAT-01: unbranded frozen squid -> frozen_seafood_bulk (OPTIONAL), smoked chicken stays processed_meat (REQUIRED)
    p_squid = adapter.to_raw_payload(
        {
            **_hl_record(pid=1340, name="Mực cấp đông", price="200000", short_desc="", cat="Hải sản đông lạnh", sku="01"),
            "description": "<p>Xuất xứ: Đà Nẵng – Quảng Nam</p>",
        }
    )
    assert p_squid["category_code"] == "frozen_seafood_bulk" and p_squid["origin_country"] == "VN"

    # Culinary style guard: Kim Chi Hàn Quốc (nhà làm, nhập khẩu) -> origin=None
    p_kimchi = adapter.to_raw_payload(
        _hl_record(pid=1991, name="Kim Chi Hàn Quốc", price="79000", short_desc="kimchi hàn quốc nhà làm, kimchi hàn quốc nhập khẩu", cat="Đặc sản đà nẵng")
    )
    assert p_kimchi["origin_country"] is None

    # Body pack spec: Rong Biển Khô 100gr/gói
    p_seaweed = adapter.to_raw_payload(
        {**_hl_record(pid=1813, name="Rong Biển Khô Đà Nẵng", price="69000", short_desc="", cat="Đặc sản khô"), "description": "Trọng lượng : 100gr/ gói"}
    )
    assert p_seaweed["unit"] == "pack" and p_seaweed["net_content_value"] == 100.0 and p_seaweed["net_content_unit"] == "g"

    p_smoked = adapter.to_raw_payload(_hl_record(pid=2103, name="Lườn Ngỗng Xông Khói Nga", price="200000", short_desc="Xuất xứ: Nga", cat="Thực phẩm xông khói", sku="NGONGXK"))
    assert p_smoked["category_code"] == "processed_meat" and p_smoked["brand"] is None and p_smoked["origin_country"] == "RU"

    p_banh = adapter.to_raw_payload(_hl_record(pid=1338, name="Bánh Khô Mè Bà Liễu – 300 Gram", price="40000", short_desc="", cat="Đặc sản đà nẵng"))
    assert p_banh["brand"] == "Bà Liễu" and p_banh["unit"] == "pack" and p_banh["net_content_value"] == 300.0

    db_file = tmp_path / "hl.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p_cam, p_squid, p_smoked, p_banh])
        assert r1.accepted_count == 3 and r1.quarantined_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        r2 = ingest_batch(session, [p_cam, p_squid, p_banh])
        assert r2.accepted_count == 0 and r2.updated_count == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_hlfoods_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_hl_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = HLFoodsClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(HLFoodsClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
