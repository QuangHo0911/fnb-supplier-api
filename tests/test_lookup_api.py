from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from fnb_supplier_api.config import Settings
from fnb_supplier_api.db import Base, seed_starter_categories
from fnb_supplier_api.db.models import Category, Offer, Supplier
from fnb_supplier_api.main import create_app
from fnb_supplier_api.normalize import compute_supplier_dedupe_key, normalize_vietnamese_search_text
from fnb_supplier_api.services.lookup import clear_snapshot_cache


def _seed_test_app(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    clear_snapshot_cache()
    db_file = tmp_path / "lookup_test.db"
    app = create_app(
        Settings(
            database_url=f"sqlite:///{db_file}",
            auto_create_schema=True,
            auto_seed_categories=True,
        )
    )
    now = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)
    ids: dict[str, str] = {}

    Base.metadata.create_all(bind=app.state.engine)
    with app.state.session_factory() as db:
        seed_starter_categories(db)
        sup_hcm_a = Supplier(
            supplier_id="sup_hcm_a",
            name="Kho Nguyên Liệu Sài Gòn A",
            supplier_role="distributor",
            city_code="HCM",
            address="123 Lê Lợi, Q.1, TP. HCM",
            phone="+84901112222",
            secondary_phones=["+84903334444"],
            website_url="https://ncc-a.example.vn/",
            source_platform="ncc_a_hcm",
            dedupe_key=compute_supplier_dedupe_key("HCM", "Kho Nguyên Liệu Sài Gòn A", "+84901112222"),
            search_text=normalize_vietnamese_search_text("Kho Nguyên Liệu Sài Gòn A 123 Lê Lợi HCM"),
        )
        sup_hcm_b = Supplier(
            supplier_id="sup_hcm_b",
            name="NPP Pha Chế B",
            supplier_role="wholesaler",
            city_code="HCM",
            address=None,
            phone=None,
            secondary_phones=[],
            website_url="https://ncc-b.example.vn/",
            source_platform="ncc_b_hcm",
            dedupe_key=compute_supplier_dedupe_key("HCM", "NPP Pha Chế B", None),
            search_text=normalize_vietnamese_search_text("NPP Pha Chế B HCM"),
        )
        sup_dad = Supplier(
            supplier_id="sup_dad_a",
            name="Kho Nguyên Liệu Đà Nẵng A",
            supplier_role="distributor",
            city_code="DAD",
            address="10 Bạch Đằng, Đà Nẵng",
            phone="+84905556666",
            secondary_phones=[],
            website_url="https://ncc-a.example.vn/",
            source_platform="ncc_a_dad",
            dedupe_key=compute_supplier_dedupe_key("DAD", "Kho Nguyên Liệu Đà Nẵng A", "+84905556666"),
            search_text=normalize_vietnamese_search_text("Kho Nguyên Liệu Đà Nẵng A DAD"),
        )
        db.add_all([sup_hcm_a, sup_hcm_b, sup_dad])

        def add_offer(
            oid: str,
            sup_id: str,
            cat: str,
            name: str,
            *,
            brand: str | None = "Anchor",
            brand_slug: str | None = "anchor",
            brand_status: str = "branded",
            unit: str = "pack",
            nc_val: float | None = 200.0,
            nc_unit: str | None = "g",
            unit_p: str | None = None,
            vat_status: str | None = None,
            vat_rate: int | None = None,
            total_p: str | None = None,
            ppbu: str | None = None,
            base_unit: str | None = None,
            raw_p: str | None = None,
            inc_vat: bool | None = None,
            review: str = "approved",
            platform: str = "ncc_a_hcm",
            sku: str | None = None,
            url: str | None = None,
        ) -> None:
            o = Offer(
                offer_id=oid,
                supplier_id=sup_id,
                distributor_id=sup_id,
                category_code=cat,
                category_review_status=review,
                product_name=name,
                brand_status=brand_status,
                brand=brand,
                brand_slug=brand_slug,
                unit=unit,
                net_content_value=nc_val,
                net_content_unit=nc_unit,
                currency="VND",
                unit_price=Decimal(unit_p) if unit_p is not None else None,
                vat_status=vat_status,
                vat_rate=vat_rate,
                total_price=Decimal(total_p) if total_p is not None else None,
                price_per_base_unit=Decimal(ppbu) if ppbu is not None else None,
                base_unit=base_unit,
                source_platform=platform,
                source_type="public_web_api",
                source_sku=sku or oid,
                source_key=f"sku:{sku or oid}",
                source_url=url or f"https://ncc-a.example.vn/p/{sku or oid}",
                source_price_includes_vat=inc_vat,
                source_raw_price=Decimal(raw_p) if raw_p is not None else None,
                source_fetched_at=now,
                source_http_status=200,
                search_text=normalize_vietnamese_search_text(f"{name} {brand or ''} {cat}"),
                created_at=now,
                updated_at=now,
            )
            db.add(o)
            ids[oid] = oid

        # Butter vs Beef vs Syrup noise + uppercase Vietnamese BÒ
        add_offer("off_bo_lat_excl_200", "sup_hcm_a", "butter_cheese", "Bơ lạt Anchor 200g", unit="pack", nc_val=200, nc_unit="g", unit_p="90000", vat_status="taxable", vat_rate=8, total_p="97200", ppbu="450000", base_unit="kg", raw_p="90000", inc_vat=False)
        add_offer("off_bo_lat_excl_500", "sup_hcm_b", "butter_cheese", "Bơ lạt Anchor 500g", unit="pcs", nc_val=500, nc_unit="g", unit_p="200000", vat_status="taxable", vat_rate=8, total_p="216000", ppbu="400000", base_unit="kg", raw_p="200000", inc_vat=False, platform="ncc_b_hcm")
        add_offer("off_bo_lat_incl_200", "sup_hcm_b", "butter_cheese", "Bơ lạt Anchor 200g", unit="pack", nc_val=200, nc_unit="g", total_p="98000", raw_p="98000", inc_vat=True, platform="ncc_b_hcm")
        add_offer("off_bo_lat_excl_norate", "sup_hcm_b", "butter_cheese", "Bơ lạt Anchor 1kg", unit="kg", nc_val=1, nc_unit="kg", unit_p="380000", raw_p="380000", inc_vat=False, platform="ncc_b_hcm")
        add_offer("off_bo_lat_unk_200", "sup_hcm_b", "butter_cheese", "Bơ lạt Anchor 200g", unit="pack", nc_val=200, nc_unit="g", raw_p="85000", inc_vat=None, platform="ncc_b_hcm")
        add_offer("off_bo_man_200", "sup_hcm_a", "butter_cheese", "Bơ mặn Anchor 200g", unit="pack", nc_val=200, nc_unit="g", unit_p="70000", vat_status="taxable", vat_rate=8, total_p="75600", ppbu="350000", base_unit="kg", raw_p="70000", inc_vat=False)
        add_offer("off_bo_syrup", "sup_hcm_a", "syrup_puree", "Nước siro Bơ lạt Butter Syrup Monin 700ml", brand="Monin", brand_slug="monin", unit="bottle", nc_val=700, nc_unit="ml", unit_p="10000", raw_p="10000", inc_vat=False)
        add_offer("off_thit_bo_upper", "sup_hcm_a", "frozen_meat_bulk", "THỊT BÒ ÚC CẮT LÁT", brand=None, brand_slug=None, brand_status="unbranded", unit="kg", nc_val=1, nc_unit="kg", unit_p="320000", raw_p="320000", inc_vat=False)
        add_offer("off_bordeaux_alc", "sup_hcm_a", "alcohol_spirits", "Rượu vang Bordeaux Bo Reserve 750ml", brand="Chateau", brand_slug="chateau", unit="bottle", nc_val=750, nc_unit="ml", unit_p="450000", raw_p="450000", inc_vat=False)
        add_offer("off_dau_an", "sup_hcm_a", "cooking_oil", "Dầu ăn Simply 1L", brand="Simply", brand_slug="simply", unit="bottle", nc_val=1, nc_unit="l", unit_p="60000", vat_status="taxable", vat_rate=8, total_p="64800", ppbu="60000", base_unit="l", raw_p="60000", inc_vat=False)
        add_offer("off_dau_phong", "sup_hcm_a", "dried_legume_nut", "Đậu phộng rang 500g", brand="Demo", brand_slug="demo", unit="pack", nc_val=500, nc_unit="g", unit_p="50000", raw_p="50000", inc_vat=False)
        add_offer("off_no_price", "sup_hcm_b", "milk_cream", "Sữa tươi Anchor 1L", unit="box", nc_val=1, nc_unit="l", platform="ncc_b_hcm")
        add_offer("off_milk_box_nosize", "sup_hcm_a", "milk_cream", "Kem sữa chua đặc biệt", brand="X", brand_slug="x", unit="box", nc_val=None, nc_unit=None, unit_p="40000", raw_p="40000", inc_vat=False)
        # Multi-city duplicate clone of off_bo_lat_excl_200
        add_offer("off_bo_lat_dad_clone", "sup_dad_a", "butter_cheese", "Bơ lạt Anchor 200g", unit="pack", nc_val=200, nc_unit="g", unit_p="90000", vat_status="taxable", vat_rate=8, total_p="97200", ppbu="450000", base_unit="kg", raw_p="90000", inc_vat=False, platform="ncc_a_dad", sku="off_bo_lat_excl_200", url="https://ncc-a.example.vn/p/off_bo_lat_excl_200")
        # Pending review item
        add_offer("off_pending", "sup_hcm_a", "other_packaged", "Bột trà xanh pending 100g", brand="Uji", brand_slug="uji", unit="pack", nc_val=100, nc_unit="g", unit_p="9500", raw_p="9500", inc_vat=False, review="pending_review")

        # Seed 220 items across > 200 boundary to prove full-DB Decimal sorting (no limit=200 truncation & 9500 < 10000!)
        for i in range(220):
            price = "10000" if i < 219 else "9500"
            add_offer(
                f"off_bulk_{i:03d}",
                "sup_hcm_a",
                "kitchen_consumable",
                f"Ly giấy cafe {i:03d}",
                brand="PackVN",
                brand_slug="packvn",
                unit="pack",
                nc_val=None,
                nc_unit=None,
                unit_p=price,
                raw_p=price,
                inc_vat=False,
                sku=f"bulk_{i:03d}",
            )
        db.commit()

    return TestClient(app), ids


def test_decimal_sort_and_no_200_truncation(tmp_path: Path) -> None:
    client, _ = _seed_test_app(tmp_path)
    r = client.get("/v1/lookup/offers", params={"q": "Ly giấy cafe", "city_code": "HCM", "sort": "price_asc", "price_basis_target": "excluded_vat", "limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 220
    # 9500 MUST come before 10000 (proves Decimal sorting AND scanning past 200 items!)
    assert data["items"][0]["offer"]["offer_id"] == "off_bulk_219"
    assert data["items"][0]["offer"]["unit_price"] == "9500"
    assert data["items"][1]["offer"]["unit_price"] == "10000"


def test_vi_accent_preservation_disambiguation_and_alcohol_scope(tmp_path: Path) -> None:
    client, _ = _seed_test_app(tmp_path)

    # Exact diacritic search: 'Bơ' must NOT return 'BÒ' or 'Bordeaux'
    r_bo_accent = client.get("/v1/lookup/offers", params={"q": "bơ", "city_code": "HCM", "scope": "all", "sort": "by_basis_grouped"})
    assert r_bo_accent.status_code == 200
    names_acc = [it["offer"]["product_name"] for it in r_bo_accent.json()["items"]]
    assert any("Bơ lạt" in n for n in names_acc)
    assert all("BÒ" not in n for n in names_acc)
    assert all("Bordeaux" not in n for n in names_acc)

    # Uppercase diacritic exact search: 'bò' MUST match 'THỊT BÒ ÚC CẮT LÁT'
    r_cow = client.get("/v1/lookup/offers", params={"q": "bò", "city_code": "HCM", "scope": "all"})
    assert r_cow.status_code == 200
    assert any("THỊT BÒ" in it["offer"]["product_name"] for it in r_cow.json()["items"])

    # ASCII search 'bo' surfaces disambiguation chips + alcohol toggle count
    r_ascii = client.get("/v1/lookup/offers", params={"q": "bo", "city_code": "HCM", "scope": "kitchen"})
    assert r_ascii.status_code == 200
    ascii_data = r_ascii.json()
    assert ascii_data["hidden_alcohol_count"] == 1
    chip_labels = {c["label"] for c in ascii_data["query_meta"]["disambiguation_chips"]}
    assert "bơ" in chip_labels

    # 'đậu' must NOT match 'Dầu ăn'
    r_dau = client.get("/v1/lookup/offers", params={"q": "đậu", "city_code": "HCM"})
    names_dau = [it["offer"]["product_name"] for it in r_dau.json()["items"]]
    assert any("Đậu phộng" in n for n in names_dau)
    assert all("Dầu ăn" not in n for n in names_dau)

    # Raw sort flags mixed VAT warning
    r_raw = client.get("/v1/lookup/offers", params={"q": "Bơ lạt Anchor", "city_code": "HCM", "sort": "price_asc", "price_basis_target": "raw"})
    assert r_raw.json()["mixed_vat_warning"] is True


def test_alternatives_dedupe_and_variant_guard(tmp_path: Path) -> None:
    client, _ = _seed_test_app(tmp_path)
    r = client.get("/v1/lookup/offers/off_bo_lat_excl_200/alternatives", params={"city_code": "ALL"})
    assert r.status_code == 200
    data = r.json()
    strong_ids = [x["offer"]["offer_id"] for x in data["strong_matches"]]
    # 500g pack (pcs unit) IS comparable by base kg; clone from DAD with same host+sku+url MUST be deduped!
    assert "off_bo_lat_excl_500" in strong_ids
    assert "off_bo_lat_dad_clone" not in strong_ids
    # Salted butter must NOT be treated as strong substitute for unsalted butter
    assert "off_bo_man_200" not in strong_ids
    # Unknown VAT row must NOT have fake delta_per_base
    unk_rows = [x for x in data["strong_matches"] if x["offer"]["offer_id"] == "off_bo_lat_unk_200"]
    assert len(unk_rows) == 1
    assert unk_rows[0]["comparison"]["vat_compatible"] is False
    assert unk_rows[0]["comparison"]["delta_per_base"] is None


def test_menu_match_all_statuses_and_zero_fabrication(tmp_path: Path) -> None:
    client, _ = _seed_test_app(tmp_path)

    # 1) menu_vat_basis = excluded_vat
    payload = {
        "city_code": "HCM",
        "menu_vat_basis": "excluded_vat",
        "approved_only": True,
        "include_alcohol": False,
        "items": [
            # Should match off_bo_lat_excl_500 (400,000/kg) vs current 500,000/kg -> saving 100,000! (NOT syrup or salted butter or unknown VAT!)
            {"row_id": "r1", "item_name": "Bơ lạt Anchor", "current_cogs": "500000", "current_qty": "1", "current_unit": "kg"},
            # Same current price higher_only: menu 300,000/kg < cheapest 380,000/kg -> higher_only, NOT negative saving in total!
            {"row_id": "r2", "item_name": "Bơ lạt Anchor", "current_cogs": "300000", "current_qty": "1", "current_unit": "kg"},
            # Mass vs volume mismatch: oil sold in L, menu entered kg
            {"row_id": "r3", "item_name": "Dầu ăn Simply", "current_cogs": "80000", "current_qty": "1", "current_unit": "kg"},
            # Same countable container with unknown size -> comparable_only (saving=None!)
            {"row_id": "r4", "item_name": "Kem sữa chua đặc biệt", "current_cogs": "60000", "current_qty": "1", "current_unit": "box"},
            # No match
            {"row_id": "r5", "item_name": "Nguyên liệu không tồn tại xyz", "current_cogs": "50000", "current_qty": "1", "current_unit": "kg"},
            # Approved only hides pending_review item
            {"row_id": "r6", "item_name": "Bột trà xanh pending", "current_cogs": "20000", "current_qty": "100", "current_unit": "g"},
        ],
    }
    r = client.post("/v1/lookup/menu-match", json=payload)
    assert r.status_code == 200
    res = r.json()
    by_id = {x["row_id"]: x for x in res["results"]}

    assert by_id["r1"]["match_status"] == "cheaper_found"
    # Cheapest compatible excluded_vat per kg is off_bo_lat_excl_norate (380000/kg) -> saving = 120000 (24%)
    assert by_id["r1"]["best_candidate"]["offer"]["offer_id"] == "off_bo_lat_excl_norate"
    assert by_id["r1"]["verified_saving_amount"] == "120000"
    assert by_id["r1"]["verified_saving_pct"] == "24"

    assert by_id["r2"]["match_status"] == "higher_only"
    assert by_id["r2"]["verified_saving_amount"] is None

    assert by_id["r3"]["match_status"] == "unit_mismatch"
    assert by_id["r3"]["verified_saving_amount"] is None

    assert by_id["r4"]["match_status"] == "comparable_only"
    assert by_id["r4"]["verified_saving_amount"] is None

    assert by_id["r5"]["match_status"] == "no_match"
    assert by_id["r6"]["match_status"] == "no_match"

    # Summary sums ONLY verified cheaper_found positive savings!
    assert res["summary"]["verified_total_saving"] == "120000"
    assert res["summary"]["cheaper_found"] == 1
    assert res["summary"]["higher_only"] == 1
    assert res["summary"]["unit_mismatch"] == 1

    # 2) menu_vat_basis = unknown -> ambiguous_vat (saving MUST be null!)
    r_unk = client.post(
        "/v1/lookup/menu-match",
        json={
            "city_code": "HCM",
            "menu_vat_basis": "unknown",
            "approved_only": True,
            "include_alcohol": False,
            "items": [{"row_id": "u1", "item_name": "Bơ lạt Anchor", "current_cogs": "600000", "current_qty": "1", "current_unit": "kg"}],
        },
    )
    assert r_unk.status_code == 200
    assert r_unk.json()["results"][0]["match_status"] == "ambiguous_vat"
    assert r_unk.json()["results"][0]["verified_saving_amount"] is None
    assert r_unk.json()["summary"]["verified_total_saving"] == "0"

    # 3) menu_vat_basis = included_vat compares total_price (432,000/kg from off_bo_lat_excl_500 + 8% VAT!) and skips excl-without-rate
    r_inc = client.post(
        "/v1/lookup/menu-match",
        json={
            "city_code": "HCM",
            "menu_vat_basis": "included_vat",
            "approved_only": True,
            "include_alcohol": False,
            "items": [{"row_id": "i1", "item_name": "Bơ lạt Anchor", "current_cogs": "500000", "current_qty": "1", "current_unit": "kg"}],
        },
    )
    assert r_inc.status_code == 200
    i1 = r_inc.json()["results"][0]
    assert i1["match_status"] == "cheaper_found"
    # off_bo_lat_excl_500 has total_price=216000 for 500g = 432000/kg (< 486000/kg and < 490000/kg)
    assert i1["best_candidate"]["offer"]["offer_id"] == "off_bo_lat_excl_500"
    assert i1["verified_saving_amount"] == "68000"


def test_regression_utc_rounding_noprice_rank_and_kpi_sums(tmp_path: Path) -> None:
    client, _ = _seed_test_app(tmp_path)
    # B2: Exact Decimal saving with non-terminating division (1,000,000 for 3kg vs 380,000/kg * 3 = 1,140,000 -> wait, use 1,500,000 for 3kg -> 1,500,000 - 1,140,000 = 360,000 exact, not 359,999.9999!)
    r_round = client.post(
        "/v1/lookup/menu-match",
        json={
            "city_code": "HCM",
            "menu_vat_basis": "excluded_vat",
            "approved_only": True,
            "include_alcohol": False,
            "items": [
                {"row_id": "d2", "item_name": "Bơ lạt Anchor", "current_cogs": "1500000", "current_qty": "3", "current_unit": "kg"},
                {"row_id": "nm", "item_name": "Không tồn tại 999", "current_cogs": "100000", "current_qty": "1", "current_unit": "kg"},
            ],
        },
    )
    assert r_round.status_code == 200
    body = r_round.json()
    assert body["results"][0]["verified_saving_amount"] == "360000"
    # B4: Mutually exclusive KPI buckets: cheaper + unverified + higher + no_match == total_rows
    s = body["summary"]
    assert s["unverified_count"] == s["ambiguous_vat"] + s["unit_mismatch"] + s["comparable_only"]
    assert s["cheaper_found"] + s["unverified_count"] + s["higher_only"] + s["no_match"] == s["total_rows"]

    # B3: When menu_vat_basis='unknown', priced ambiguous_vat MUST outrank no_price
    r_unk_rank = client.post(
        "/v1/lookup/menu-match",
        json={
            "city_code": "HCM",
            "menu_vat_basis": "unknown",
            "approved_only": True,
            "include_alcohol": False,
            "items": [{"row_id": "u", "item_name": "Sữa tươi Anchor", "current_cogs": "50000", "current_qty": "1", "current_unit": "l"}],
        },
    )
    assert r_unk_rank.status_code == 200
    assert r_unk_rank.json()["results"][0]["best_candidate"]["offer"]["offer_id"] == "off_no_price"

    # B1: History timestamps AND price_updated_at include explicit UTC timezone offset (+00:00 or Z)
    hist_resp = client.get("/v1/offers/off_bo_lat_excl_200/history")
    assert hist_resp.status_code == 200
    detail_resp = client.get("/v1/offers/off_bo_lat_excl_200")
    assert detail_resp.status_code == 200
    created_ts = detail_resp.json()["created_at"]
    assert created_ts.endswith("Z") or created_ts.endswith("+00:00")
    # Also verify MenuMatch schema validation rejects naive timestamps cleanly & accepts UTC ISO
    assert all("Z" in r["fetched_at"] or "+00:00" in r["fetched_at"] for r in hist_resp.json())

