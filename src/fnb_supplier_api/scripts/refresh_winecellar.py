from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

import httpx

from ..adapters.winecellar_adapter import WinecellarAdapter
from ..connectors.obscura_fallback import DEFAULT_OBSCURA_CDP_URL, ObscuraFetcher
from ..connectors.winecellar_client import WinecellarAPIError, WinecellarClient, normalize_region_code
from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..services import ingest_batch
from ._scope_guard import record_non_fnb_discards, split_non_fnb_payloads


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh public catalog from https://winecellar.vn (HAN, HCM, DAD).")
    p.add_argument("--regions", default="HAN,HCM,DAD", help="Comma-separated regions (HAN,HCM,DAD).")
    p.add_argument("--db-url", default="sqlite:///./winecellar_preview.db", help="Target SQLAlchemy DB URL.")
    p.add_argument("--api-url", default=None, help="Optional running API base URL (POST /v1/ingest/offers).")
    p.add_argument("--dry-run", action="store_true", help="Ingest into in-memory SQLite without modifying target DB.")
    p.add_argument("--limit", type=int, default=None, help="Max products to fetch per run (>= 1).")
    p.add_argument("--delay-sec", type=float, default=0.55, help="Minimum delay between HTTP requests (>= 0).")
    p.add_argument("--raw-out", default=None, help="Optional path to save raw JSON snapshot.")
    p.add_argument("--use-obscura", action="store_true", help="Fetch pages directly via Obscura CDP.")
    p.add_argument(
        "--obscura-cdp-url",
        default=DEFAULT_OBSCURA_CDP_URL,
        help="Obscura CDP endpoint URL (default: OBSCURA_CDP_URL or http://127.0.0.1:9222).",
    )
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

    raw_regions = [r.strip() for r in args.regions.split(",") if r.strip()]
    if not raw_regions:
        print("ERROR: --regions must not be empty.")
        return 2
    try:
        regions = list(dict.fromkeys(normalize_region_code(r) for r in raw_regions))
    except WinecellarAPIError as exc:
        print(f"ERROR: {exc}")
        return 2

    fetched_at = datetime.now(UTC)
    obscura_fetcher = ObscuraFetcher(cdp_url=args.obscura_cdp_url) if args.use_obscura else None
    try:
        with WinecellarClient(
            delay_sec=args.delay_sec,
            obscura_fetcher=obscura_fetcher,
            use_obscura=args.use_obscura,
        ) as client:
            total, items = client.fetch_all_products(limit=args.limit)
            print(f"[winecellar] fetched={len(items)} / totalResults={total} for regions={regions}")
    except WinecellarAPIError as exc:
        print(f"ERROR: {exc}")
        return 1

    if args.raw_out:
        out_path = Path(args.raw_out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(
                {
                    "source": "https://winecellar.vn",
                    "fetched_at": fetched_at.isoformat().replace("+00:00", "Z"),
                    "total_products": len(items),
                    "items": items,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    raw_payloads: list[dict[str, Any]] = []
    for region in regions:
        adapter = WinecellarAdapter(region=region, fetched_at=fetched_at)
        raw_payloads.extend(adapter.to_raw_payload(row) for row in items)
    keep_payloads, discard_payloads = split_non_fnb_payloads(raw_payloads)
    total_cnt = len(keep_payloads) + len(discard_payloads)

    if args.api_url and not args.dry_run:
        resp = httpx.post(
            f"{args.api_url.rstrip('/')}/v1/ingest/offers",
            json={"items": keep_payloads},
            timeout=180.0,
        )
        resp.raise_for_status()
        body = resp.json()
        print(f"[winecellar] DONE mode=api ({args.api_url}) total={total_cnt} discarded={len(discard_payloads)} summary={body}")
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
            f"[winecellar] DONE mode={mode} total={total_cnt} accepted={res.accepted_count} "
            f"updated={res.updated_count} ignored_stale={res.ignored_stale_count} "
            f"quarantined={res.quarantined_count} discarded={len(discard_payloads)} reasons={dict(reasons)}"
        )
    engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
