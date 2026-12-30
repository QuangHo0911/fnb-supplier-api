from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.qkawine_adapter import QkawineAdapter
from fnb_supplier_api.connectors.qkawine_client import QkawineAPIError, QkawineClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_qkawine import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _qka_sample() -> list[dict]:
    return [
        {"id": 1, "sku": "W1", "name": "Tequila 1800 Anejo", "permalink": "https://qkawine.com/san-pham/tequila-1800-anejo/", "prices": {"price": "1050000", "currency_minor_unit": 0}, "categories": [{"name": "Tequila"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "1800 Tequila"}]}, {"taxonomy": "pa_xuat-xu", "terms": [{"name": "Mexico"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "750 ml"}]}]},
        {"id": 2, "sku": "W2", "name": "Rượu Beluga Noble\xa0Export", "permalink": "https://qkawine.com/san-pham/beluga/", "prices": {"price": "525000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vodka"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Beluga"}]}, {"taxonomy": "pa_xuat-xu", "terms": [{"name": "Nga"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "700 ml"}]}]},
        {"id": 3, "sku": "W3", "name": "Ly Whisky Riedel 350ml", "permalink": "https://qkawine.com/san-pham/ly/", "prices": {"price": "900000", "currency_minor_unit": 0}, "categories": [{"name": "Ly Whisky"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Riedel"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "350 ml"}]}]},
        {"id": 4, "sku": "W4", "name": "Ballantine\u2019s Finest", "permalink": "https://qkawine.com/san-pham/b/", "prices": {"price": "0", "currency_minor_unit": 0}, "categories": [{"name": "Scotch Whisky"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Ballantine\u2019s"}]}, {"taxonomy": "pa_xuat-xu", "terms": [{"name": "Scotland"}]}]},
    ]


def test_qkawine_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json=_qka_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with QkawineClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 1 and len(items) == 1
        assert c.fetch_region_products("HCM") == (0, [])
        with pytest.raises(QkawineAPIError):
            c.fetch_region_products("SGN_BAD")
    with QkawineClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(QkawineAPIError):
            c.fetch_region_products("HAN")


def test_qkawine_adapter_attrs_glassware_hygiene_and_idempotency(tmp_path: Path) -> None:
    ad = QkawineAdapter(fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    pls = [ad.to_raw_payload(r) for r in _qka_sample()]
    assert pls[0]["brand"] == "1800 Tequila" and pls[0]["origin_country"] == "MX" and pls[0]["net_content_value"] == "750"
    assert "\xa0" not in pls[1]["product_name"] and pls[1]["origin_country"] == "RU"
    assert pls[2]["category_code"] == "kitchen_equipment" and pls[2]["net_content_value"] is None
    assert pls[3]["brand"] == "Ballantine's" and pls[3]["origin_country"] == "GB" and pls[3]["source"]["raw_price"] is None
    assert pls[0]["source"]["price_includes_vat"] is False

    # Round 2 regressions: carton beer 24x330ml, multi-size Fever-Tree, Pierre Zero 0%, Brugal DO, Gin Gordon's
    beer_c = ad.to_raw_payload({"id": 5, "sku": "W5", "name": "Bia Asahi Super Dry 5% – thùng 24 lon 330ml", "permalink": "https://qkawine.com/b/", "prices": {"price": "690000", "currency_minor_unit": 0}, "categories": [{"name": "Bia nhập khẩu"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Asahi"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "330 ml"}]}]})
    assert beer_c["unit"] == "carton" and beer_c["net_content_value"] == "7920" and beer_c["net_content_unit"] == "ml"
    ft = ad.to_raw_payload({"id": 6, "sku": "W6", "name": "Fever-Tree Mediterranean Tonic Water", "permalink": "https://qkawine.com/f/", "prices": {"price": "65000", "currency_minor_unit": 0}, "categories": [{"name": "Nước Tonic & Soda"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Fever-Tree"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "200 ml"}, {"name": "500 ml"}]}]})
    assert ft["net_content_value"] is None
    p0 = ad.to_raw_payload({"id": 7, "sku": "W7", "name": "Torres Natureo De-Alcoholized Syrah", "permalink": "https://qkawine.com/t/", "prices": {"price": "560000", "currency_minor_unit": 0}, "categories": [{"name": "Vang đỏ"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Natureo"}]}]})
    assert p0["category_code"] == "beverage_rtd"
    br = ad.to_raw_payload({"id": 8, "sku": "W8", "name": "Rum Brugal 1888", "permalink": "https://qkawine.com/r/", "prices": {"price": "1100000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Rum"}], "attributes": [{"taxonomy": "pa_thuong-hieu", "terms": [{"name": "Brugal"}]}, {"taxonomy": "pa_xuat-xu", "terms": [{"name": "Dominica"}]}]})
    assert br["origin_country"] == "DO"

    db_file = tmp_path / "qka.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, pls)
        assert r1.accepted_count == 4 and r1.quarantined_count == 0
        r2 = ingest_batch(session, pls)
        assert r2.accepted_count == 0 and r2.updated_count == 4
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
    engine.dispose()


def test_qkawine_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json=_qka_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = QkawineClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(QkawineClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
