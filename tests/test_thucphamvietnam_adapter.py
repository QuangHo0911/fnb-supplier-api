from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.thucphamvietnam_adapter import ThucphamvietnamAdapter, is_thucphamvietnam_non_fnb
from fnb_supplier_api.connectors.thucphamvietnam_client import ThucphamvietnamAPIError, ThucphamvietnamClient
from fnb_supplier_api.db import Base, IngestionQuarantine, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts._scope_guard import record_non_fnb_discards
from fnb_supplier_api.scripts.refresh_thucphamvietnam import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _tpv_sample() -> list[dict]:
    return [
        {"id": 1, "alias": "gnocchi", "name": "Mì Ý khoai tây Gnocchi Casa Rinaldi 500g", "product_type": "Mì", "vendor": "Casa Rinaldi", "summary": "", "content": "<p>Thương hiệu: Casa Rinaldi<br>Xuất xứ: Ý</p>", "variants": [{"id": 11, "title": "Default Title", "sku": None, "price": 69000.0}]},
        {"id": 2, "alias": "mozza-10kg", "name": "Phô mai mozza Lactalis 10kg", "product_type": "Phô Mai", "vendor": "France", "summary": "", "content": "<p>Xuất xứ: France<br>Nhãn hiệu: LACTALIS</p>", "variants": [{"id": 21, "title": "Default Title", "sku": None, "price": 155000.0}]},
        {"id": 3, "alias": "placenta", "name": "PLACENTA 40000", "product_type": "thực phẩm chức năng", "vendor": None, "summary": "", "content": "", "variants": [{"id": 31, "title": "Default Title", "sku": None, "price": 99000.0}]},
        {"id": 4, "alias": "bo-pb", "name": "Bơ mặn PB 250g", "product_type": "Bơ", "vendor": "France", "summary": "", "content": "<p>Nhãn hiệu: PAYSAN BRETON<br>Xuất xứ: France</p>", "variants": [{"id": 41, "title": "Default Title", "sku": None, "price": 83000.0}]},
        {"id": 5, "alias": "spaghetti", "name": "Mì Spaghetti Số 5 Panzani 500g", "product_type": "Mì Pháp", "vendor": "Pazani", "summary": "", "content": "", "variants": [{"id": 51, "title": "Default Title", "sku": None, "price": 44000.0}]},
    ]


def test_thucphamvietnam_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _tpv_sample()[:1]})
    with ThucphamvietnamClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HN")
        assert tot == 1 and len(items) == 1
        assert c.fetch_region_products("HCM") == (0, [])
        with pytest.raises(ThucphamvietnamAPIError):
            c.fetch_region_products("SGN")
    with ThucphamvietnamClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(ThucphamvietnamAPIError):
            c.fetch_region_products("HAN")


def test_thucphamvietnam_adapter_brands_cheese_guard_and_idempotency(tmp_path: Path) -> None:
    ad = ThucphamvietnamAdapter(fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    keep, disc = [], []
    for row in _tpv_sample():
        pls = ad.to_raw_payloads_for_product(row)
        (disc if is_thucphamvietnam_non_fnb(row["name"], row["product_type"] or "") else keep).extend(pls)
    assert len(disc) == 1 and disc[0]["source"]["source_sku"] == "TPV-3-V31"
    assert keep[0]["brand"] == "Casa Rinaldi" and keep[0]["category_code"] == "noodle_pasta" and keep[0]["origin_country"] == "IT"
    # Country vendor "France" MUST NOT become brand; large cheese block avoids /10kg price error!
    assert keep[1]["brand"] == "Lactalis" and keep[1]["origin_country"] == "FR" and keep[1]["net_content_value"] is None
    assert keep[2]["brand"] == "Paysan Breton" and keep[2]["net_content_value"] == "250"
    assert keep[3]["brand"] == "Panzani"

    db_file = tmp_path / "tpv.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r1.accepted_count == 4 and r1.quarantined_count == 0
        r2 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r2.accepted_count == 0 and r2.updated_count == 4
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 4
        assert session.scalar(select(func.count(IngestionQuarantine.id))) == 1
    engine.dispose()


def test_thucphamvietnam_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _tpv_sample()[:1]})
    orig = ThucphamvietnamClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(ThucphamvietnamClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()


def test_thucphamvietnam_hg_cat_01_and_brand_regressions() -> None:
    ad = ThucphamvietnamAdapter(fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    cases = [
        {"id": 10, "name": "Kem làm bánh vivo 1kg", "product_type": "kem trang trí", "vendor": "Singapore", "content": "", "variants": [{"id": 101, "title": "Default Title", "price": 70000.0}]},
        {"id": 11, "name": "Thịt bắp cá lóc M64", "product_type": "", "vendor": "", "content": "", "variants": [{"id": 111, "title": "Default Title", "price": 120000.0}]},
        {"id": 12, "name": "Sữa bò tươi nguyên chất", "product_type": "", "vendor": "", "content": "", "variants": [{"id": 121, "title": "Default Title", "price": 35000.0}]},
        {"id": 13, "name": "Bắp bò Úc tươi", "product_type": "", "vendor": "", "content": "", "variants": [{"id": 131, "title": "Default Title", "price": 250000.0}]},
        {"id": 14, "name": "Cá Hồi Xông Khói", "product_type": "", "vendor": "", "content": "", "variants": [{"id": 141, "title": "Default Title", "price": 500000.0}]},
        {"id": 15, "name": "Atiso ngâm dầu hạt hướng dương Casa Rinaldi", "product_type": "Dầu", "vendor": "Italy", "content": "", "variants": [{"id": 151, "title": "Default Title", "price": 190000.0}]},
        {"id": 16, "name": "Cà chua trái lột vỏ Casa 2,55kg", "product_type": "", "vendor": "", "content": "Cà chua trái lột vỏ Casa R. 2.55kg", "variants": [{"id": 161, "title": "Default Title", "price": 150000.0}]},
    ]
    out = [ad.to_raw_payload(c) for c in cases]
    assert out[0]["brand"] == "Vivo"
    assert out[1]["category_code"] == "frozen_meat_bulk"
    assert out[2]["category_code"] == "milk_cream"
    assert out[3]["category_code"] == "fresh_meat"
    assert out[4]["category_code"] == "processed_seafood"
    assert out[5]["category_code"] == "pickled_preserved" and out[5]["brand"] == "Casa Rinaldi"
    assert out[6]["category_code"] == "canned_tomato" and out[6]["brand"] == "Casa Rinaldi"

    # Round 2 regressions from independent Checkers 1 & 2
    r2_cases = [
        {"id": 20, "name": "Gan vịt cắt lát (50g/lát) ~1KG", "summary": "Đóng gói: 3X1KG", "content": "Thương hiệu: Labeyrie", "variants": [{"id": 201, "title": "Default Title", "price": 1890000.0}]},
        {"id": 21, "name": "Tôm Hùm Nhập Khẩu New Zealand Đông Lạnh (66g – 100g/con)", "summary": "Xuất xứ: New Zealand\nQuy cách đóng gói: Hộp 1Kg, Thùng 6 hộp", "content": "", "variants": [{"id": 211, "title": "Default Title", "price": 1140000.0}]},
        {"id": 22, "name": "Bơ đậu phộng mịn Pic's 380g", "summary": "Nhãn hiệu: PICOT\nXuất xứ: New Zealand", "content": "", "variants": [{"id": 221, "title": "Default Title", "price": 120000.0}]},
        {"id": 23, "name": "Phô mai Provolone 2.5kg", "product_type": "Phô Mai", "vendor": "Italy", "summary": "Nhãn hiệu : FIORDINASO", "content": "", "variants": [{"id": 231, "title": "Default Title", "price": 300000.0}]},
        {"id": 24, "name": "Bơ nhạt New Zealand 1kg", "product_type": "Bơ", "vendor": "New Zealand", "summary": "Nhãn hiêu: Zelachi", "content": "", "variants": [{"id": 241, "title": "Default Title", "price": 190000.0}]},
        {"id": 25, "name": "Khoai tây Pomesfries 7 mm", "product_type": "khoai tây", "vendor": "Bỉ, Hà Lan", "summary": "", "content": "Khoai tây Aviko loại Pomesfries", "variants": [{"id": 251, "title": "Default Title", "price": 42000.0}]},
        {"id": 26, "name": "Trứng gà công nghiệp", "summary": "", "content": "", "variants": [{"id": 261, "title": "Default Title", "price": 30000.0}]},
        {"id": 27, "name": "Trứng vịt muối trong dung dịch muối", "summary": "", "content": "", "variants": [{"id": 271, "title": "Default Title", "price": 40000.0}]},
        {"id": 28, "name": "Nầm lợn", "summary": "Bán nầm lợn tươi sống", "content": "", "variants": [{"id": 281, "title": "Default Title", "price": 180000.0}]},
        {"id": 29, "name": "Phô Mai Mozza Conaprole 5kg", "product_type": "Phô Mai", "vendor": "Uruguay", "summary": "Xuất xứ: Uruguay", "content": "", "variants": [{"id": 291, "title": "Default Title", "price": 160000.0}]},
        {"id": 30, "name": "Sốt Heinz Lea & Perrins 290ml", "summary": "Xuất xứ: Anh", "content": "", "variants": [{"id": 301, "title": "Default Title", "price": 90000.0}]},
        {"id": 31, "name": "Atiso ngâm dầu hạt hướng dương Casa Rinaldi", "summary": "Quy cách: 12x1,7kg", "content": "", "variants": [{"id": 311, "title": "Default Title", "price": 445000.0}]},
        {"id": 32, "name": "Đùi lợn muối Bayonne", "summary": "Thương hiệu: Bayonne\nXuất xứ: Pháp", "content": "", "variants": [{"id": 321, "title": "Default Title", "price": 740000.0}]},
    ]
    r2 = [ad.to_raw_payload(c) for c in r2_cases]
    assert r2[0]["net_content_value"] == "1" and r2[0]["net_content_unit"] == "kg"
    assert r2[1]["unit"] == "box" and r2[1]["net_content_value"] == "1" and r2[1]["net_content_unit"] == "kg"
    assert r2[2]["brand"] == "Pic's"
    assert r2[3]["brand"] == "Fiordimaso"
    assert r2[4]["brand"] == "Zelachi"
    assert r2[5]["brand"] == "Aviko"
    assert r2[6]["category_code"] == "fresh_egg"
    assert r2[7]["category_code"] == "pickled_preserved"
    assert r2[8]["category_code"] == "fresh_meat" and r2[8]["is_packaged"] is False
    assert r2[9]["origin_country"] == "UY"
    assert r2[10]["origin_country"] == "GB"
    assert r2[11]["net_content_value"] == "1.7" and r2[11]["net_content_unit"] == "kg"
    assert r2[12]["brand"] is None
    assert is_thucphamvietnam_non_fnb("Cao chè vằng", "") is True
