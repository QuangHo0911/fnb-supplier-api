from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.hifood_adapter import HiFoodAdapter
from fnb_supplier_api.connectors.hifood_client import HiFoodAPIError, HiFoodClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_hifood import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _hf_record(
    *,
    pid: int = 36722582,
    name: str = "Dầu ô liu hữu cơ Green Diamond chai 250ml | 500ml",
    product_type: str = "Dầu ô liu",
    vendor: str = "Dầu & Giấm Hanoli Hy Lạp",
    summary: str = "<p>Thương hiệu: Green Diamond</p><p>Xuất xứ: Hy Lạp</p>",
    variants: list[dict] | None = None,
) -> dict:
    return {
        "id": pid,
        "name": name,
        "alias": "dau-o-liu",
        "vendor": vendor,
        "product_type": product_type,
        "summary": summary,
        "content": "",
        "variants": variants
        if variants is not None
        else [
            {"id": 122743310, "title": "250ml", "price": 245000.0, "url": "/dau-o-liu?variant=122743310"},
            {"id": 122795816, "title": "500ml", "price": 450000.0, "url": "/dau-o-liu?variant=122795816"},
        ],
    }


def test_hifood_client_fails_loudly_and_regions() -> None:
    def ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": [_hf_record()]})

    with HiFoodClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        tot, items = c.fetch_region_products("HAN")
        assert tot == 1 and len(items) == 1

    err_handler = lambda _req: httpx.Response(503, text="down")
    with HiFoodClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(HiFoodAPIError):
            c.fetch_region_products("HAN")


def test_hifood_adapter_variants_zero_fabrication_and_idempotent(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 4, 0, tzinfo=UTC)
    adapter = HiFoodAdapter(fetched_at=t1)

    rows = adapter.to_raw_payloads_for_product(_hf_record())
    assert len(rows) == 2
    assert rows[0]["brand"] == "Green Diamond"
    assert rows[0]["origin_country"] == "GR"
    assert rows[0]["unit"] == "bottle" and rows[0]["net_content_value"] == 250.0
    assert rows[1]["unit"] == "bottle" and rows[1]["net_content_value"] == 500.0
    assert rows[0]["source"]["price_includes_vat"] is None
    assert rows[0]["source"]["source_sku"] == "HF-36722582-122743310"

    # Zero-price branded item -> accepted with unit_price=None
    p_zero = adapter.to_raw_payloads_for_product(
        _hf_record(
            pid=100,
            name="Bơ lạt Anchor 227g",
            product_type="Bơ",
            summary="Thương hiệu: Anchor<br>Xuất xứ: New Zealand",
            variants=[{"id": 200, "title": "Default Title", "price": 0.0, "url": "/bo-lat?variant=200"}],
        )
    )[0]
    assert p_zero["brand"] == "Anchor" and p_zero["origin_country"] == "NZ"
    assert p_zero["source"]["raw_price"] is None

    # Round 2 regressions: range -> None, multipack, variant unit precedence, per-kg override, brand/origin cleanup
    p_rng = adapter.to_raw_payloads_for_product(
        _hf_record(pid=1, name="Bắp bò 14 - 18kg", product_type="Thịt bò", summary="Thương hiệu: 1. Ralphs: Bò Úc thả ăn cỏ<br>Xuất xứ: Fonterra Limited", variants=[{"id": 1, "title": "Default Title", "price": 0.0, "url": "/b?variant=1"}])
    )[0]
    assert p_rng["net_content_value"] is None and p_rng["brand"] is None and p_rng["origin_country"] is None

    p_rib = adapter.to_raw_payloads_for_product(
        _hf_record(pid=2, name="Thăn vai bò Úc khay 400g - 500g", product_type="Thịt bò", summary="Giá bán: 590.000đ / kg", variants=[{"id": 2, "title": "Default Title", "price": 590000.0, "url": "/r?variant=2"}])
    )[0]
    assert p_rib["unit"] == "kg" and p_rib["net_content_value"] == 1.0

    p_mp = adapter.to_raw_payloads_for_product(
        _hf_record(pid=3, name="Sữa tươi Anchor", product_type="Sữa tươi", summary="Thương hiệu: Anchor", variants=[{"id": 3, "title": "Thùng 12 hộp 1L", "price": 660000.0, "url": "/s?variant=3"}])
    )[0]
    assert p_mp["unit"] == "carton" and p_mp["net_content_value"] == 12.0 and p_mp["net_content_unit"] == "l"

    p_vu = adapter.to_raw_payloads_for_product(
        _hf_record(pid=4, name="Muối gói 100g | lọ 200g", product_type="Muối", summary="", vendor="Gia vị", variants=[{"id": 4, "title": "Gói 100g", "price": 10000.0, "url": "/m?variant=4"}])
    )[0]
    assert p_vu["unit"] == "pack" and p_vu["net_content_value"] == 100.0 and p_vu["brand"] is None

    p_ing = adapter.to_raw_payloads_for_product(
        _hf_record(pid=5, name="Bánh trà xanh", product_type="Bánh mì", summary="Xuất xứ: Nhật Bản (bột trà xanh)", variants=[{"id": 5, "title": "Default Title", "price": 0.0, "url": "/t?variant=5"}])
    )[0]
    assert p_ing["origin_country"] is None

    p_vn = adapter.to_raw_payloads_for_product(
        _hf_record(pid=6, name="Xoài", product_type="Hoa quả", summary="Xuất xứ: Cao Lãnh, Đồng Tháp, Việt Nam", variants=[{"id": 6, "title": "Default Title", "price": 0.0, "url": "/x?variant=6"}])
    )[0]
    assert p_vn["origin_country"] == "VN"

    db_file = tmp_path / "hf.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [rows[0], p_zero])
        assert r1.accepted_count == 2 and r1.quarantined_count == 0
        assert session.scalar(select(func.count(Offer.offer_id))) == 2
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
        r0_offer = session.scalar(select(Offer).where(Offer.source_sku == "HF-36722582-122743310"))
        assert r0_offer is not None
        assert r0_offer.unit_price is None
        assert r0_offer.total_price is None
        assert r0_offer.source_raw_price == Decimal("245000")
        assert r0_offer.source_price_includes_vat is None
        r2 = ingest_batch(session, [p_zero])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 2
    engine.dispose()


def test_hifood_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"products": [_hf_record(pid=100, variants=[{"id": 200, "title": "Default Title", "price": 0.0, "url": "/bo?variant=200"}])]},
        )

    orig = HiFoodClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(HiFoodClient, "__init__", patched_init)

    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
