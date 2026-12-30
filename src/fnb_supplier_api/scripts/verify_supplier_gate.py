from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import html
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any
import unicodedata

from ..adapters.base import (
    is_empty_container_or_machine,
    is_non_fnb_discard,
    resolve_frozen_protein_category,
)
from ..hard_gates import evaluate_contact_gate
from ..normalize import NormalizationError, compute_price_per_base_unit, sanitize_and_validate_url

_HTML_ENTITY_RE = re.compile(r"&(?:#\d+|#x[0-9a-fA-F]+|[a-zA-Z]{2,12});")
_DOUBLE_SPACE_RE = re.compile(r" {2,}")
_SECRET_TOKEN_RE = re.compile(
    r"(?:sk-[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{30,}|ghp_[A-Za-z0-9]{30,}|"
    r"Bearer\s+[A-Za-z0-9._-]{20,})",
)
_Q4 = Decimal("0.0001")


def _parse_dec(raw: Any) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return None


def _text_hygiene_issues(value: str | None) -> list[str]:
    if not value:
        return []
    issues: list[str] = []
    if "\xa0" in value:
        issues.append("NBSP")
    if value != unicodedata.normalize("NFC", value):
        issues.append("NON_NFC")
    if _DOUBLE_SPACE_RE.search(value):
        issues.append("DOUBLE_SPACE")
    m = _HTML_ENTITY_RE.search(value)
    if m and html.unescape(m.group(0)) != m.group(0):
        issues.append(f"HTML_ENTITY({m.group(0)})")
    return issues


def _has_secret(value: str | None) -> bool:
    return bool(value and _SECRET_TOKEN_RE.search(value))


def _load_expected_raw(raw_json: Path | None, expected_raw: int | None) -> int | None:
    if expected_raw is not None:
        return expected_raw
    if raw_json is None:
        return None
    data = json.loads(raw_json.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        items = data.get("items")
        variations = data.get("variations")
        if isinstance(items, list) and isinstance(variations, list):
            var_parent_ids = {v.get("parent") for v in variations if v.get("parent") is not None}
            non_expanded = [
                it for it in items
                if it.get("type") != "variable" and it.get("id") not in var_parent_ids
            ]
            return len(non_expanded) + len(variations)
        for key in ("items", "records", "products", "data"):
            if isinstance(data.get(key), list):
                return len(data[key])
    raise ValueError(f"Cannot infer raw item count from {raw_json}")


def _collect_brand_slugs(db_path: Path, slug_map: dict[str, set[str]]) -> None:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "offers" not in tables:
            return
        cols = {r[1] for r in con.execute("PRAGMA table_info(offers)").fetchall()}
        if {"brand_slug", "brand"} <= cols:
            for slug, brand in con.execute(
                "SELECT DISTINCT brand_slug, brand FROM offers WHERE brand_slug IS NOT NULL AND brand IS NOT NULL"
            ).fetchall():
                slug_map[str(slug)].add(str(brand))
    finally:
        con.close()


def _parse_secondary_phones(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw if x is not None]
    if isinstance(raw, str):
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x is not None]
    return []


def verify_supplier_db(
    db_path: Path,
    *,
    peer_dbs: list[Path] | None = None,
    raw_json: Path | None = None,
    expected_raw: int | None = None,
) -> dict[str, Any]:
    """Run unified read-only Hard Gate & Standing Policy (SP-01..SP-05) audit on a supplier DB."""
    if not db_path.exists():
        return {
            "db": str(db_path),
            "verdict": "FAIL",
            "counts": {},
            "failures": [{"code": "DB_MISSING", "detail": str(db_path)}],
            "flags": [],
        }

    failures: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []
    peer_dbs = peer_dbs or []

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        required_tables = {"suppliers", "offers", "offer_price_history", "ingestion_quarantine"}
        missing_tables = sorted(required_tables - tables)
        if missing_tables:
            return {
                "db": str(db_path),
                "verdict": "FAIL",
                "counts": {},
                "failures": [{"code": "SCHEMA_MISSING_TABLES", "detail": ",".join(missing_tables)}],
                "flags": [],
            }

        # 1. Foreign key integrity
        fk_errors = con.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            failures.append({"code": "FK_ERROR", "count": len(fk_errors), "sample": [tuple(r) for r in fk_errors[:5]]})

        # 2. Counts & reconciliation
        offers_rows = con.execute("SELECT * FROM offers").fetchall()
        offers_count = len(offers_rows)
        history_count = con.execute("SELECT COUNT(*) FROM offer_price_history").fetchone()[0]
        distinct_hist_offers = con.execute("SELECT COUNT(DISTINCT offer_id) FROM offer_price_history").fetchone()[0]
        if history_count != offers_count or distinct_hist_offers != offers_count:
            failures.append(
                {
                    "code": "PRICE_HISTORY_MISMATCH",
                    "offers": offers_count,
                    "history": history_count,
                    "distinct_offer_id": distinct_hist_offers,
                }
            )

        q_rows = con.execute("SELECT * FROM ingestion_quarantine").fetchall()
        pending_rows = [r for r in q_rows if r["status"] != "discarded"]
        discarded_rows = [r for r in q_rows if r["status"] == "discarded"]
        db_raw_total = offers_count + len(pending_rows) + len(discarded_rows)

        sup_rows = con.execute("SELECT * FROM suppliers").fetchall()
        exp_raw = _load_expected_raw(raw_json, expected_raw)
        if exp_raw is not None and exp_raw != db_raw_total:
            # Handle multi-region single-catalog snapshots (e.g. hutrapack: 73 items x 3 regions = 219)
            sku_sets = [
                {
                    r["source_sku"]
                    for r in offers_rows
                    if r["supplier_id"] == sr["supplier_id"] and r["source_sku"]
                }
                for sr in sup_rows
            ]
            same_catalog_across_regions = (
                raw_json is not None
                and expected_raw is None
                and len(sup_rows) > 1
                and not pending_rows
                and not discarded_rows
                and all(s and s == sku_sets[0] for s in sku_sets)
            )
            effective_expected = exp_raw * len(sup_rows) if same_catalog_across_regions else exp_raw
            if effective_expected != db_raw_total:
                failures.append(
                    {
                        "code": "RAW_COUNT_MISMATCH",
                        "expected_raw": effective_expected,
                        "db_raw_total": db_raw_total,
                        "offers": offers_count,
                        "pending": len(pending_rows),
                        "discarded": len(discarded_rows),
                    }
                )
            exp_raw = effective_expected

        # 3. Duplicate source keys & NULL source_key on discarded
        offer_key_counts = Counter((r["source_platform"], r["source_key"]) for r in offers_rows)
        dup_offer_keys = [k for k, v in offer_key_counts.items() if v > 1]
        if dup_offer_keys:
            failures.append({"code": "DUPLICATE_OFFER_SOURCE_KEY", "count": len(dup_offer_keys), "sample": dup_offer_keys[:5]})

        null_discard_keys = [r["id"] for r in discarded_rows if not r["source_key"]]
        if null_discard_keys:
            failures.append({"code": "DISCARDED_NULL_SOURCE_KEY", "count": len(null_discard_keys), "sample": null_discard_keys[:5]})

        discard_key_counts = Counter(
            (r["source_platform"], r["source_key"]) for r in discarded_rows if r["source_key"]
        )
        dup_discard_keys = [k for k, v in discard_key_counts.items() if v > 1]
        if dup_discard_keys:
            failures.append({"code": "DUPLICATE_DISCARD_SOURCE_KEY", "count": len(dup_discard_keys), "sample": dup_discard_keys[:5]})

        # 4. HG-CONTACT-01 on suppliers
        for sr in sup_rows:
            violations = evaluate_contact_gate(
                phone=sr["phone"],
                secondary_phones=_parse_secondary_phones(sr["secondary_phones"]),
            )
            if violations:
                failures.append(
                    {
                        "code": "HG_CONTACT_01",
                        "supplier_id": sr["supplier_id"],
                        "violations": [v.reason_code for v in violations],
                    }
                )
            if _has_secret(sr["website_url"]):
                failures.append({"code": "SECRET_LEAK", "where": f"supplier:{sr['supplier_id']}"})

        # 5. Per-offer checks: hygiene, secrets, URL, Decimal, HG-SCOPE-01, HG-PACK-01, HG-CAT-01 + SP flags
        hygiene_hits: list[dict[str, Any]] = []
        secret_hits: list[str] = []
        url_hits: list[str] = []
        decimal_hits: list[dict[str, Any]] = []
        scope_hits: list[str] = []
        pack_hits: list[str] = []
        cat_hits: list[dict[str, Any]] = []

        unknown_vat_count = 0
        no_price_count = 0
        title_counter: Counter[tuple[str, str]] = Counter()
        slug_map: dict[str, set[str]] = defaultdict(set)

        for r in offers_rows:
            sku = str(r["source_sku"] or r["source_key"] or r["offer_id"])
            name = str(r["product_name"] or "")
            brand = r["brand"]
            raw_cat = r["raw_category_path"]

            if r["brand_slug"] and brand:
                slug_map[str(r["brand_slug"])].add(str(brand))

            # Text hygiene on key display fields
            for col in ("product_name", "brand", "origin_region"):
                issues = _text_hygiene_issues(r[col])
                if issues:
                    hygiene_hits.append({"sku": sku, "field": col, "issues": issues})

            # Secret & URL safety
            for col in ("product_name", "raw_category_path", "source_url", "source_api_endpoint"):
                if _has_secret(r[col]):
                    secret_hits.append(f"{sku}:{col}")
            for col in ("source_url", "source_api_endpoint"):
                val = r[col]
                if val:
                    try:
                        sanitize_and_validate_url(val)
                    except NormalizationError:
                        url_hits.append(f"{sku}:{col}")

            # Decimal precision & exact repo unit-conversion arithmetic (g->kg, ml->l, etc.)
            unit_price = _parse_dec(r["unit_price"])
            qty = _parse_dec(r["net_content_value"])
            ppbu = _parse_dec(r["price_per_base_unit"])
            if ppbu is not None:
                exp = ppbu.as_tuple().exponent
                if isinstance(exp, int) and exp < -4:
                    decimal_hits.append({"sku": sku, "issue": "PPBU_MORE_THAN_4DP", "value": str(ppbu)})
                elif unit_price is not None:
                    expected_ppbu, expected_base_unit = compute_price_per_base_unit(
                        unit_price, r["unit"], qty, r["net_content_unit"]
                    )
                    if expected_ppbu is None or expected_base_unit != r["base_unit"] or abs(expected_ppbu - ppbu) > _Q4:
                        decimal_hits.append(
                            {
                                "sku": sku,
                                "issue": "PPBU_MATH_MISMATCH",
                                "expected": f"{expected_ppbu} {expected_base_unit}",
                                "actual": f"{ppbu} {r['base_unit']}",
                            }
                        )

            # HG-SCOPE-01 leakage check
            if is_non_fnb_discard(name, raw_cat):
                scope_hits.append(sku)

            # HG-PACK-01 empty container/machine net_content leakage
            if r["net_content_value"] is not None and is_empty_container_or_machine(name):
                pack_hits.append(sku)

            # HG-CAT-01 frozen bulk leakage
            cat = r["category_code"]
            if cat in ("frozen_meat_bulk", "frozen_seafood_bulk"):
                base_cat = "frozen_meat" if cat == "frozen_meat_bulk" else "frozen_seafood"
                checked = resolve_frozen_protein_category(base_cat, name, brand)
                if checked != cat:
                    cat_hits.append({"sku": sku, "category_code": cat, "expected": checked, "name": name})

            # Standing Policy informational flags
            raw_price = _parse_dec(r["source_raw_price"])
            if raw_price is None or raw_price <= 0:
                no_price_count += 1
            elif r["source_price_includes_vat"] is None:
                unknown_vat_count += 1

            norm_title = unicodedata.normalize("NFC", name).strip().lower()
            title_counter[(str(r["supplier_id"]), norm_title)] += 1

        # Also check HG-SCOPE-01 leakage into pending quarantine
        for qr in pending_rows:
            raw_payload = qr["raw_payload"]
            q_name = ""
            if isinstance(raw_payload, str) and raw_payload:
                try:
                    parsed = json.loads(raw_payload)
                    if isinstance(parsed, dict):
                        q_name = str(parsed.get("product_name") or "")
                except json.JSONDecodeError:
                    pass
            if is_non_fnb_discard(q_name, qr["raw_category_path"]):
                scope_hits.append(f"pending:{qr['source_key'] or qr['id']}")

        if hygiene_hits:
            failures.append({"code": "TEXT_HYGIENE", "count": len(hygiene_hits), "sample": hygiene_hits[:5]})
        if secret_hits:
            failures.append({"code": "SECRET_LEAK", "count": len(secret_hits), "sample": secret_hits[:5]})
        if url_hits:
            failures.append({"code": "HG_SRC_01_URL", "count": len(url_hits), "sample": url_hits[:5]})
        if decimal_hits:
            failures.append({"code": "DECIMAL_PRECISION", "count": len(decimal_hits), "sample": decimal_hits[:5]})
        if scope_hits:
            failures.append({"code": "HG_SCOPE_01_LEAK", "count": len(scope_hits), "sample": scope_hits[:5]})
        if pack_hits:
            failures.append({"code": "HG_PACK_01_EMPTY_CONTAINER", "count": len(pack_hits), "sample": pack_hits[:5]})
        if cat_hits:
            failures.append({"code": "HG_CAT_01_BULK_LEAK", "count": len(cat_hits), "sample": cat_hits[:5]})

        # 6. Cross-DB brand_slug conflict check (HG-BRAND-06)
        for peer in peer_dbs:
            if peer.resolve() != db_path.resolve() and peer.exists():
                _collect_brand_slugs(peer, slug_map)
        slug_conflicts = {k: sorted(v) for k, v in slug_map.items() if len(v) > 1}
        if slug_conflicts:
            failures.append(
                {
                    "code": "BRAND_SLUG_CONFLICT",
                    "count": len(slug_conflicts),
                    "sample": dict(list(slug_conflicts.items())[:5]),
                }
            )

        # Standing Policy flags (do NOT block commit)
        if pending_rows:
            reasons = Counter(str(r["reason_code"]) for r in pending_rows)
            flags.append({"code": "PENDING_QUARANTINE_SP01_SP05", "count": len(pending_rows), "by_reason": dict(sorted(reasons.items()))})
        if discarded_rows:
            flags.append({"code": "DISCARDED_NON_FNB_HG_SCOPE_01", "count": len(discarded_rows)})
        if unknown_vat_count:
            flags.append({"code": "VAT_UNKNOWN_SP02", "count": unknown_vat_count})
        if no_price_count:
            flags.append({"code": "NO_PRICE_SP03", "count": no_price_count})
        dup_titles = [t for (_, t), cnt in title_counter.items() if cnt > 1]
        if dup_titles:
            flags.append({"code": "SOURCE_DUPLICATE_TITLE_SP04", "count": len(dup_titles), "sample": dup_titles[:5]})

        verdict = "FAIL" if failures else ("PASS_WITH_FLAGS" if flags else "PASS")
        return {
            "db": str(db_path),
            "verdict": verdict,
            "counts": {
                "raw_total": db_raw_total,
                "expected_raw": exp_raw,
                "offers": offers_count,
                "pending": len(pending_rows),
                "discarded": len(discarded_rows),
                "suppliers": len(sup_rows),
                "pending_pct": round((len(pending_rows) * 100.0 / db_raw_total), 2) if db_raw_total else 0.0,
            },
            "failures": failures,
            "flags": flags,
        }
    finally:
        con.close()


def _format_summary(res: dict[str, Any]) -> str:
    c = res.get("counts") or {}
    name = Path(res["db"]).name
    flag_codes = [f"{f['code']}={f['count']}" for f in res.get("flags", [])]
    fail_codes = [f"{f['code']}={f.get('count', 1)}" for f in res.get("failures", [])]
    parts = [
        f"GATE: {res['verdict']} | {name}",
        f"raw={c.get('raw_total', '?')} offers={c.get('offers', '?')} pending={c.get('pending', '?')} ({c.get('pending_pct', 0)}%) discarded={c.get('discarded', '?')}",
    ]
    if fail_codes:
        parts.append("FAILS[" + ", ".join(fail_codes) + "]")
    if flag_codes:
        parts.append("FLAGS[" + ", ".join(flag_codes) + "]")
    return " | ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Unified read-only Hard Gate & Standing Policy verifier.")
    parser.add_argument("--db", type=Path, required=True, help="Target supplier preview SQLite DB path.")
    parser.add_argument("--peer-dbs", type=Path, nargs="*", default=[], help="Peer DB paths for cross-DB brand_slug conflict check.")
    parser.add_argument("--raw-json", type=Path, default=None, help="Optional raw snapshot JSON to strictly assert raw_total.")
    parser.add_argument("--expected-raw", type=int, default=None, help="Optional integer raw item count to strictly assert raw_total.")
    parser.add_argument("--json", action="store_true", help="Emit full JSON report instead of single-line summary.")
    args = parser.parse_args(argv)

    res = verify_supplier_db(
        args.db,
        peer_dbs=args.peer_dbs,
        raw_json=args.raw_json,
        expected_raw=args.expected_raw,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(_format_summary(res))
    return 1 if res["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
