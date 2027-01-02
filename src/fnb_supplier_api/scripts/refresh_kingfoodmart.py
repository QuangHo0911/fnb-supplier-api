from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import sys
from typing import Any

import httpx

from ..adapters.kingfoodmart_adapter import KingFoodMartAdapter
from ..config import get_settings
from ..connectors.kingfoodmart_client import SUPPORTED_REGIONS, KingFoodMartAPIError, KingFoodMartClient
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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fnb-refresh-kingfoodmart", description="Sync produce catalog from kingfoodmart.com (HCM).")
    p.add_argument("--regions", default="HCM")
    p.add_argument("--db-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--delay-sec", type=float, default=0.25)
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

    regions = [r.strip().upper() for r in args.regions.split(",") if r.strip()]
    fetched_at = datetime.now(UTC)
    items: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []
    try:
        with KingFoodMartClient(delay_sec=args.delay_sec) as client:
            for rc in regions:
                if rc not in SUPPORTED_REGIONS:
                    continue
                total, items = client.fetch_region_products(rc, limit=args.limit)
                adapter = KingFoodMartAdapter(fetched_at=fetched_at)
                for row in items:
                    payloads.extend(adapter.expand_product(row))
                print(f"[kingfoodmart] region={rc}: items={len(items)} total={total}", flush=True)
    except (KingFoodMartAPIError, httpx.HTTPError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.raw_out:
        out = Path(args.raw_out).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"fetched_at": fetched_at.isoformat().replace("+00:00", "Z"), "items": items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    if not payloads:
        return 0
    keep_raw, disc = split_non_fnb_payloads(payloads)
    keep: list[dict[str, Any]] = []
    for p in keep_raw:
        nm = str(p.get("product_name") or "").lower()
        if any(k in nm for k in ("cúc nhuộm", "cúc nhánh dalat hasfarm", "kiết tường dalat hasfarm")):
            disc.append(p)
        else:
            keep.append(p)
    db_url = "sqlite:///:memory:" if args.dry_run else (args.db_url or get_settings().database_url)
    acc, upd, stale, qrn, reasons = _ingest_via_db(db_url, keep, args.batch_size, disc)
    print(f"[kingfoodmart] DONE total={len(payloads)} accepted={acc} updated={upd} stale={stale} qrn={qrn} disc={len(disc)} reasons={dict(reasons)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
