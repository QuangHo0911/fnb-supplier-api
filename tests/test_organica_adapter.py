from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.organica_adapter import OrganicaAdapter, is_organica_non_fnb
from fnb_supplier_api.connectors.organica_client import OrganicaAPIError, OrganicaClient
from fnb_supplier_api.db import Base, IngestionQuarantine, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts._scope_guard import record_non_fnb_discards
from fnb_supplier_api.scripts.refresh_organica import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _org_sample() -> list[dict]:
    return [
        {"id": 1, "handle": "ngo-ri", "title": "Ngò rí hữu cơ", "product_type": "Rau củ quả & Trái cây", "vendor": "ORGANICA", "variants": [{"id": 11, "title": "300Gr", "sku": None, "price": "31500"}, {"id": 12, "title": "1Kg", "sku": "03507", "price": "210000"}]},
        {"id": 2, "handle": "tra-thanh-loc", "title": "Trà Thanh Lọc Organica (65g)", "product_type": "Trà, Cà phê, Cacao & Đồ uống", "vendor": "ORGANICA", "variants": [{"id": 21, "title": "ORGANICA", "sku": "893", "price": "125000"}]},
        {"id": 3, "handle": "dau-goi", "title": "Dầu gội hữu cơ Coslys (500ml)", "product_type": "Chăm sóc cá nhân & Nhà cửa", "vendor": "COSLYS", "variants": [{"id": 31, "title": "Default Title", "sku": "C1", "price": "299000"}]},
        {"id": 4, "handle": "lodovici", "title": "Giấm táo hữu cơ Lodovici 500ml", "product_type": "Gia vị, Dầu & Chất tạo ngọt", "vendor": "LODOVICI", "variants": [{"id": 41, "title": "Default Title", "sku": "L1", "price": "140000"}]},
        {"id": 5, "handle": "gao-tam-5", "title": "Gạo tấm ST25 hữu cơ Mùa (1kg x 5 túi)", "product_type": "Gạo, Ngũ cốc, Đậu hạt & Bột", "vendor": "MÙA", "body_html": "<p>Xuất xứ: Việt Nam</p>", "variants": [{"id": 51, "title": "Default Title", "sku": "G5", "price": "390000"}]},
        {"id": 6, "handle": "ruou-vang", "title": "Rượu Vang hữu cơ - Tavernello Organico Syrah", "product_type": "Trà, Cà phê, Cacao & Đồ uống", "vendor": "TAVERNELLO", "body_html": "<p>Xuất xứ: Ý</p>", "variants": [{"id": 61, "title": "Default Title", "sku": "RV1", "price": "350000"}]},
        {"id": 7, "handle": "tan-nhien", "title": "Bánh tráng Tân Nhiên (250gr)", "product_type": "Thực phẩm khô", "vendor": "TÂN NIÊN", "variants": [{"id": 71, "title": "Default Title", "sku": "TN1", "price": "27500"}]},
        {"id": 8, "handle": "klar", "title": "Nước giặt cho da nhạy cảm Klar 1.5 Lít", "product_type": "Chăm sóc cá nhân & Nhà cửa", "vendor": "KLAR", "body_html": "<p>Xuất xứ: Đức</p>", "variants": [{"id": 81, "title": "Default Title", "sku": "K1", "price": "350000"}]},
        {"id": 9, "handle": "suon-karst", "title": "Sườn Non Heo Đen Karst", "product_type": "Thịt, Hải sản, Trứng & Sữa", "vendor": "KARST", "body_html": "<p>Cấp đông ở -18°C</p>", "variants": [{"id": 91, "title": "1 Kg", "sku": "SK1", "price": "300000"}]},
        {"id": 10, "handle": "bun-gao", "title": "Bún gạo Mùa (350gr)", "product_type": "Thực phẩm khô", "vendor": "MÙA", "variants": [{"id": 101, "title": "Default Title", "sku": "BG1", "price": "45000"}]},
        {"id": 11, "handle": "banh-mi", "title": "Bánh mì Sourdough Okitchen (300gr)", "product_type": "Món ăn tiện lợi", "vendor": "OKITCHEN", "variants": [{"id": 111, "title": "Default Title", "sku": "BM1", "price": "75000"}]},
        {"id": 12, "handle": "nam-dui-ga", "title": "Nấm đùi gà hữu cơ (500gr)", "product_type": "Rau củ quả & Trái cây", "vendor": "ORGANICA", "body_html": "<p>Bảo quản ngăn mát 0–4°C; nếu chưa dùng ngay, bảo quản đông ở -18°C</p>", "variants": [{"id": 121, "title": "ORGANICA", "sku": "NDG1", "price": "179000"}]},
        {"id": 13, "handle": "banh-my", "title": "Bánh mỳ sourdough ngũ cốc Okitchen", "product_type": "Món ăn tiện lợi", "vendor": "OKITCHEN", "variants": [{"id": 131, "title": "Default Title", "sku": "BM2", "price": "85000"}]},
        {"id": 14, "handle": "my-gao", "title": "Mỳ Gạo Bao Thai (1kg)", "product_type": "Thực phẩm khô", "vendor": "MÙA", "variants": [{"id": 141, "title": "Default Title", "sku": "MG1", "price": "65000"}]},
        {"id": 15, "handle": "hanh-nhan", "title": "Hạt hạnh nhân hữu cơ Health Paradise (80g)", "product_type": "Thực phẩm khô", "vendor": "HEALTH PARADISE", "variants": [{"id": 151, "title": "Default Title", "sku": "HN1", "price": "120000"}]},
        {"id": 16, "handle": "ca-ngu", "title": "Cá ngừ lúc lắc", "product_type": "Thịt, Hải sản, Trứng & Sữa", "vendor": "ORGANICA", "body_html": "<p>Sơ chế và cấp đông sâu</p>", "variants": [{"id": 161, "title": "1 Kg", "sku": "CN1", "price": "550000"}]},
    ]


def test_organica_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _org_sample()[:1]})
    with OrganicaClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("HCM")
        assert tot == 1 and len(items) == 1
        assert c.fetch_region_products("HAN") == (0, [])
        with pytest.raises(OrganicaAPIError):
            c.fetch_region_products("SGN")
    with OrganicaClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(OrganicaAPIError):
            c.fetch_region_products("HCM")


def test_organica_adapter_scope_brands_and_idempotency(tmp_path: Path) -> None:
    ad = OrganicaAdapter(fetched_at=datetime(2026, 12, 30, 11, 0, tzinfo=UTC))
    keep, disc = [], []
    for row in _org_sample():
        pls = ad.to_raw_payloads_for_product(row)
        (disc if is_organica_non_fnb(row["title"], row["product_type"]) else keep).extend(pls)
    assert len(disc) == 1 and disc[0]["source"]["source_sku"] == "C1-V31"
    assert keep[0]["brand"] is None and keep[0]["category_code"] == "fresh_herb" and keep[0]["net_content_value"] == "300"
    assert keep[2]["brand"] == "Organica" and keep[2]["category_code"] == "coffee_tea"
    assert keep[3]["brand"] == "Lodovici" and keep[3]["category_code"] == "vinegar_cooking_wine"
    assert keep[4]["unit"] == "pack" and keep[4]["net_content_value"] == "5" and keep[4]["net_content_unit"] == "kg" and keep[4]["origin_country"] == "VN"
    assert keep[5]["category_code"] == "alcohol_spirits" and keep[5]["origin_country"] == "IT"
    assert keep[6]["brand"] == "Tân Nhiên"
    assert keep[7]["category_code"] == "cleaning_supplies" and keep[7]["unit"] == "bottle" and keep[7]["net_content_value"] == "1.5" and keep[7]["origin_country"] == "DE"
    assert keep[8]["category_code"] == "frozen_meat"
    assert keep[9]["category_code"] == "noodle_pasta"
    assert keep[10]["category_code"] == "bread_bakery"
    assert keep[11]["category_code"] == "fresh_mushroom"
    assert keep[12]["category_code"] == "bread_bakery"
    assert keep[13]["category_code"] == "noodle_pasta"
    assert keep[14]["category_code"] == "dried_legume_nut"
    assert keep[15]["category_code"] == "frozen_seafood_bulk"

    db_file = tmp_path / "org.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r1.accepted_count == 16 and r1.quarantined_count == 0
        r2 = ingest_batch(session, keep)
        record_non_fnb_discards(session, disc)
        assert r2.accepted_count == 0 and r2.updated_count == 16
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 16
        assert session.scalar(select(func.count(IngestionQuarantine.id))) == 1
    engine.dispose()


def test_organica_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json={"products": _org_sample()[:1]})
    orig = OrganicaClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(OrganicaClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HCM", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
