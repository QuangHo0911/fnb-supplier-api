from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

import httpx

from ..adapters.cloudmart_adapter import CloudMartAdapter
from ..connectors.cloudmart_client import CloudMartClient
from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..services import ingest_batch
from ._scope_guard import record_non_fnb_discards, split_non_fnb_payloads


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh public catalog from https://cloudmart.vn (Đà Nẵng & TP.HCM).")
    p.add_argument("--regions", default="DAD,HCM", help="Comma-separated regions (DAD, HCM supported; HAN=0).")
    p.add_argument("--db-url", default="sqlite:///./cloudmart_preview.db", help="Target SQLAlchemy DB URL.")
    p.add_argument("--api-url", default=None, help="Optional running API base URL (POST /v1/ingest/offers).")
    p.add_argument("--dry-run", action="store_true", help="Ingest into in-memory SQLite without modifying target DB.")
    p.add_argument("--limit", type=int, default=None, help="Max products to fetch per catalog (>= 1).")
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

    regions = [r.strip().upper() for r in args.regions.split(",") if r.strip()]
    if not regions:
        print("ERROR: --regions must not be empty.")
        return 2

    fetched_at = datetime.now(UTC)
    supported_regions = [r for r in regions if r in ("DAD", "HCM")]
    unsupported_regions = [r for r in regions if r not in ("DAD", "HCM")]

    cats: dict[int, dict[str, Any]] = {}
    catalog_items: list[dict[str, Any]] = []
    catalog_total = 0
    with CloudMartClient(delay_sec=args.delay_sec) as client:
        for r in unsupported_regions:
            tot, _ = client.fetch_region_products(r, limit=args.limit)
            print(f"[cloudmart] region={r}: fetched=0 / totalResults={tot}")
        if supported_regions:
            cats = client.fetch_categories()
            # Fetch unified catalog once (avoid hammering cloudmart.vn twice for identical catalog!).
            catalog_total, catalog_items = client.fetch_catalog(limit=args.limit)
            for r in supported_regions:
                print(f"[cloudmart] region={r}: fetched={len(catalog_items)} / totalResults={catalog_total}")

    if args.raw_out:
        out_path = Path(args.raw_out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(
                {
                    "source": "https://cloudmart.vn",
                    "fetched_at": fetched_at.isoformat().replace("+00:00", "Z"),
                    "regions": supported_regions,
                    "total": len(catalog_items),
                    "expected_total": catalog_total,
                    "categories": list(cats.values()),
                    "items": catalog_items,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    payloads: list[dict[str, Any]] = []
    for r in supported_regions:
        adapter = CloudMartAdapter(region_code=r, cat_by_id=cats, fetched_at=fetched_at)
        payloads.extend(adapter.to_raw_payload(row) for row in catalog_items)

    keep_payloads, discard_payloads = split_non_fnb_payloads(payloads)

    if args.api_url and not args.dry_run:
        resp = httpx.post(
            f"{args.api_url.rstrip('/')}/v1/ingest/offers",
            json={"items": keep_payloads},
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        print(f"[cloudmart] DONE mode=api ({args.api_url}) total={len(payloads)} discarded={len(discard_payloads)} summary={body}")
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
            f"[cloudmart] DONE mode={mode} total={len(payloads)} accepted={res.accepted_count} "
            f"updated={res.updated_count} ignored_stale={res.ignored_stale_count} "
            f"quarantined={res.quarantined_count} discarded={len(discard_payloads)} reasons={dict(reasons)}"
        )
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
