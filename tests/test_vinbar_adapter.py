from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.vinbar_adapter import VinbarAdapter
from fnb_supplier_api.connectors.vinbar_client import VinbarAPIError, VinbarClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_vinbar import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _vb_record(
    *,
    pid: int = 1078337053,
    title: str = "Siro Torani Dâu 750ml (12 chai/thùng)",
    handle: str = "siro-torani-dau-750ml",
    vendor: str = "TORANI",
    product_type: str = "SIRO TORANI",
    price: str = "185000",
    vid: int = 1178375766,
) -> dict:
    return {
        "id": pid,
        "title": title,
        "handle": handle,
        "vendor": vendor,
        "product_type": product_type,
        "variants": [{"id": vid, "title": "Default Title", "price": price, "sku": "SP1"}],
    }


def test_vinbar_client_fails_loudly_and_regions() -> None:
    def ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": [_vb_record()]})

    with VinbarClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HAN") == (0, [])
        assert c.fetch_region_products("DAD") == (0, [])
        tot, items = c.fetch_region_products("HCM")
        assert tot == 1 and len(items) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with VinbarClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(VinbarAPIError):
            c.fetch_region_products("HCM")


def test_vinbar_adapter_vat_vendor_hygiene_and_idempotent(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 4, 30, tzinfo=UTC)
    adapter = VinbarAdapter(fetched_at=t1)

    # 1. Priced item: site-wide VAT included, NO % rate -> accepted as included_vat (zero fabrication of vat_rate!)
    p1 = adapter.to_raw_payloads_for_product(_vb_record())[0]
    assert p1["brand"] == "Torani"
    assert p1["source"]["price_includes_vat"] is True
    assert p1["vat_rate"] is None
    assert p1["net_content_value"] == 750.0 and p1["net_content_unit"] == "ml"
    assert p1["source"]["source_sku"] == "VB-1078337053-1178375766"

    # 2. Country in vendor ("Việt Nam") -> origin=VN, brand=None (NOT brand="Việt Nam"!)
    p_vn = adapter.to_raw_payloads_for_product(_vb_record(pid=2, vendor="Việt Nam", title="Trà 500g", product_type="trà", price="0", vid=22))[0]
    assert p_vn["brand"] is None and p_vn["origin_country"] == "VN"

    # 3. Zero-price branded item -> accepted with unit_price=None
    p_zero = adapter.to_raw_payloads_for_product(_vb_record(pid=3, price="0", vid=33))[0]
    assert p_zero["source"]["raw_price"] is None and p_zero["source"]["price_includes_vat"] is None

    # 4. Round 2 regressions: Vietnamese GÓI/LƯỠI/LÁ != g/l, N/A/OEM/product-title vendor, multipacks, equipment 150KG, NBSP
    p_vn_w = adapter.to_raw_payloads_for_product(_vb_record(pid=4, vendor="N/A", title="RONG BIỂN\xa0100 LÁ/GÓI", product_type="Khác", vid=44))[0]
    assert p_vn_w["brand"] is None and p_vn_w["net_content_value"] is None and "\xa0" not in p_vn_w["product_name"]

    p_desc_v = adapter.to_raw_payloads_for_product(_vb_record(pid=5, vendor="BỘT BÉO MALAYSIA", title="Bột béo 1kg", product_type="Bột", vid=55))[0]
    assert p_desc_v["brand"] is None and p_desc_v["origin_country"] == "MY"

    p_mp = adapter.to_raw_payloads_for_product(_vb_record(pid=6, vendor="COZY", title="COZY HỒNG TRÀ 50 TÚI x 2G", product_type="trà", vid=66))[0]
    assert p_mp["brand"] == "Cozy" and p_mp["net_content_value"] == 100.0 and p_mp["net_content_unit"] == "g"

    p_eq = adapter.to_raw_payloads_for_product(_vb_record(pid=7, vendor="Hicon", title="MÁY LÀM ĐÁ HICON 150KG", product_type="Khác", price="0", vid=77))[0]
    assert p_eq["net_content_value"] is None

    p_ct = adapter.to_raw_payloads_for_product(_vb_record(pid=8, vendor="Oreo", title="BÁNH OREO 119.6 GR (24 CÂY/THÙNG) - BÁN NGUYÊN THÙNG", product_type="Khác", vid=88))[0]
    assert p_ct["unit"] == "carton" and p_ct["net_content_value"] is None

    p_sku = adapter.to_raw_payloads_for_product(_vb_record(pid=9, vendor="PHÚC LONG", title="PHÚC LONG TRÀ XANH 15 - 500G", product_type="trà", vid=99))[0]
    assert p_sku["brand"] == "Phúc Long" and p_sku["net_content_value"] == 500.0

    p_in = adapter.to_raw_payloads_for_product(_vb_record(pid=10, vendor="GOLDEN FARM", title="SIRO GOLDEN FARM 700ML (12 CHAI/THÙNG)", product_type="SIRO GOLDEN FARM", vid=1010))[0]
    assert p_in["unit"] == "bottle" and p_in["net_content_value"] == 700.0

    db_file = tmp_path / "vb.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p1, p_zero])
        assert r1.accepted_count == 2 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
        p1_offer = session.scalar(select(Offer).where(Offer.source_sku == "VB-1078337053-1178375766"))
        assert p1_offer is not None
        assert p1_offer.unit_price is None
        assert p1_offer.total_price == Decimal("185000")
        assert p1_offer.vat_rate is None
        assert p1_offer.source_price_includes_vat is True
        r2 = ingest_batch(session, [p_zero])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_vinbar_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": [_vb_record(pid=3, price="0", vid=33)]})

    orig = VinbarClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(VinbarClient, "__init__", patched_init)

    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM,HAN,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
