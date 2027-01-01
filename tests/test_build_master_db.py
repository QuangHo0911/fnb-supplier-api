from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
import sqlite3

from sqlalchemy import select

from fnb_supplier_api.db import Base, Offer, create_db_engine, create_session_factory, seed_starter_categories
from fnb_supplier_api.scripts.build_master_db import build_master_db, check_master_staleness, discover_supplier_dbs, main as build_main
from fnb_supplier_api.services import ingest_batch


def _make_supplier_db(db_path: Path, payload: dict) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        res = ingest_batch(session, [payload])
        assert res.accepted_count == 1
    engine.dispose()


def _offer_payload(
    *,
    platform: str,
    sku: str,
    city: str,
    name: str,
    brand: str,
    price: str,
    price_includes_vat: bool | None = None,
) -> dict:
    return {
        "supplier": {
            "name": f"NCC {platform}",
            "supplier_role": "distributor",
            "city_code": city,
            "address": f"123 Test St, {city}",
            "phone": "+84901234567",
            "website_url": f"https://{platform}.example.com",
            "source_platform": platform,
            "source_supplier_id": f"{platform}-1",
        },
        "category_code": "alcohol_spirits",
        "product_name": name,
        "is_packaged": True,
        "brand_status": "branded",
        "brand": brand,
        "unit": "bottle",
        "net_content_value": 750,
        "net_content_unit": "ml",
        "vat_status": None,
        "vat_rate": None,
        "origin_country": "FR",
        "origin_region": "Pháp",
        "source": {
            "platform": platform,
            "source_type": "public_web_api",
            "source_sku": sku,
            "raw_category": "Rượu Vang",
            "url": f"https://{platform}.example.com/p/{sku.lower()}",
            "api_endpoint": f"https://{platform}.example.com/api",
            "price_includes_vat": price_includes_vat,
            "raw_price": price,
            "fetched_at": datetime(2026, 12, 31, 6, 0, tzinfo=UTC).isoformat().replace("+00:00", "Z"),
            "http_status": 200,
        },
    }


def test_build_master_merges_aliases_decimals_and_excludes_backups(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    db_a = root / "alpha" / "alpha_preview.db"
    db_b = root / "beta" / "beta_preview.db"
    db_backup = root / "alpha" / "alpha_preview.r0.db"
    db_step2 = root / "kamereo_step2_preview.db"

    _make_supplier_db(
        db_a,
        _offer_payload(
            platform="alpha_hn",
            sku="A1",
            city="HAN",
            name="Champagne Brut 750ml",
            brand="Champagne Dom Perignon",
            price="155999.844",
            price_includes_vat=True,
        ),
    )
    _make_supplier_db(
        db_b,
        _offer_payload(
            platform="beta_hcm",
            sku="B1",
            city="HCM",
            name="Brut Vintage 750ml",
            brand="Dom Pérignon",
            price="7200000",
            price_includes_vat=False,
        ),
    )
    # Backups must be ignored by auto-discovery.
    db_backup.write_bytes(db_a.read_bytes())
    db_step2.write_bytes(db_a.read_bytes())

    found = discover_supplier_dbs(root, exclude_paths={root / "master.db"})
    assert found == sorted([db_a.resolve(), db_b.resolve()])

    master = root / "master.db"
    report = build_master_db(artifacts_dir=root, out_db=master)
    assert report.source_count == 2
    assert report.suppliers == 2
    assert report.offers == 2
    assert report.distinct_brands == 1
    assert report.brand_slug_conflicts == 0
    assert report.integrity_check == "ok"

    # Verify canonical brand + exact Decimal string preserved losslessly.
    con = sqlite3.connect(f"file:{master}?mode=ro", uri=True)
    brands = con.execute("SELECT DISTINCT brand, brand_slug FROM offers").fetchall()
    assert brands == [("Dom Perignon", "dom-perignon")]
    raw_dec = con.execute("SELECT source_raw_price FROM offers WHERE source_sku='A1'").fetchone()[0]
    assert Decimal(raw_dec) == Decimal("155999.844")
    con.close()

    # Check staleness: currently up to date; adding a 3rd supplier DB makes it stale and rebuild picks it up.
    assert check_master_staleness(artifacts_dir=root, out_db=master)["stale"] is False
    assert build_main(["--artifacts-dir", str(root), "--out", str(master), "--check-stale"]) == 0

    db_c = root / "gamma" / "gamma_preview.db"
    _make_supplier_db(
        db_c,
        _offer_payload(
            platform="gamma_dad",
            sku="G1",
            city="DAD",
            name="Charles Heidsieck Brut",
            brand="Champagne Charles Heidsieck",
            price="2100000",
            price_includes_vat=None,
        ),
    )
    stale_info = check_master_staleness(artifacts_dir=root, out_db=master)
    assert stale_info["stale"] is True
    assert stale_info["added"] == [str(db_c.resolve())]
    assert build_main(["--artifacts-dir", str(root), "--out", str(master), "--check-stale"]) == 2

    assert build_main(["--artifacts-dir", str(root), "--out", str(master)]) == 0
    assert build_main(["--artifacts-dir", str(root), "--out", str(master), "--verify-only"]) == 0

    engine = create_db_engine(f"sqlite:///{master}")
    with create_session_factory(engine)() as session:
        offers = list(session.scalars(select(Offer).order_by(Offer.source_sku)))
        assert len(offers) == 3
        assert offers[2].brand == "Charles Heidsieck"
        assert "charles heidsieck" in offers[2].search_text
    engine.dispose()


def test_build_master_fail_closed_preserves_existing_db(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    db_a = root / "alpha" / "alpha_preview.db"
    _make_supplier_db(
        db_a,
        _offer_payload(
            platform="alpha_hn",
            sku="A1",
            city="HAN",
            name="Wine A",
            brand="Montes",
            price="500000",
        ),
    )
    master = root / "master.db"
    r1 = build_master_db(artifacts_dir=root, out_db=master)
    assert r1.offers == 1
    orig_bytes = master.read_bytes()

    # Duplicate source DB must fail loud and keep existing master.db completely untouched.
    db_dup = root / "alpha_copy" / "alpha_copy_preview.db"
    db_dup.parent.mkdir(parents=True, exist_ok=True)
    db_dup.write_bytes(db_a.read_bytes())

    assert build_main(["--artifacts-dir", str(root), "--out", str(master)]) == 1
    assert master.read_bytes() == orig_bytes
    assert not (root / "master.db.tmp").exists()


def test_build_master_allows_multi_row_price_history_after_refresh(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    db_a = root / "alpha" / "alpha_preview.db"
    _make_supplier_db(
        db_a,
        _offer_payload(
            platform="alpha_hn",
            sku="A1",
            city="HAN",
            name="Wine A",
            brand="Montes",
            price="500000",
        ),
    )
    updated = _offer_payload(
        platform="alpha_hn",
        sku="A1",
        city="HAN",
        name="Wine A",
        brand="Montes",
        price="550000",
    )
    updated["source"]["fetched_at"] = datetime(2027, 1, 1, 0, 0, tzinfo=UTC).isoformat().replace("+00:00", "Z")
    engine = create_db_engine(f"sqlite:///{db_a}")
    with create_session_factory(engine)() as session:
        res = ingest_batch(session, [updated])
        assert res.updated_count == 1
    engine.dispose()

    master = root / "master.db"
    report = build_master_db(artifacts_dir=root, out_db=master)
    assert report.offers == 1
    assert report.offer_price_history == 2
    assert build_main(["--artifacts-dir", str(root), "--out", str(master), "--verify-only"]) == 0
