from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.lsplace_adapter import LsplaceAdapter, is_lsplace_non_fnb
from fnb_supplier_api.connectors.lsplace_client import LsplaceAPIError, LsplaceClient
from fnb_supplier_api.db import Base, IngestionQuarantine, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts._scope_guard import record_non_fnb_discards
from fnb_supplier_api.scripts.refresh_lsplace import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _ls_sample() -> list[dict]:
    return [
        {"id": 1, "handle": "macallan-sherry", "title": "Macallan Rượu Whisky Old Sherry Oak", "product_type": "Rượu mạnh", "vendor": "Khác", "body_html": "<p>Xuất xứ: Scotland<br>Khối Lượng: 700ml</p>", "variants": [{"id": 11, "title": "Default Title", "sku": "001", "price": "3050000"}]},
        {"id": 2, "handle": "tarlton-tea", "title": "Tarlton Trà Xanh Phối Vị Matcha", "product_type": "Trà túi lọc", "vendor": "Khác", "body_html": "<p>Xuất xứ: Sri Lanka<br>Khối Lượng: 20x1.5g</p>", "variants": [{"id": 21, "title": "Default Title", "sku": "002", "price": "90000"}]},
        {"id": 3, "handle": "shampoo", "title": "Dầu gội Nivea", "product_type": "Dầu gội & dầu xả", "vendor": "Nivea", "body_html": "", "variants": [{"id": 31, "title": "Default Title", "sku": "003", "price": "120000"}]},
        {"id": 4, "handle": "president-brie", "title": "President Brie 125g", "product_type": "Phomai Brie", "vendor": "President", "body_html": "<p>Xuất xứ: Pháp</p>", "variants": [{"id": 41, "title": "Default Title", "sku": "004", "price": "95000"}]},
        {"id": 5, "handle": "mystery-pasta", "title": "Mì Ý Artisan Đặc Biệt 500g", "product_type": "Mì Ý & Nui", "vendor": "Khác", "body_html": "", "variants": [{"id": 51, "title": "Default Title", "sku": "005", "price": "75000"}]},
    ]


def test_lsplace_client_fails_loudly_and_regions() -> None:
    handler = lambda req: httpx.Response(200, json={"products": _ls_sample()[:2] if req.url.params.get("page", "1") == "1" else []})
    with LsplaceClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 2 and len(items) == 2
        assert c.fetch_region_products("HCM") == (0, [])
        with pytest.raises(LsplaceAPIError):
            c.fetch_region_products("SGN_BAD")
    with LsplaceClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(LsplaceAPIError):
            c.fetch_region_products("HAN")


def test_lsplace_adapter_brands_scope_teabags_and_idempotency(tmp_path: Path) -> None:
    ad = LsplaceAdapter(fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    keep, disc = [], []
    for row in _ls_sample():
        pls = ad.to_raw_payloads_for_product(row)
        (disc if is_lsplace_non_fnb(row["title"], row["product_type"]) else keep).extend(pls)
    assert len(disc) == 1 and disc[0]["source"]["source_sku"] == "003-V31"
    assert keep[0]["brand"] == "Macallan" and keep[0]["origin_country"] == "GB" and keep[0]["net_content_value"] == "700"
    assert keep[1]["brand"] == "Tarlton" and keep[1]["origin_country"] == "LK" and keep[1]["net_content_value"] == "30" and keep[1]["unit"] == "box"
    assert keep[2]["brand"] == "Président" and keep[2]["origin_country"] == "FR"
    assert keep[3]["brand"] is None  # vendor "Khác" MUST NOT become brand!
    curly = ad.to_raw_payload({"id": 9, "handle": "r", "title": "Rayner Essence 28ml", "product_type": "Hương liệu", "vendor": "Rayner\u2019s", "body_html": "<p>Khối Lượng: 0g</p>", "variants": [{"id": 91, "sku": "R9", "price": "50000"}]})
    assert curly["brand"] == "Rayner's" and curly["net_content_value"] == "28" and curly["net_content_unit"] == "ml"

    # Round 2 regressions: London gin bottle, 0% beer, Montes 750ml, LRO hygiene, exact decimal price, Ca đong, lays chips, Sensodyne override
    gin = ad.to_raw_payload({"id": 10, "handle": "gin", "title": "Bombay Sapphire Rượu Gin London Dry 40%", "product_type": "Rượu mạnh", "vendor": "Bombay Sapphire", "body_html": "<p>Dung tích: 750 ml</p>", "variants": [{"id": 101, "sku": "G1", "price": "650000"}]})
    assert gin["unit"] == "bottle" and gin["net_content_value"] == "750"
    beer0 = ad.to_raw_payload({"id": 11, "handle": "b0", "title": "Paulaner Bia Lon Weissbier Không Cồn 0%", "product_type": "Bia lon", "vendor": "Paulaner", "body_html": "", "variants": [{"id": 111, "sku": "B0", "price": "55000"}]})
    assert beer0["category_code"] == "beverage_rtd"
    montes = ad.to_raw_payload({"id": 12, "handle": "m", "title": "Montes Alpha", "product_type": "Vang đỏ", "vendor": "Montes", "body_html": "<p>Khối Lượng: 288g<br>Dung tích: 750 ml.</p>", "variants": [{"id": 121, "sku": "M1", "price": "155999.844"}]})
    assert montes["net_content_value"] == "750" and montes["net_content_unit"] == "ml" and montes["source"]["raw_price"] == "155999.844"
    sunlight = ad.to_raw_payload({"id": 13, "handle": "s", "title": "Sunlight B\u202dioshield", "product_type": "Nước lau sàn & bề mặt", "vendor": "Sunlight", "body_html": "", "variants": [{"id": 131, "sku": "S1", "price": "40000"}]})
    assert "\u202d" not in sunlight["product_name"]
    lays = ad.to_raw_payload({"id": 14, "handle": "l", "title": "Lay's Classic", "product_type": "Khoai tây chiên", "vendor": "Lay's", "body_html": "", "variants": [{"id": 141, "sku": "L1", "price": "20000"}]})
    assert lays["category_code"] == "other_packaged"
    cup = ad.to_raw_payload({"id": 15, "handle": "c", "title": "Good Cook Ca đong 500ml", "product_type": "Dụng cụ làm bếp", "vendor": "Good Cook", "body_html": "", "variants": [{"id": 151, "sku": "C1", "price": "90000"}]})
    assert cup["net_content_value"] is None
    avon = ad.to_raw_payload({"id": 16, "handle": "a", "title": "Avonmore Kem whipping", "product_type": "Kem tươi", "vendor": "Sensodyne", "body_html": "", "variants": [{"id": 1081124500, "sku": "00138506", "price": "120000"}]})
    assert avon["brand"] == "Avonmore"
    assert is_lsplace_non_fnb("Abus Khóa xe đạp", "Các loại khác") is True
    assert is_lsplace_non_fnb("Abus Khoá xe đạp 1100-55", "Các loại khác") is True
    assert is_lsplace_non_fnb("Nivea Men Sữa rửa mặt", "Khác") is True
    assert is_lsplace_non_fnb("Scotch 3M Lõi thay thế lăn bụi", "Mút và khăn lau chuyên dụng") is True
    vissan = ad.to_raw_payload({"id": 17, "handle": "v", "title": "Vissan Thịt hộp bò 2 lát", "product_type": "Thịt hộp", "vendor": "Vissan", "body_html": "<p>Xuất xứ\nViệt Nam</p>", "variants": [{"id": 171, "sku": "V1", "price": "35000"}]})
    assert vissan["net_content_value"] is None and vissan["origin_country"] == "VN"
    gnocchi = ad.to_raw_payload({"id": 18, "handle": "g", "title": "De Cecco Nui khoai tây Gnocchi", "product_type": "Mì Ý & Nui", "vendor": "De Cecco", "body_html": "<p><strong>Quy cách / Đóng gói</strong><br>Gói 500g</p>", "variants": [{"id": 181, "sku": "DC1", "price": "75000"}]})
    assert gnocchi["net_content_value"] == "500" and gnocchi["net_content_unit"] == "g"

    db_file = tmp_path / "lsp.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r1.accepted_count == 3 and r1.quarantined_count == 1
        r2 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r2.accepted_count == 0 and r2.updated_count == 3
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 3
        assert session.scalar(select(func.count(IngestionQuarantine.id))) == 2
    engine.dispose()


def test_lsplace_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda req: httpx.Response(200, json={"products": _ls_sample()[:1] if req.url.params.get("page", "1") == "1" else []})
    orig = LsplaceClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(LsplaceClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
