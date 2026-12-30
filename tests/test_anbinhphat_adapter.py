from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.anbinhphat_adapter import AnbinhphatAdapter
from fnb_supplier_api.connectors.anbinhphat_client import AnbinhphatAPIError, AnbinhphatClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_anbinhphat import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _abp_record(
    *,
    pid: int = 15,
    name: str = "Nước khoáng Lavie 500ml (24 chai/thùng)",
    price: str = "95000",
    suffix: str = "/ thùng",
    cat_name: str = "Nước LaVie",
    short_desc: str = "Xuất xứ: Việt Nam",
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": f"NK{pid}",
        "permalink": f"https://anbinhphat.com/p-{pid}/",
        "prices": {"price": price},
        "price_html": f'<span class="woocommerce-Price-amount">{price}₫</span> <small class="woocommerce-price-suffix">{suffix}</small>',
        "short_description": short_desc,
        "description": "",
        "categories": [{"id": 1, "name": cat_name}],
    }


def test_anbinhphat_client_fails_loudly_and_regions() -> None:
    ok_handler = lambda _req: httpx.Response(200, json=[_abp_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with AnbinhphatClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        tot, items = c.fetch_region_products("HCM")
        assert tot == 1 and len(items) == 1
        with pytest.raises(AnbinhphatAPIError):
            c.fetch_region_products("DAD")

    err_handler = lambda _req: httpx.Response(503, text="down")
    with AnbinhphatClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(AnbinhphatAPIError):
            c.fetch_catalog()


def test_anbinhphat_adapter_suffix_brands_origin_and_idempotency(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 6, 0, tzinfo=UTC)
    adapter = AnbinhphatAdapter(fetched_at=t1)
    records = [
        _abp_record(pid=15),
        _abp_record(pid=3295, name="Gạo thơm A An ST25 túi 5kg", price="37000", suffix="/kg", cat_name="Gạo AAn", short_desc=""),
        _abp_record(pid=7105, name="Nước suối chai nhỏ 250ml Hikari (24 chai/thùng)", price="70000", suffix="/ thùng", cat_name="Nước Satori", short_desc=""),
        _abp_record(pid=114, name="Gạo Tám Thơm", price="23000", suffix="/kg", cat_name="Gạo đặc sản", short_desc=""),
        _abp_record(pid=7412, name="Gạo lứt Ngọc Đỏ Ông Thọ (túi 1kg)", price="47000", suffix="/kg", cat_name="Gạo lứt", short_desc="Thương hiệu: Gạo Ông Thọ"),
        _abp_record(pid=282, name="Gạo Long Châu 66", price="40000", suffix="/kg", cat_name="Gạo hút chân không", short_desc=""),
        _abp_record(pid=3537, name="Gạo ST25 túi 5kg hút chân không", price="32000", suffix="/kg", cat_name="Gạo hút chân không", short_desc=""),
    ]
    records[5]["description"] = "Đóng túi hút chân không trọng lượng 5kg tại Nhà Máy Chế Biến Lương Thực Cỏ May."
    records[6]["description"] = "Người tiêu dùng cũng quen gọi là gạo Ông Cua."
    payloads = [adapter.to_raw_payload(r) for r in records]

    # La Vie carton 24 x 500ml = 12 l, VAT included (no % disclosed), VN from Xuất xứ
    assert payloads[0]["brand"] == "La Vie" and payloads[0]["unit"] == "carton"
    assert payloads[0]["net_content_value"] == "12" and payloads[0]["net_content_unit"] == "l"
    assert payloads[0]["origin_country"] == "VN" and payloads[0]["source"]["price_includes_vat"] is True

    # Price suffix /kg beats "túi 5kg" in title!
    assert payloads[1]["category_code"] == "rice_grain" and payloads[1]["brand"] == "A An"
    assert payloads[1]["unit"] == "kg" and payloads[1]["net_content_value"] == "1"

    # HG-BRAND-07: Hikari in title beats WP category Nước Satori!
    assert payloads[2]["brand"] == "Hikari" and payloads[2]["net_content_value"] == "6"

    # Unbranded bulk rice accepted under CONDITIONAL policy
    assert payloads[3]["brand"] is None and payloads[3]["brand_status"] == "unbranded" and payloads[3]["is_packaged"] is False

    # Gạo Ông Thọ kept distinct from Vinamilk ÔNG THỌ slug
    assert payloads[4]["brand"] == "Gạo Ông Thọ"
    # Cỏ May extracted from explicit manufacturer clause in description
    assert payloads[5]["brand"] == "Cỏ May" and payloads[5]["is_packaged"] is True
    # Comparison prose does NOT assign Ông Cua; bagged rice is packaged -> BRAND_REQUIRED pending (SP-05)
    assert payloads[6]["brand"] is None and payloads[6]["is_packaged"] is True

    db_file = tmp_path / "abp.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, payloads)
        assert r1.accepted_count == 6 and r1.quarantined_count == 1
        assert session.scalar(select(func.count(Offer.offer_id))) == 6
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 6
        r2 = ingest_batch(session, payloads)
        assert r2.accepted_count == 0 and r2.updated_count == 6 and r2.quarantined_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 6
    engine.dispose()


def test_anbinhphat_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _req: httpx.Response(200, json=[_abp_record()], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = AnbinhphatClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(AnbinhphatClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
