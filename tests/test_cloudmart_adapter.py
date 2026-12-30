from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.cloudmart_adapter import CloudMartAdapter
from fnb_supplier_api.connectors.cloudmart_client import CloudMartAPIError, CloudMartClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_cloudmart import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _cm_record(
    *,
    pid: int = 18434,
    name: str = "Syrup Giffard Pina Colada (Dừa & Dứa) 1L – Chai",
    sku: str = "3180290033890",
    price: str = "265200",
    short_desc: str = "",
    categories: list[dict] | None = None,
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": sku,
        "permalink": f"https://cloudmart.vn/san-pham/p-{pid}/",
        "prices": {"price": price, "currency_code": "VND"},
        "short_description": short_desc,
        "description": "",
        "categories": categories if categories is not None else [{"id": 190, "name": "Syrup Các Loại"}],
        "brands": [],
    }


def test_cloudmart_client_fails_loudly_and_checks_total() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_cm_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    with CloudMartClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HAN") == (0, [])
        tot, items = c.fetch_region_products("HCM")
        assert tot == 1 and len(items) == 1

    inc_handler = lambda _req: httpx.Response(200, json=[_cm_record()], headers={"X-WP-Total": "5", "X-WP-TotalPages": "1"})
    with CloudMartClient(delay_sec=0.0, transport=httpx.MockTransport(inc_handler)) as c:
        with pytest.raises(CloudMartAPIError):
            c.fetch_catalog()

    err_handler = lambda _req: httpx.Response(503, text="down")
    with CloudMartClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(CloudMartAPIError):
            c.fetch_catalog()


def test_cloudmart_adapter_zero_fabrication_unique_sku_and_idempotent(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 3, 30, tzinfo=UTC)
    adapter_dad = CloudMartAdapter(region_code="DAD", fetched_at=t1)
    adapter_hcm = CloudMartAdapter(region_code="HCM", fetched_at=t1)

    # 1. Priced item with no VAT disclosure -> accepted as price_vat_basis="unknown" (zero fabrication!)
    p1 = adapter_dad.to_raw_payload(_cm_record())
    assert p1["brand"] == "Giffard"
    assert p1["unit"] == "bottle" and p1["net_content_value"] == 1.0 and p1["net_content_unit"] == "l"
    assert p1["source"]["price_includes_vat"] is None
    assert p1["source"]["source_sku"] == "CM-18434"
    assert p1["source"]["platform"] == "cloudmart_dad"

    # 2. Carton parenthetical stripped before pack size parsing
    p2 = adapter_hcm.to_raw_payload(
        _cm_record(
            pid=18618,
            name="Kem sữa phô mai Cheddad Nhất Hương 500g (24h/t) – Hộp",
            price="0",
            categories=[{"id": 187, "name": "Kem sữa béo Các Loại"}],
        )
    )
    assert p2["brand"] == "Nhất Hương"
    assert p2["unit"] == "box" and p2["net_content_value"] == 500.0 and p2["net_content_unit"] == "g"
    assert p2["source"]["platform"] == "cloudmart_hcm"
    assert p2["source"]["source_sku"] == "CM-18618"

    # 3. Duplicate upstream SKU -> distinct CM-{pid} keys
    p_a = adapter_dad.to_raw_payload(_cm_record(pid=1, sku="DUP"))
    p_b = adapter_dad.to_raw_payload(_cm_record(pid=2, sku="DUP"))
    assert p_a["source"]["source_sku"] != p_b["source"]["source_sku"]

    # 4. Round 2 regressions: Vico Pure Rich != Rich's, Hủ -> jar, 2g*20 túi -> 40g, 750mlx12 -> 750ml, Gia Lai VN
    p_vico = adapter_dad.to_raw_payload(_cm_record(pid=12830, name="Nước Cốt Dừa Vico Pure Rich Coconut Milk 1L (12 hộp/ thùng)"))
    assert p_vico["brand"] == "Vico" and p_vico["unit"] == "box" and p_vico["net_content_value"] == 1.0

    p_jar = adapter_dad.to_raw_payload(_cm_record(pid=15875, name="Mứt thơm 500g – Hủ"))
    assert p_jar["unit"] == "jar" and p_jar["net_content_value"] == 500.0

    p_savo = adapter_dad.to_raw_payload(_cm_record(pid=13228, name="Savo Trà Thái Xanh Hộp 2g*20 túi ( ( 24 hộp /thùng ) – Hộp", price="0"))
    assert p_savo["unit"] == "box" and p_savo["net_content_value"] == 40.0 and p_savo["net_content_unit"] == "g"

    p_dv = adapter_dad.to_raw_payload(_cm_record(pid=6077, name="Syrup DaVinci 750mlx12 – Chai"))
    assert p_dv["unit"] == "bottle" and p_dv["net_content_value"] == 750.0 and p_dv["net_content_unit"] == "ml"

    p_gl = adapter_dad.to_raw_payload(_cm_record(pid=10727, name="Hạt dưa Trường Đạt 40gr", short_desc="Xuất xứ: Gia Lai, Việt Nam"))
    assert p_gl["origin_country"] == "VN"

    db_file = tmp_path / "cm.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p1, p2])
        assert r1.accepted_count == 2 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
        p1_offer = session.scalar(select(Offer).where(Offer.source_sku == "CM-18434"))
        assert p1_offer is not None
        assert p1_offer.unit_price is None
        assert p1_offer.total_price is None
        assert p1_offer.source_raw_price == Decimal("265200")
        assert p1_offer.source_price_includes_vat is None
        r2 = ingest_batch(session, [p2])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_cloudmart_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_cm_record(pid=16059, price="0", name="Siro Monin 700ml – Chai")], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = CloudMartClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(CloudMartClient, "__init__", patched_init)

    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HCM,HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
