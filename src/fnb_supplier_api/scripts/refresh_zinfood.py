from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

import httpx

from ..adapters.zinfood_adapter import ZinfoodAdapter
from ..connectors.zinfood_client import SUPPORTED_REGIONS, ZinfoodAPIError, ZinfoodClient
from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..services import ingest_batch
from ._scope_guard import record_non_fnb_discards, split_non_fnb_payloads


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh public catalog from https://zinfood.com (HCM, HAN, DAD).")
    p.add_argument("--regions", default="HCM,HAN,DAD", help="Comma-separated regions (HCM, HAN/HN, DAD).")
    p.add_argument("--db-url", default="sqlite:///./zinfood_preview.db", help="Target SQLAlchemy DB URL.")
    p.add_argument("--api-url", default=None, help="Optional running API base URL (POST /v1/ingest/offers).")
    p.add_argument("--dry-run", action="store_true", help="Ingest into in-memory SQLite without modifying target DB.")
    p.add_argument("--limit", type=int, default=None, help="Max products to fetch (>= 1).")
    p.add_argument("--delay-sec", type=float, default=0.5, help="Minimum delay between HTTP requests (>= 0).")
    p.add_argument("--raw-out", default=None, help="Optional path to save raw JSON snapshot.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.limit is not None and args.limit < 1:
        print("ERROR: --limit must be >= 1.")
        return 2
    if args.delay_sec < 0:
        print("ERROR: --delay-sec must be >= 0.")
        return 2
    if args.api_url and args.dry_run:
        print("ERROR: --dry-run cannot be combined with --api-url.")
        return 2

    regions = ["HAN" if r.strip().upper() == "HN" else r.strip().upper() for r in args.regions.split(",") if r.strip()]
    if not regions:
        print("ERROR: --regions must not be empty.")
        return 2

    fetched_at = datetime.now(UTC)
    catalog_items: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []
    try:
        with ZinfoodClient(delay_sec=args.delay_sec) as client:
            total, catalog_items = client.fetch_catalog(limit=args.limit)
            for region in regions:
                if region not in SUPPORTED_REGIONS:
                    print(f"[zinfood] region={region}: UNSUPPORTED (0 products)")
                    continue
                print(f"[zinfood] region={region}: fetched={len(catalog_items)} / totalResults={total}")
                adapter = ZinfoodAdapter(region_code=region, fetched_at=fetched_at)
                for row in catalog_items:
                    payloads.extend(adapter.to_raw_payloads_for_product(row))
    except ZinfoodAPIError as exc:
        print(f"ERROR: {exc}")
        return 1

    if args.raw_out:
        out_path = Path(args.raw_out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(
                {
                    "source": "https://zinfood.com",
                    "fetched_at": fetched_at.isoformat().replace("+00:00", "Z"),
                    "regions": regions,
                    "total_products": len(catalog_items),
                    "total_variants": sum(len(x.get("variants") or []) for x in catalog_items),
                    "items": catalog_items,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    keep_payloads, discard_payloads = split_non_fnb_payloads(payloads)

    if args.api_url and not args.dry_run:
        resp = httpx.post(
            f"{args.api_url.rstrip('/')}/v1/ingest/offers",
            json={"items": keep_payloads},
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        print(f"[zinfood] DONE mode=api ({args.api_url}) total={len(payloads)} discarded={len(discard_payloads)} summary={body}")
        return 0

    db_url = "sqlite:///:memory:" if args.dry_run else args.db_url
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    with create_session_factory(engine)() as session:
        seed_starter_categories(session)
        res = ingest_batch(session, keep_payloads)
        record_non_fnb_discards(session, discard_payloads)
        reasons = Counter(r.reason_code for r in res.results if r.reason_code)
        mode = "dry-run (in-memory sqlite)" if args.dry_run else f"db ({db_url})"
        print(
            f"[zinfood] DONE mode={mode} total={len(payloads)} accepted={res.accepted_count} "
            f"updated={res.updated_count} ignored_stale={res.ignored_stale_count} "
            f"quarantined={res.quarantined_count} discarded={len(discard_payloads)} reasons={dict(reasons)}"
        )
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
