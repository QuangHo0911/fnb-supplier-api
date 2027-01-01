from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import sys
from typing import Any

import httpx

from ..adapters.raucuqua24h_adapter import RauCuQua24hAdapter, is_raucuqua24h_non_fnb
from ..config import get_settings
from ..connectors.raucuqua24h_client import SUPPORTED_REGIONS, RauCuQua24hAPIError, RauCuQua24hClient
from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..services import ingest_batch
from ._scope_guard import record_non_fnb_discards, split_non_fnb_payloads


def _ingest_via_db(db_url: str, items: list[dict[str, Any]], batch_size: int, discards: list[dict[str, Any]] | None = None) -> tuple[int, int, int, int, Counter[str]]:
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    acc = upd = stale = qrn = 0
    reasons: Counter[str] = Counter()
    try:
        with create_session_factory(engine)() as session:
            seed_starter_categories(session)
            for i in range(0, len(items), batch_size):
                res = ingest_batch(session, items[i : i + batch_size])
                acc += res.accepted_count
                upd += res.updated_count
                stale += res.ignored_stale_count
                qrn += res.quarantined_count
                for r in res.results:
                    if r.outcome == "quarantined" and r.reason_code:
                        reasons[r.reason_code] += 1
            if discards:
                record_non_fnb_discards(session, discards)
    finally:
        engine.dispose()
    return acc, upd, stale, qrn, reasons


def _ingest_via_http(api_url: str, items: list[dict[str, Any]], batch_size: int) -> tuple[int, int, int, int, Counter[str]]:
    endpoint = api_url.rstrip("/") + "/v1/ingest/offers"
    acc = upd = stale = qrn = 0
    reasons: Counter[str] = Counter()
    with httpx.Client(timeout=120.0) as client:
        for i in range(0, len(items), batch_size):
            resp = client.post(endpoint, json={"items": items[i : i + batch_size]})
            if resp.status_code != 200:
                raise RuntimeError(f"Ingest API HTTP {resp.status_code}: {resp.text[:300]}")
            res = resp.json()
            acc += int(res["accepted_count"])
            upd += int(res["updated_count"])
            stale += int(res["ignored_stale_count"])
            qrn += int(res["quarantined_count"])
            for r in res.get("results", []):
                if r.get("outcome") == "quarantined" and r.get("reason_code"):
                    reasons[r["reason_code"]] += 1
    return acc, upd, stale, qrn, reasons


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fnb-refresh-raucuqua24h", description="Sync public catalog from raucuqua24h.com (HCM).")
    p.add_argument("--regions", default="HCM")
    p.add_argument("--db-url", default=None)
    p.add_argument("--api-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--delay-sec", type=float, default=0.4)
    p.add_argument("--batch-size", type=int, default=250)
    p.add_argument("--raw-out", default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.batch_size < 1 or args.batch_size > 1000:
        print("ERROR: --batch-size must be between 1 and 1000.", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit < 1:
        print("ERROR: --limit must be >= 1.", file=sys.stderr)
        return 2
    if args.delay_sec < 0:
        print("ERROR: --delay-sec must be >= 0.", file=sys.stderr)
        return 2
    if args.api_url and args.dry_run:
        print("ERROR: --dry-run cannot be combined with --api-url.", file=sys.stderr)
        return 2

    regions = [r.strip().upper() for r in args.regions.split(",") if r.strip()]
    fetched_at = datetime.now(UTC)
    catalog_items: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []

    try:
        with RauCuQua24hClient(delay_sec=args.delay_sec) as client:
            for rc in regions:
                if rc not in SUPPORTED_REGIONS:
                    print(f"[raucuqua24h] region={rc}: UNSUPPORTED (0 products)", flush=True)
                    continue
                total, catalog_items = client.fetch_region_products(rc, limit=args.limit)
                adapter = RauCuQua24hAdapter(fetched_at=fetched_at)
                for row in catalog_items:
                    payloads.extend(adapter.expand_product(row))
                print(
                    f"[raucuqua24h] region={rc}: parents={len(catalog_items)} / totalProducts={total} expanded={len(payloads)}",
                    flush=True,
                )
    except RauCuQua24hAPIError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.raw_out:
        out = Path(args.raw_out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"fetched_at": fetched_at.isoformat().replace("+00:00", "Z"), "items": catalog_items}, ensure_ascii=False), encoding="utf-8")

    if not payloads:
        return 0

    keep_tmp, guard_discards = split_non_fnb_payloads(payloads)
    non_fnb_skus: set[str] = set()
    for row in catalog_items:
        p_name = str(row.get("name") or row.get("title") or "")
        p_cat = row.get("product_type")
        if is_raucuqua24h_non_fnb(p_name, p_cat, summary=row.get("summary"), content=row.get("content") or row.get("body_html")):
            for v in row.get("variants") or [{"id": row["id"]}]:
                non_fnb_skus.add(f"RCQ-{v['id']}")
    keep_payloads: list[dict[str, Any]] = []
    discard_payloads: list[dict[str, Any]] = list(guard_discards)
    for pl in keep_tmp:
        if pl["source"]["source_sku"] in non_fnb_skus or is_raucuqua24h_non_fnb(pl["product_name"], pl["source"].get("raw_category")):
            discard_payloads.append(pl)
        else:
            keep_payloads.append(pl)

    try:
        if args.dry_run:
            acc, upd, stale, qrn, reasons = _ingest_via_db("sqlite:///:memory:", keep_payloads, args.batch_size, discard_payloads)
            mode = "dry-run (in-memory sqlite)"
        elif args.api_url:
            acc, upd, stale, qrn, reasons = _ingest_via_http(args.api_url, keep_payloads, args.batch_size)
            mode = f"http ({args.api_url})"
        else:
            db_url = args.db_url or get_settings().database_url
            acc, upd, stale, qrn, reasons = _ingest_via_db(db_url, keep_payloads, args.batch_size, discard_payloads)
            mode = f"db ({db_url})"
    except Exception as exc:
        print(f"ERROR: ingest failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"[raucuqua24h] DONE mode={mode} total={len(payloads)} accepted={acc} updated={upd} "
        f"ignored_stale={stale} quarantined={qrn} discarded={len(discard_payloads)} reasons={dict(reasons)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
