from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from fnb_supplier_api.adapters.winecellar_adapter import WinecellarAdapter
from fnb_supplier_api.connectors.winecellar_client import WinecellarAPIError, WinecellarClient
from fnb_supplier_api.db import Base, OfferPriceHistory, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.refresh_winecellar import main as refresh_main
from fnb_supplier_api.services import ingest_batch


def _wcl_sample() -> list[dict]:
    return [
        {"id": 1, "sku": "WC1", "name": "Rượu Vang Ý Sassicaia", "permalink": "https://winecellar.vn/s/", "prices": {"price": "9500000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Ý"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Sassicaia"}]}, {"taxonomy": "pa_quoc-gia", "terms": [{"name": "Vang Ý (Italy)"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "750ml"}]}]},
        {"id": 2, "sku": "WC2", "name": "Ly Pha Lê Riedel Winewings", "permalink": "https://winecellar.vn/l/", "prices": {"price": "1200000", "currency_minor_unit": 0}, "categories": [{"name": "Ly Pha Lê Riedel"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Riedel"}]}, {"taxonomy": "pa_quoc-gia", "terms": [{"name": "Áo"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "953ml"}]}]},
        {"id": 3, "sku": "", "name": "Hộp Quà Tặng 1 Chai Whisky Benromach 21", "permalink": "https://winecellar.vn/b/", "prices": {"price": "0", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Whisky Single Malt"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Benromach"}]}, {"taxonomy": "pa_quoc-gia", "terms": [{"name": "Scotland"}]}]},
        {"id": 4, "sku": "WC4", "name": "Nước khoáng thiên nhiên Borjomi 500ml", "permalink": "https://winecellar.vn/w/", "prices": {"price": "50000", "currency_minor_unit": 0}, "categories": [{"name": "Nước Khoáng"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Borjomi Mineral Water"}]}, {"taxonomy": "pa_quoc-gia", "terms": [{"name": "Georgia"}]}]},
        {"id": 5, "sku": "WC5", "name": "Bánh Bỉ Jules Destrooper Butter Waffles Pockets Hộp 6 Gói 18G", "permalink": "https://winecellar.vn/c/", "prices": {"price": "120000", "currency_minor_unit": 0}, "categories": [{"name": "Bánh Bỉ Jules Destrooper"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Jules Destrooper"}]}, {"taxonomy": "pa_quoc-gia", "terms": [{"name": "Bia Bỉ"}]}]},
        {"id": 6, "sku": "WC6", "name": "BST 6 chai rượu vang New Zealand Greywacke 2015", "permalink": "https://winecellar.vn/g/", "prices": {"price": "11660000", "currency_minor_unit": 0}, "categories": [{"name": "Chardonnay"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Greywacke"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "750ml"}]}]},
        {"id": 7, "sku": "WC7", "name": "Tủ rượu vang SICAO JC-130A", "permalink": "https://winecellar.vn/t/", "prices": {"price": "25000000", "currency_minor_unit": 0}, "categories": [{"name": "Tủ Bảo Quản Rượu Vang"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Sicao"}]}]},
        {"id": 8, "sku": "WC8", "name": "Rượu Vang Pháp Château Cos d'Estournel 3L", "permalink": "https://winecellar.vn/ce/", "prices": {"price": "19000000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Đỏ"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Château Cos D'estournel"}]}]},
        {"id": 9, "sku": "WC9", "name": "Rượu vang Ý IL Pino 2021", "permalink": "https://winecellar.vn/ip/", "prices": {"price": "2398000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Đỏ"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Il Pino"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "3000ml"}, {"name": "750ml"}]}]},
        {"id": 10, "sku": "MO/0002", "name": "Mật Ong Bioactive Manuka 250+ MGO", "permalink": "https://winecellar.vn/m/", "prices": {"price": "701800", "currency_minor_unit": 0}, "categories": [{"name": "Mật Ong Manuka"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Bioactive Honey Co."}]}, {"taxonomy": "pa_khoi-luong-tinh", "terms": [{"name": "250g"}]}]},
        {"id": 11, "sku": "LY/5417/47", "name": "RIEDEL DSG Experience Set", "permalink": "https://winecellar.vn/rs/", "prices": {"price": "1900000", "currency_minor_unit": 0}, "categories": [{"name": "Set Ly"}, {"name": "Ly Pha Lê Riedel"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Riedel Wine Glass Company"}]}]},
        {"id": 12, "sku": "VD/0356-16", "name": "Rượu vang Pháp Château Smith Haut Lafitte Rouge 2016", "permalink": "https://winecellar.vn/shl/", "prices": {"price": "5000000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Đỏ"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Cathiard Family"}, {"name": "Château Smith Haut Lafitte"}]}]},
        {"id": 13, "sku": "VD/0905-3L-21", "name": "Rượu Vang Ý Le Mortelle Botrosecco 2021 3L", "permalink": "https://winecellar.vn/lm/", "prices": {"price": "4807000", "currency_minor_unit": 0}, "categories": [{"name": "Rượu Vang Đỏ"}], "attributes": [{"taxonomy": "pa_nha-san-xuat", "terms": [{"name": "Le Mortelle"}]}, {"taxonomy": "pa_dung-tich", "terms": [{"name": "1500ml"}]}]},
    ]


def test_winecellar_client_fails_loudly_and_regions() -> None:
    handler = lambda _r: httpx.Response(200, json=_wcl_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    with WinecellarClient(delay_sec=0.0, transport=httpx.MockTransport(handler)) as c:
        tot, items = c.fetch_region_products("DAD")
        assert tot == 1 and len(items) == 1
        with pytest.raises(WinecellarAPIError):
            c.fetch_region_products("INVALID")
    with WinecellarClient(delay_sec=0.0, transport=httpx.MockTransport(lambda _r: httpx.Response(500))) as c:
        with pytest.raises(WinecellarAPIError):
            c.fetch_region_products("HCM")


def test_winecellar_adapter_vat_glassware_origin_and_idempotency(tmp_path: Path) -> None:
    ad = WinecellarAdapter(region="HAN", fetched_at=datetime(2026, 12, 30, 12, 0, tzinfo=UTC))
    pls = [ad.to_raw_payload(r) for r in _wcl_sample()]
    assert pls[0]["origin_country"] == "IT" and pls[0]["net_content_value"] == "750" and pls[0]["source"]["price_includes_vat"] is True
    assert pls[1]["category_code"] == "kitchen_equipment" and pls[1]["net_content_value"] is None and pls[1]["origin_country"] == "AT"
    assert pls[2]["source"]["source_sku"] == "WCL-3" and pls[2]["source"]["raw_price"] is None and pls[2]["origin_country"] == "GB"
    assert pls[3]["category_code"] == "beverage_rtd" and pls[3]["net_content_value"] == "500" and pls[3]["origin_country"] == "GE"
    assert pls[4]["category_code"] == "bread_bakery" and pls[4]["unit"] == "box" and pls[4]["net_content_value"] == "108" and pls[4]["origin_country"] == "BE"
    assert pls[5]["unit"] == "set" and pls[5]["net_content_value"] == "4500" and pls[5]["net_content_unit"] == "ml"
    assert pls[6]["category_code"] == "kitchen_equipment" and pls[6]["unit"] == "pcs" and pls[6]["net_content_value"] is None
    assert pls[7]["brand"] == "Château Cos d'Estournel" and pls[7]["net_content_value"] == "3000" and pls[7]["net_content_unit"] == "ml"
    assert pls[8]["net_content_value"] is None
    assert pls[9]["category_code"] == "other_packaged" and pls[9]["unit"] == "jar" and pls[9]["net_content_value"] == "250" and pls[9]["net_content_unit"] == "g"
    assert pls[10]["category_code"] == "kitchen_equipment" and pls[10]["unit"] == "set" and pls[10]["net_content_value"] is None
    assert pls[11]["brand"] == "Château Smith Haut Lafitte"
    assert pls[12]["net_content_value"] == "3000" and pls[12]["net_content_unit"] == "ml"

    db_file = tmp_path / "wcl.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        r1 = ingest_batch(session, pls)
        assert r1.accepted_count == 13 and r1.quarantined_count == 0
        r2 = ingest_batch(session, pls)
        assert r2.accepted_count == 0 and r2.updated_count == 13
        assert session.scalar(select(func.count(OfferPriceHistory.id))) == 13
    engine.dispose()


def test_winecellar_cli_dry_run_and_limit_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handler = lambda _r: httpx.Response(200, json=_wcl_sample()[:1], headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"})
    orig = WinecellarClient.__init__

    def patched_init(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(handler)
        kw["delay_sec"] = 0.0
        orig(self, *a, **kw)

    monkeypatch.setattr(WinecellarClient, "__init__", patched_init)
    assert refresh_main(["--limit", "0"]) == 2
    target = tmp_path / "nope.db"
    assert refresh_main(["--regions", "HAN,HCM,DAD", "--db-url", f"sqlite:///{target}", "--dry-run"]) == 0
    assert not target.exists()
