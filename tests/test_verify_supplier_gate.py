from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from fnb_supplier_api.db.base import Base
from fnb_supplier_api.scripts.verify_supplier_gate import main as gate_main, verify_supplier_db
from sqlalchemy import create_engine


def _init_db(db_path: Path) -> sqlite3.Connection:
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    engine.dispose()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.execute(
        """
        INSERT INTO categories (
            category_code, category_group, display_name_vi, brand_policy,
            review_status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("sauce_condiment", "condiments", "Sốt và gia vị", "REQUIRED", "approved", "2026-12-30T00:00:00Z", "2026-12-30T00:00:00Z"),
    )
    con.execute(
        """
        INSERT INTO categories (
            category_code, category_group, display_name_vi, brand_policy,
            review_status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("frozen_seafood_bulk", "seafood", "Hải sản đông lạnh sỉ", "OPTIONAL", "approved", "2026-12-30T00:00:00Z", "2026-12-30T00:00:00Z"),
    )
    con.execute(
        """
        INSERT INTO suppliers (
            supplier_id, name, supplier_role, city_code, phone, secondary_phones,
            external_refs, website_url, source_platform, dedupe_key, search_text,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "sup_1",
            "NCC Mẫu",
            "producer",
            "DAD",
            "+84901234567",
            "[]",
            "{}",
            "https://example.com/",
            "demo",
            "demo:1",
            "ncc mau",
            "2026-12-30T00:00:00Z",
            "2026-12-30T00:00:00Z",
        ),
    )
    con.commit()
    return con


def _insert_offer(
    con: sqlite3.Connection,
    *,
    offer_id: str = "off_1",
    sku: str = "SKU-1",
    source_key: str = "sku:SKU-1",
    name: str = "Nước mắm nhĩ 500ml",
    cat: str = "sauce_condiment",
    brand: str | None = "Phước Vị",
    brand_slug: str | None = "phuoc-vi",
    unit_price: str | None = "50000",
    raw_price: str | None = "50000",
    spiv: int | None = 1,
    qty: str | None = "500",
    qty_unit: str | None = "ml",
    base_unit: str | None = "l",
    ppbu: str | None = "100000.0000",
    url: str = "https://example.com/sp-1",
    add_history: bool = True,
) -> None:
    con.execute(
        """
        INSERT INTO offers (
            offer_id, supplier_id, category_code, category_review_status, raw_category_path,
            product_name, is_packaged, brand_status, brand, brand_slug,
            unit, net_content_value, net_content_unit, currency,
            unit_price, price_per_base_unit, base_unit, price_updated_at,
            source_platform, source_type, source_sku, source_key,
            source_url, source_api_endpoint, source_price_includes_vat,
            source_raw_price, source_fetched_at, source_http_status,
            search_text, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            offer_id,
            "sup_1",
            cat,
            "approved",
            "Nước mắm",
            name,
            1,
            "branded" if brand else "unbranded",
            brand,
            brand_slug,
            "bottle",
            qty,
            qty_unit if qty else None,
            "VND",
            unit_price,
            ppbu,
            base_unit if ppbu else None,
            "2026-12-30T00:00:00Z",
            "demo",
            "api",
            sku,
            source_key,
            url,
            "https://example.com/wp-json/wc/store/v1/products",
            spiv,
            raw_price,
            "2026-12-30T00:00:00Z",
            200,
            name.lower(),
            "2026-12-30T00:00:00Z",
            "2026-12-30T00:00:00Z",
        ),
    )
    if add_history:
        con.execute(
            """
            INSERT INTO offer_price_history (
                id, offer_id, unit, net_content_value, net_content_unit,
                unit_price, price_per_base_unit, base_unit, source_url,
                source_raw_price, source_price_includes_vat, fetched_at, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"hist_{offer_id}",
                offer_id,
                "bottle",
                qty,
                qty_unit if qty else None,
                unit_price,
                ppbu,
                base_unit if ppbu else None,
                url,
                raw_price,
                spiv,
                "2026-12-30T00:00:00Z",
                "2026-12-30T00:00:00Z",
            ),
        )
    con.commit()


def test_verify_gate_pass_clean_db(tmp_path: Path) -> None:
    db = tmp_path / "clean.db"
    con = _init_db(db)
    _insert_offer(con)
    con.close()
    raw_file = tmp_path / "raw.json"
    # Woo variable expansion: 1 parent variable (excluded) + 1 variation = 1 raw SKU
    raw_file.write_text(
        json.dumps({"items": [{"id": 10, "type": "variable"}], "variations": [{"id": 11, "parent": 10}]}),
        encoding="utf-8",
    )

    res = verify_supplier_db(db, raw_json=raw_file)
    assert res["verdict"] == "PASS"
    assert res["failures"] == []
    assert res["flags"] == []
    assert gate_main(["--db", str(db), "--raw-json", str(raw_file)]) == 0


def test_verify_gate_pass_with_flags_standing_policy(tmp_path: Path) -> None:
    db = tmp_path / "flags.db"
    con = _init_db(db)
    _insert_offer(con, offer_id="off_1", sku="1", source_key="sku:1", unit_price=None, raw_price="50000", spiv=None, ppbu=None)
    _insert_offer(con, offer_id="off_2", sku="2", source_key="sku:2", unit_price=None, raw_price=None, spiv=None, ppbu=None)
    con.execute(
        """
        INSERT INTO ingestion_quarantine (
            id, source_platform, source_key, source_url, raw_category_path,
            reason_code, violations, raw_payload, status, reprocess_attempts, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "q_1",
            "demo",
            "sku:3",
            "https://example.com/sp-3",
            "Nước mắm",
            "BRAND_REQUIRED",
            "[]",
            json.dumps({"product_name": "Nước mắm thủ công"}),
            "pending",
            0,
            "2026-12-30T00:00:00Z",
            "2026-12-30T00:00:00Z",
        ),
    )
    con.commit()
    con.close()

    res = verify_supplier_db(db, expected_raw=3)
    assert res["verdict"] == "PASS_WITH_FLAGS"
    codes = {f["code"] for f in res["flags"]}
    assert {"PENDING_QUARANTINE_SP01_SP05", "VAT_UNKNOWN_SP02", "NO_PRICE_SP03", "SOURCE_DUPLICATE_TITLE_SP04"} <= codes
    assert gate_main(["--db", str(db), "--expected-raw", "3"]) == 0


def test_verify_gate_fails_on_hard_gate_violations(tmp_path: Path) -> None:
    db = tmp_path / "bad.db"
    con = _init_db(db)
    # Invalid phone (labeled MST tax code)
    con.execute("UPDATE suppliers SET phone = 'MST 0319614685' WHERE supplier_id = 'sup_1'")
    # NBSP + non-F&B scope leak + bad Decimal 5dp + missing price history
    _insert_offer(
        con,
        offer_id="off_1",
        sku="1",
        source_key="sku:1",
        name="Voucher\xa0quà tặng",
        ppbu="100.12345",
        add_history=False,
    )
    # Empty container net_content leak + frozen bulk leak (processed/steamed)
    _insert_offer(
        con,
        offer_id="off_2",
        sku="2",
        source_key="sku:2",
        name="Tôm hấp size lớn",
        cat="frozen_seafood_bulk",
        brand=None,
        brand_slug=None,
        qty="1000",
        ppbu="50.0000",
    )
    _insert_offer(
        con,
        offer_id="off_3",
        sku="3",
        source_key="sku:3",
        name="Hộp nhựa đựng thực phẩm 1.5L",
        qty="1.5",
        ppbu=None,
    )
    # Discarded row with NULL source_key
    con.execute(
        """
        INSERT INTO ingestion_quarantine (
            id, source_platform, source_key, source_url, raw_category_path,
            reason_code, violations, raw_payload, status, reprocess_attempts, created_at, updated_at
        ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "q_d1",
            "demo",
            "https://example.com/sp-d",
            "Khóa học",
            "NON_FNB_DISCARDED",
            "[]",
            "{}",
            "discarded",
            0,
            "2026-12-30T00:00:00Z",
            "2026-12-30T00:00:00Z",
        ),
    )
    con.commit()
    con.close()

    # Peer DB with conflicting brand display name for same brand_slug
    peer = tmp_path / "peer.db"
    pcon = _init_db(peer)
    _insert_offer(pcon, brand="PHUOC VI", brand_slug="phuoc-vi")
    pcon.close()

    res = verify_supplier_db(db, peer_dbs=[peer], expected_raw=99)
    assert res["verdict"] == "FAIL"
    fcodes = {f["code"] for f in res["failures"]}
    assert {
        "PRICE_HISTORY_MISMATCH",
        "RAW_COUNT_MISMATCH",
        "DISCARDED_NULL_SOURCE_KEY",
        "HG_CONTACT_01",
        "TEXT_HYGIENE",
        "DECIMAL_PRECISION",
        "HG_SCOPE_01_LEAK",
        "HG_PACK_01_EMPTY_CONTAINER",
        "HG_CAT_01_BULK_LEAK",
        "BRAND_SLUG_CONFLICT",
    } <= fcodes
    assert gate_main(["--db", str(db), "--peer-dbs", str(peer), "--expected-raw", "99"]) == 1
