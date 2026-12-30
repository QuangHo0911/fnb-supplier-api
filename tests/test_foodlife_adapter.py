from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.foodlife_adapter import FoodLifeAdapter
from fnb_supplier_api.connectors.foodlife_client import FoodLifeAPIError, FoodLifeClient
from fnb_supplier_api.db import Base, Offer, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_foodlife import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _fl_record(
    *,
    pid: int = 4426,
    name: str = "Phi lê cá cơm ngâm dầu Casa Rinaldi 720g (Ý)",
    price: str = "876000",
    short_desc: str = "<ul><li><strong>Giá lẻ:</strong> 876.000đ/hũ 720g (chưa bao gồm VAT 10%)</li><li><strong>Xuất xứ:</strong> Ý</li></ul>",
    categories: list[dict] | None = None,
    brands: list[dict] | None = None,
) -> dict:
    return {
        "id": pid,
        "name": name,
        "sku": "",
        "permalink": f"https://foodlife.com.vn/p-{pid}/",
        "prices": {"price": price, "currency_code": "VND"},
        "short_description": short_desc,
        "description": "",
        "categories": categories if categories is not None else [{"id": 400, "name": "SỐT"}],
        "brands": brands if brands is not None else [{"name": "BÁCH PHÚC PHƯƠNG"}],
    }


def test_foodlife_client_fails_loudly_and_checks_total() -> None:
    def ok_handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(
            200,
            json=[_fl_record()],
            headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"},
        )

    with FoodLifeClient(delay_sec=0.0, transport=httpx.MockTransport(ok_handler)) as c:
        assert c.fetch_region_products("HCM") == (0, [])
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1

    # Incomplete pagination fails loudly
    inc_handler = lambda _req: httpx.Response(200, json=[_fl_record()], headers={"X-WP-Total": "5", "X-WP-TotalPages": "1"})
    with FoodLifeClient(delay_sec=0.0, transport=httpx.MockTransport(inc_handler)) as c:
        with pytest.raises(FoodLifeAPIError):
            c.fetch_region_products("DAD")

    err_handler = lambda _req: httpx.Response(503, text="down")
    with FoodLifeClient(delay_sec=0.0, transport=httpx.MockTransport(err_handler)) as c:
        with pytest.raises(FoodLifeAPIError):
            c.fetch_region_products("DAD")


def test_foodlife_adapter_zero_fabrication_and_idempotent(tmp_path: Path) -> None:
    t1 = datetime(2026, 12, 30, 2, 0, tzinfo=UTC)
    adapter = FoodLifeAdapter(fetched_at=t1)

    # 1. Explicit chưa VAT 10%, NO manufacturer brand (do NOT copy distributor BÁCH PHÚC PHƯƠNG!) -> quarantined BRAND_REQUIRED
    p_no_brand = adapter.to_raw_payload(_fl_record(name="Phi lê cá cơm ngâm dầu 720g (Ý)"))
    assert p_no_brand["brand"] is None
    assert p_no_brand["source"]["price_includes_vat"] is False
    assert p_no_brand["vat_rate"] == 10
    assert p_no_brand["origin_country"] == "IT"
    assert p_no_brand["unit"] == "jar"
    assert p_no_brand["net_content_value"] == 720.0 and p_no_brand["net_content_unit"] == "g"

    # 1b. Explicit "Thương hiệu: Casa Rinaldi" + chưa VAT 10% -> accepted!
    p_casa = adapter.to_raw_payload(
        _fl_record(
            pid=4426,
            name="Phi lê cá cơm ngâm dầu Casa Rinaldi 720g (Ý)",
            short_desc="Thương hiệu: Casa Rinaldi<br>Xuất xứ: Ý (Italy)<br>Giá: 876.000đ/hũ 720g (chưa bao gồm VAT 10%)",
        )
    )
    assert p_casa["brand"] == "Casa Rinaldi"
    assert p_casa["unit"] == "jar" and p_casa["net_content_value"] == 720.0

    # 1c. Pack slash, block weight, dual origin, HTML-entity SKU, ignored placeholders
    p_roe = adapter.to_raw_payload(
        _fl_record(pid=3688, name="Trứng cá hồi 500gr/pack (JAPAN)", short_desc="Giá: 1.400.000đ/hộp 500gr (chưa bao gồm VAT)")
    )
    assert p_roe["unit"] == "box" and p_roe["net_content_value"] == 500.0 and p_roe["net_content_unit"] == "g"
    assert p_roe["origin_country"] == "JP"

    p_slash = adapter.to_raw_payload(_fl_record(pid=1491, name="Kim Chi 10KG/PACK", short_desc=""))
    assert p_slash["unit"] == "pack" and p_slash["net_content_value"] == 10.0 and p_slash["net_content_unit"] == "kg"

    p_dual = adapter.to_raw_payload(_fl_record(pid=1442, name="Thịt bò", short_desc="Xuất xứ: MỸ – BRAZIL"))
    assert p_dual["origin_country"] is None and p_dual["origin_region"] == "MỸ – BRAZIL"

    rec_html = _fl_record(pid=2079, name="Bò", short_desc="Thương hiệu: (Cập nhật theo thương hiệu cụ thể)")
    rec_html["sku"] = "&#8220;ĐÙI LÁ CỜ BÒ &#8211; OUTSIDE FLAT BEEF&#8221;"
    p_html = adapter.to_raw_payload(rec_html)
    assert p_html["source"]["source_sku"] == "“ĐÙI LÁ CỜ BÒ – OUTSIDE FLAT BEEF”"
    assert p_html["brand"] is None

    p_nissi = adapter.to_raw_payload(_fl_record(pid=2080, name="Mực tẩm", short_desc="", categories=[{"id": 1, "name": "NISSI - NH. NHẬT"}]))
    assert p_nissi["brand"] == "Nissi"

    # 2. Anchor category + zero price -> accepted w/ unit_price=None
    p_anchor = adapter.to_raw_payload(
        _fl_record(
            pid=100,
            name="Bơ Lạt Anchor 1kg",
            price="0",
            short_desc="",
            categories=[{"id": 432, "name": "ANCHOR"}],
        )
    )
    assert p_anchor["brand"] == "Anchor"
    assert p_anchor["source"]["raw_price"] is None
    assert p_anchor["source"]["price_includes_vat"] is None

    # 3. Missing VAT flag with price: unbranded frozen beef -> quarantined for BRAND_REQUIRED (NOT VAT!),
    #    while branded frozen beef -> accepted as price_vat_basis="unknown" (zero fabrication!).
    p_no_vat = adapter.to_raw_payload(
        _fl_record(
            pid=101,
            name="Thịt bò Mỹ 1kg",
            price="320000",
            short_desc="Xuất xứ: Mỹ",
            categories=[{"id": 391, "name": "THỊT BÒ MỸ"}],
        )
    )
    assert p_no_vat["source"]["price_includes_vat"] is None
    assert p_no_vat["origin_country"] == "US"

    p_no_vat_branded = adapter.to_raw_payload(
        _fl_record(
            pid=102,
            name="Đầu Gầu Bò Vinabeef 1kg",
            price="265000",
            short_desc="Thương hiệu: Vinabeef<br>Xuất xứ: Việt Nam",
            categories=[{"id": 391, "name": "THỊT BÒ MỸ"}],
        )
    )
    assert p_no_vat_branded["source"]["price_includes_vat"] is None
    assert p_no_vat_branded["brand"] == "Vinabeef"

    # Smoked/breaded seafood stays on REQUIRED processed_seafood (must NOT slip into frozen_seafood_bulk!)
    p_smoked = adapter.to_raw_payload(
        _fl_record(pid=103, name="Cá hồi xông khói 200gr", price="150000", short_desc="", categories=[{"id": 10, "name": "CÁ"}])
    )
    assert p_smoked["category_code"] == "processed_seafood" and p_smoked["brand"] is None

    db_file = tmp_path / "fl.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, [p_no_brand, p_anchor, p_no_vat, p_no_vat_branded])
        assert r1.accepted_count == 3 and r1.quarantined_count == 1
        assert r1.results[0].reason_code == "BRAND_REQUIRED"
        assert session.scalar(select(func.count(Offer.offer_id))) == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        bulk_offer = session.scalar(select(Offer).where(Offer.source_sku == "FL-101"))
        assert bulk_offer is not None
        assert bulk_offer.category_code == "frozen_meat_bulk"
        assert bulk_offer.brand_status == "unbranded"
        assert bulk_offer.unit_price is None and bulk_offer.total_price is None
        no_vat_offer = session.scalar(select(Offer).where(Offer.source_sku == "FL-102"))
        assert no_vat_offer is not None
        assert no_vat_offer.category_code == "frozen_meat"
        assert no_vat_offer.unit_price is None
        assert no_vat_offer.total_price is None
        assert no_vat_offer.source_raw_price == Decimal("265000")
        assert no_vat_offer.source_price_includes_vat is None
        # Re-ingest same zero-price item -> updated, no extra history
        r2 = ingest_batch(session, [p_anchor])
        assert r2.updated_count == 1
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
    engine.dispose()


def test_foodlife_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "categories" in req.url.path:
            return httpx.Response(200, json=[], headers={"X-WP-TotalPages": "1"})
        return httpx.Response(200, json=[_fl_record(pid=100, price="0", categories=[{"id": 432, "name": "ANCHOR"}], short_desc="")], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})

    orig = FoodLifeClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(FoodLifeClient, "__init__", patched_init)

    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "DAD,HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
