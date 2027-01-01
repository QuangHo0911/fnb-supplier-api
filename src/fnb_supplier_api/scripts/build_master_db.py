from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Any

from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..hard_gates import clean_display_brand
from ..normalize import normalize_brand_slug, normalize_vietnamese_search_text

DEFAULT_ARTIFACTS_DIR = Path.home() / "Artifacts" / "fnb-supplier-api"
DEFAULT_MASTER_DB = DEFAULT_ARTIFACTS_DIR / "master.db"
DEFAULT_MANIFEST_NAME = "master_manifest.json"

_EXCLUDED_DB_NAME_RE = re.compile(
    r"(?:^master.*\.db$|\.r\d+[a-z]?\.db$|step2_preview|\.(?:tmp|bak)\.db$)",
    re.IGNORECASE,
)

# Tables copied in strict foreign-key dependency order.
ORDERED_TABLES: tuple[str, ...] = (
    "categories",
    "suppliers",
    "source_category_mappings",
    "offers",
    "offer_price_history",
    "ingestion_quarantine",
)


class MasterBuildError(RuntimeError):
    """Raised when merging supplier DBs into master.db fails validation."""


@dataclass(frozen=True)
class SourceDBInfo:
    path: str
    sha256: str
    size_bytes: int
    suppliers: int
    offers: int
    pending: int
    discarded: int


@dataclass(frozen=True)
class MasterBuildReport:
    out_db: str
    manifest_path: str
    built_at: str
    source_count: int
    categories: int
    suppliers: int
    source_category_mappings: int
    offers: int
    offer_price_history: int
    quarantine_total: int
    pending: int
    discarded: int
    distinct_brands: int
    aliases_updated: int
    alias_examples: list[dict[str, str]]
    brand_slug_conflicts: int
    fk_errors: int
    integrity_check: str
    master_sha256: str
    sources: list[dict[str, Any]]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_active_supplier_db(path: Path, *, exclude_paths: set[Path] | None = None) -> bool:
    if not path.is_file() or path.suffix.lower() != ".db":
        return False
    if any(part.startswith(".") for part in path.parts):
        return False
    if _EXCLUDED_DB_NAME_RE.search(path.name):
        return False
    if exclude_paths and path.resolve() in exclude_paths:
        return False
    return True


def discover_supplier_dbs(
    artifacts_dir: Path,
    *,
    exclude_paths: set[Path] | None = None,
) -> list[Path]:
    """Dynamically find all active supplier preview/live DBs under artifacts_dir (no hardcoded list)."""
    if not artifacts_dir.exists():
        raise MasterBuildError(f"Artifacts directory does not exist: {artifacts_dir}")
    resolved_excludes = {p.resolve() for p in (exclude_paths or set())}
    found = [
        p.resolve()
        for p in artifacts_dir.rglob("*.db")
        if _is_active_supplier_db(p, exclude_paths=resolved_excludes)
    ]
    found.sort(key=lambda p: str(p))
    return found


def _open_ro(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [str(r[1]) for r in con.execute(f"PRAGMA table_info({table})")]


def _build_offer_search_text(
    product_name: str,
    brand: str | None,
    category_code: str | None,
    raw_category_path: str | None,
    origin_region: str | None,
) -> str:
    return normalize_vietnamese_search_text(
        f"{product_name} {brand or ''} {category_code or ''} {raw_category_path or ''} {origin_region or ''}"
    )


def _create_empty_schema(db_path: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    engine = create_db_engine(f"sqlite:///{db_path.resolve().as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
        with create_session_factory(engine)() as session:
            seed_starter_categories(session)
    finally:
        engine.dispose()


def _copy_rows_validated(
    source_dbs: list[Path],
    target_db: Path,
    *,
    apply_aliases: bool = True,
) -> tuple[list[SourceDBInfo], int, list[dict[str, str]]]:
    dst = sqlite3.connect(str(target_db))
    dst.execute("PRAGMA foreign_keys=ON")
    dst.execute("PRAGMA journal_mode=OFF")
    dst.execute("PRAGMA synchronous=OFF")

    dst_cols = {t: _table_columns(dst, t) for t in ORDERED_TABLES}
    dst_col_sets = {t: set(cols) for t, cols in dst_cols.items()}

    existing_cats: dict[str, tuple[str, str]] = {
        str(r[0]): (str(r[1]), str(r[2]))
        for r in dst.execute("SELECT category_code, brand_policy, review_status FROM categories")
    }
    seen_sup_ids: dict[str, str] = {}
    seen_sup_dedupe: dict[str, str] = {}
    seen_map_ids: dict[str, str] = {}
    seen_map_keys: dict[tuple[str, str], str] = {}
    seen_offer_ids: dict[str, str] = {}
    seen_offer_keys: dict[tuple[str, str], str] = {}
    seen_hist_ids: dict[str, str] = {}
    seen_quar_ids: dict[str, str] = {}
    brand_slug_names: dict[str, set[str]] = defaultdict(set)

    source_infos: list[SourceDBInfo] = []
    aliases_updated = 0
    alias_examples: list[dict[str, str]] = []
    seen_alias_pairs: set[tuple[str, str]] = set()

    try:
        dst.execute("BEGIN")
        for src_path in source_dbs:
            label = src_path.name
            with _open_ro(src_path) as src:
                existing_tables = {
                    str(r[0]) for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                missing_tables = [t for t in ORDERED_TABLES if t not in existing_tables]
                if missing_tables:
                    raise MasterBuildError(f"{src_path}: missing required tables {missing_tables}")

                for t in ORDERED_TABLES:
                    s_cols = _table_columns(src, t)
                    if set(s_cols) != dst_col_sets[t]:
                        extra = sorted(set(s_cols) - dst_col_sets[t])
                        missing = sorted(dst_col_sets[t] - set(s_cols))
                        raise MasterBuildError(
                            f"{src_path}: schema mismatch in table '{t}' (extra={extra}, missing={missing})"
                        )

                # 1. categories (merge only new custom categories; verify policy compatibility on shared codes).
                cat_cols = dst_cols["categories"]
                cat_sql = f"INSERT INTO categories ({', '.join(cat_cols)}) VALUES ({', '.join('?' for _ in cat_cols)})"
                for row in src.execute(f"SELECT {', '.join(cat_cols)} FROM categories"):
                    code = str(row["category_code"])
                    sig = (str(row["brand_policy"]), str(row["review_status"]))
                    if code in existing_cats:
                        if existing_cats[code] != sig:
                            raise MasterBuildError(
                                f"{src_path}: category '{code}' conflicts with existing policy/status {existing_cats[code]} vs {sig}"
                            )
                        continue
                    dst.execute(cat_sql, tuple(row[c] for c in cat_cols))
                    existing_cats[code] = sig

                # 2. suppliers
                sup_cols = dst_cols["suppliers"]
                sup_sql = f"INSERT INTO suppliers ({', '.join(sup_cols)}) VALUES ({', '.join('?' for _ in sup_cols)})"
                sup_cnt = 0
                for row in src.execute(f"SELECT {', '.join(sup_cols)} FROM suppliers"):
                    sid = str(row["supplier_id"])
                    dk = str(row["dedupe_key"])
                    if sid in seen_sup_ids:
                        raise MasterBuildError(f"{label}: duplicate supplier_id '{sid}' (also in {seen_sup_ids[sid]})")
                    if dk in seen_sup_dedupe:
                        raise MasterBuildError(f"{label}: duplicate supplier dedupe_key '{dk}' (also in {seen_sup_dedupe[dk]})")
                    seen_sup_ids[sid] = label
                    seen_sup_dedupe[dk] = label
                    dst.execute(sup_sql, tuple(row[c] for c in sup_cols))
                    sup_cnt += 1

                # 3. source_category_mappings
                map_cols = dst_cols["source_category_mappings"]
                map_sql = f"INSERT INTO source_category_mappings ({', '.join(map_cols)}) VALUES ({', '.join('?' for _ in map_cols)})"
                for row in src.execute(f"SELECT {', '.join(map_cols)} FROM source_category_mappings"):
                    mid = str(row["id"])
                    mk = (str(row["source_platform"]), str(row["raw_category_norm"]))
                    if mid in seen_map_ids:
                        raise MasterBuildError(f"{label}: duplicate mapping id '{mid}' (also in {seen_map_ids[mid]})")
                    if mk in seen_map_keys:
                        raise MasterBuildError(f"{label}: duplicate mapping key {mk} (also in {seen_map_keys[mk]})")
                    seen_map_ids[mid] = label
                    seen_map_keys[mk] = label
                    dst.execute(map_sql, tuple(row[c] for c in map_cols))

                # 4. offers (apply BRAND_CANONICAL_ALIASES & keep search_text aligned).
                off_cols = dst_cols["offers"]
                off_sql = f"INSERT INTO offers ({', '.join(off_cols)}) VALUES ({', '.join('?' for _ in off_cols)})"
                off_rows_batch: list[tuple[Any, ...]] = []
                off_cnt = 0
                for row in src.execute(f"SELECT {', '.join(off_cols)} FROM offers"):
                    oid = str(row["offer_id"])
                    ok = (str(row["source_platform"]), str(row["source_key"]))
                    if oid in seen_offer_ids:
                        raise MasterBuildError(f"{label}: duplicate offer_id '{oid}' (also in {seen_offer_ids[oid]})")
                    if ok in seen_offer_keys:
                        raise MasterBuildError(f"{label}: duplicate offer key {ok} (also in {seen_offer_keys[ok]})")
                    seen_offer_ids[oid] = label
                    seen_offer_keys[ok] = label

                    vals = dict(row)
                    orig_brand = vals.get("brand")
                    if orig_brand is not None:
                        if apply_aliases:
                            new_brand = clean_display_brand(str(orig_brand))
                            new_slug = normalize_brand_slug(new_brand)
                            if not new_slug:
                                raise MasterBuildError(f"{label}: empty brand_slug for brand={orig_brand!r} on offer={oid}")
                            if new_brand != orig_brand or new_slug != vals.get("brand_slug"):
                                aliases_updated += 1
                                pair = (str(orig_brand), new_brand)
                                if pair not in seen_alias_pairs and len(alias_examples) < 20:
                                    seen_alias_pairs.add(pair)
                                    alias_examples.append(
                                        {"from": str(orig_brand), "to": new_brand, "slug": new_slug, "source": label}
                                    )
                                vals["brand"] = new_brand
                                vals["brand_slug"] = new_slug
                                vals["search_text"] = _build_offer_search_text(
                                    str(vals["product_name"]),
                                    new_brand,
                                    vals.get("category_code"),
                                    vals.get("raw_category_path"),
                                    vals.get("origin_region"),
                                )
                        final_slug = str(vals["brand_slug"])
                        final_brand = str(vals["brand"])
                        brand_slug_names[final_slug].add(final_brand)

                    off_rows_batch.append(tuple(vals[c] for c in off_cols))
                    off_cnt += 1
                dst.executemany(off_sql, off_rows_batch)

                # 5. offer_price_history
                hist_cols = dst_cols["offer_price_history"]
                hist_sql = f"INSERT INTO offer_price_history ({', '.join(hist_cols)}) VALUES ({', '.join('?' for _ in hist_cols)})"
                hist_batch: list[tuple[Any, ...]] = []
                for row in src.execute(f"SELECT {', '.join(hist_cols)} FROM offer_price_history"):
                    hid = str(row["id"])
                    if hid in seen_hist_ids:
                        raise MasterBuildError(f"{label}: duplicate price history id '{hid}' (also in {seen_hist_ids[hid]})")
                    seen_hist_ids[hid] = label
                    hist_batch.append(tuple(row[c] for c in hist_cols))
                dst.executemany(hist_sql, hist_batch)

                # 6. ingestion_quarantine
                quar_cols = dst_cols["ingestion_quarantine"]
                quar_sql = f"INSERT INTO ingestion_quarantine ({', '.join(quar_cols)}) VALUES ({', '.join('?' for _ in quar_cols)})"
                quar_batch: list[tuple[Any, ...]] = []
                pend_cnt = 0
                disc_cnt = 0
                for row in src.execute(f"SELECT {', '.join(quar_cols)} FROM ingestion_quarantine"):
                    qid = str(row["id"])
                    if qid in seen_quar_ids:
                        raise MasterBuildError(f"{label}: duplicate quarantine id '{qid}' (also in {seen_quar_ids[qid]})")
                    seen_quar_ids[qid] = label
                    st = str(row["status"])
                    if st == "pending":
                        pend_cnt += 1
                    elif st == "discarded":
                        disc_cnt += 1
                    quar_batch.append(tuple(row[c] for c in quar_cols))
                dst.executemany(quar_sql, quar_batch)

            source_infos.append(
                SourceDBInfo(
                    path=str(src_path.resolve()),
                    sha256=_sha256_file(src_path),
                    size_bytes=src_path.stat().st_size,
                    suppliers=sup_cnt,
                    offers=off_cnt,
                    pending=pend_cnt,
                    discarded=disc_cnt,
                )
            )

        conflicts = {s: sorted(names) for s, names in brand_slug_names.items() if len(names) > 1}
        if conflicts:
            sample = dict(list(sorted(conflicts.items()))[:10])
            raise MasterBuildError(
                f"Found {len(conflicts)} cross-DB brand_slug conflicts after canonical aliasing: {sample}"
            )

        fk_rows = dst.execute("PRAGMA foreign_key_check").fetchall()
        if fk_rows:
            raise MasterBuildError(f"PRAGMA foreign_key_check failed with {len(fk_rows)} violation(s): {fk_rows[:5]}")

        dst.commit()
    except Exception:
        dst.rollback()
        raise
    finally:
        dst.close()

    return source_infos, aliases_updated, alias_examples


def _inspect_master_db(db_path: Path) -> dict[str, Any]:
    with _open_ro(db_path) as con:
        integrity = str(con.execute("PRAGMA integrity_check").fetchone()[0])
        fk_errors = len(con.execute("PRAGMA foreign_key_check").fetchall())
        cats = int(con.execute("SELECT COUNT(*) FROM categories").fetchone()[0])
        sups = int(con.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0])
        maps = int(con.execute("SELECT COUNT(*) FROM source_category_mappings").fetchone()[0])
        offs = int(con.execute("SELECT COUNT(*) FROM offers").fetchone()[0])
        hist = int(con.execute("SELECT COUNT(*) FROM offer_price_history").fetchone()[0])
        quar = int(con.execute("SELECT COUNT(*) FROM ingestion_quarantine").fetchone()[0])
        pend = int(con.execute("SELECT COUNT(*) FROM ingestion_quarantine WHERE status='pending'").fetchone()[0])
        disc = int(con.execute("SELECT COUNT(*) FROM ingestion_quarantine WHERE status='discarded'").fetchone()[0])
        distinct_brands = int(
            con.execute("SELECT COUNT(DISTINCT brand_slug) FROM offers WHERE brand_slug IS NOT NULL").fetchone()[0]
        )
        brand_slug_names: dict[str, set[str]] = defaultdict(set)
        for b, s in con.execute("SELECT DISTINCT brand, brand_slug FROM offers WHERE brand_slug IS NOT NULL"):
            brand_slug_names[str(s)].add(str(b))
        conflicts = {s: sorted(n) for s, n in brand_slug_names.items() if len(n) > 1}
        dup_offers = int(
            con.execute(
                "SELECT COUNT(*) FROM (SELECT 1 FROM offers GROUP BY source_platform, source_key HAVING COUNT(*) > 1)"
            ).fetchone()[0]
        )
        dup_sups = int(
            con.execute("SELECT COUNT(*) FROM (SELECT 1 FROM suppliers GROUP BY dedupe_key HAVING COUNT(*) > 1)").fetchone()[0]
        )
    if integrity != "ok":
        raise MasterBuildError(f"integrity_check failed: {integrity}")
    if fk_errors != 0:
        raise MasterBuildError(f"foreign_key_check failed: {fk_errors}")
    if conflicts:
        raise MasterBuildError(f"brand_slug conflicts in master DB: {dict(list(conflicts.items())[:10])}")
    if dup_offers or dup_sups:
        raise MasterBuildError(f"duplicate keys in master DB: offers={dup_offers}, suppliers={dup_sups}")
    if hist < offs:
        raise MasterBuildError(f"offer_price_history ({hist}) < offers ({offs})")
    with _open_ro(db_path) as con:
        missing_hist = int(
            con.execute(
                "SELECT COUNT(*) FROM offers o WHERE NOT EXISTS ("
                "SELECT 1 FROM offer_price_history h WHERE h.offer_id = o.offer_id)"
            ).fetchone()[0]
        )
    if missing_hist:
        raise MasterBuildError(f"{missing_hist} offer(s) in master DB are missing offer_price_history rows")
    return {
        "integrity_check": integrity,
        "fk_errors": fk_errors,
        "categories": cats,
        "suppliers": sups,
        "source_category_mappings": maps,
        "offers": offs,
        "offer_price_history": hist,
        "quarantine_total": quar,
        "pending": pend,
        "discarded": disc,
        "distinct_brands": distinct_brands,
        "brand_slug_conflicts": len(conflicts),
    }


def build_master_db(
    *,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    out_db: Path = DEFAULT_MASTER_DB,
    manifest_path: Path | None = None,
    source_dbs: list[Path] | None = None,
    apply_aliases: bool = True,
) -> MasterBuildReport:
    """Atomically merge all active supplier SQLite DBs into a single serving master.db."""
    out_resolved = out_db.expanduser().resolve()
    manifest_resolved = (
        manifest_path.expanduser().resolve()
        if manifest_path is not None
        else out_resolved.parent / DEFAULT_MANIFEST_NAME
    )
    if source_dbs is None:
        sources = discover_supplier_dbs(artifacts_dir.expanduser().resolve(), exclude_paths={out_resolved})
    else:
        sources = [p.expanduser().resolve() for p in source_dbs]
        missing = [str(p) for p in sources if not p.is_file()]
        if missing:
            raise MasterBuildError(f"Explicit source DB(s) not found: {missing}")

    if not sources:
        raise MasterBuildError(f"No active supplier DBs found under {artifacts_dir}")

    out_resolved.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = out_resolved.with_name(f"{out_resolved.name}.tmp")
    tmp_manifest = manifest_resolved.with_name(f"{manifest_resolved.name}.tmp")

    try:
        _create_empty_schema(tmp_db)
        source_infos, aliases_updated, alias_examples = _copy_rows_validated(
            sources, tmp_db, apply_aliases=apply_aliases
        )
        stats = _inspect_master_db(tmp_db)

        expected_sups = sum(s.suppliers for s in source_infos)
        expected_offs = sum(s.offers for s in source_infos)
        expected_pend = sum(s.pending for s in source_infos)
        expected_disc = sum(s.discarded for s in source_infos)
        if (
            stats["suppliers"] != expected_sups
            or stats["offers"] != expected_offs
            or stats["pending"] != expected_pend
            or stats["discarded"] != expected_disc
        ):
            raise MasterBuildError(
                f"Row count parity mismatch: got={stats} vs expected=("
                f"suppliers={expected_sups}, offers={expected_offs}, pending={expected_pend}, discarded={expected_disc})"
            )

        master_sha = _sha256_file(tmp_db)
        built_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        report = MasterBuildReport(
            out_db=str(out_resolved),
            manifest_path=str(manifest_resolved),
            built_at=built_at,
            source_count=len(source_infos),
            categories=stats["categories"],
            suppliers=stats["suppliers"],
            source_category_mappings=stats["source_category_mappings"],
            offers=stats["offers"],
            offer_price_history=stats["offer_price_history"],
            quarantine_total=stats["quarantine_total"],
            pending=stats["pending"],
            discarded=stats["discarded"],
            distinct_brands=stats["distinct_brands"],
            aliases_updated=aliases_updated,
            alias_examples=alias_examples,
            brand_slug_conflicts=stats["brand_slug_conflicts"],
            fk_errors=stats["fk_errors"],
            integrity_check=stats["integrity_check"],
            master_sha256=master_sha,
            sources=[asdict(s) for s in source_infos],
        )

        # Atomic swap: replace master.db first, then manifest.
        os.replace(tmp_db, out_resolved)
        tmp_manifest.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_manifest, manifest_resolved)
        return report
    except Exception:
        if tmp_db.exists():
            tmp_db.unlink()
        if tmp_manifest.exists():
            tmp_manifest.unlink()
        raise


def check_master_staleness(
    *,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    out_db: Path = DEFAULT_MASTER_DB,
    manifest_path: Path | None = None,
    source_dbs: list[Path] | None = None,
) -> dict[str, Any]:
    """Compare current active supplier DBs against master_manifest.json (detects new/changed/removed DBs)."""
    out_resolved = out_db.expanduser().resolve()
    manifest_resolved = (
        manifest_path.expanduser().resolve()
        if manifest_path is not None
        else out_resolved.parent / DEFAULT_MANIFEST_NAME
    )
    if not out_resolved.is_file():
        return {"stale": True, "reason": "master_db_missing", "added": [], "removed": [], "changed": []}
    if not manifest_resolved.is_file():
        return {"stale": True, "reason": "manifest_missing", "added": [], "removed": [], "changed": []}

    manifest = json.loads(manifest_resolved.read_text(encoding="utf-8"))
    old_map = {str(Path(s["path"]).resolve()): str(s["sha256"]) for s in manifest.get("sources", [])}
    current_sources = (
        discover_supplier_dbs(artifacts_dir.expanduser().resolve(), exclude_paths={out_resolved})
        if source_dbs is None
        else [p.expanduser().resolve() for p in source_dbs]
    )
    new_map = {str(p): _sha256_file(p) for p in current_sources}

    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))
    changed = sorted(p for p in (set(new_map) & set(old_map)) if new_map[p] != old_map[p])
    master_tampered = _sha256_file(out_resolved) != str(manifest.get("master_sha256") or "")
    stale = bool(added or removed or changed or master_tampered)
    return {
        "stale": stale,
        "reason": (
            "master_sha256_mismatch"
            if master_tampered
            else ("sources_changed" if (added or removed or changed) else "up_to_date")
        ),
        "added": added,
        "removed": removed,
        "changed": changed,
        "master_tampered": master_tampered,
        "source_count": len(new_map),
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Merge all active supplier SQLite DBs into one serving master.db (auto-discovers new suppliers)."
    )
    p.add_argument("--artifacts-dir", default=str(DEFAULT_ARTIFACTS_DIR), help="Root directory to scan for active *.db files.")
    p.add_argument("--out", default=str(DEFAULT_MASTER_DB), help="Output master SQLite DB path.")
    p.add_argument("--manifest", default=None, help="Output manifest JSON path (default: <out_dir>/master_manifest.json).")
    p.add_argument("--source-dbs", nargs="*", default=None, help="Optional explicit list of source DB paths.")
    p.add_argument("--no-aliases", action="store_true", help="Do not apply BRAND_CANONICAL_ALIASES during merge.")
    p.add_argument("--verify-only", action="store_true", help="Validate existing master.db integrity without rebuilding.")
    p.add_argument("--check-stale", action="store_true", help="Exit 2 if master.db is missing or out of sync with active source DBs.")
    p.add_argument("--json", action="store_true", help="Emit JSON output.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    artifacts_dir = Path(args.artifacts_dir)
    out_db = Path(args.out)
    manifest_path = Path(args.manifest) if args.manifest else None
    source_dbs = [Path(p) for p in args.source_dbs] if args.source_dbs else None

    if args.check_stale:
        status = check_master_staleness(
            artifacts_dir=artifacts_dir,
            out_db=out_db,
            manifest_path=manifest_path,
            source_dbs=source_dbs,
        )
        if args.json:
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            state = "STALE" if status["stale"] else "UP_TO_DATE"
            print(
                f"MASTER: {state} | reason={status['reason']} | added={len(status['added'])} "
                f"removed={len(status['removed'])} changed={len(status['changed'])}"
            )
        return 2 if status["stale"] else 0

    if args.verify_only:
        try:
            stats = _inspect_master_db(out_db.expanduser().resolve())
        except Exception as exc:
            print(f"ERROR: {exc}")
            return 1
        if args.json:
            print(json.dumps(stats, ensure_ascii=False, indent=2))
        else:
            print(
                f"MASTER: OK | offers={stats['offers']} pending={stats['pending']} "
                f"discarded={stats['discarded']} suppliers={stats['suppliers']} "
                f"brands={stats['distinct_brands']} fk_errors={stats['fk_errors']} integrity={stats['integrity_check']}"
            )
        return 0

    try:
        report = build_master_db(
            artifacts_dir=artifacts_dir,
            out_db=out_db,
            manifest_path=manifest_path,
            source_dbs=source_dbs,
            apply_aliases=not args.no_aliases,
        )
    except MasterBuildError as exc:
        print(f"ERROR: {exc}")
        return 1

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print(
            f"MASTER: BUILT | sources={report.source_count} suppliers={report.suppliers} "
            f"offers={report.offers} pending={report.pending} discarded={report.discarded} "
            f"brands={report.distinct_brands} aliases_updated={report.aliases_updated} "
            f"fk_errors={report.fk_errors} integrity={report.integrity_check} "
            f"out={report.out_db}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
