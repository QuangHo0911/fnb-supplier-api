from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
from pathlib import Path
import sys
from typing import Any

import httpx

from ..adapters.kamereo_adapter import KamereoAdapter
from ..config import get_settings
from ..connectors.kamereo_client import KamereoAPIError, KamereoClient, SUPPORTED_REGIONS
from ..db import Base, create_db_engine, create_session_factory, seed_starter_categories
from ..services import ingest_batch
from ._scope_guard import record_non_fnb_discards, split_non_fnb_payloads


def _ingest_via_db(
    db_url: str,
    items: list[dict[str, Any]],
    batch_size: int,
    discards: list[dict[str, Any]] | None = None,
) -> tuple[int, int, int, int, Counter[str]]:
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)
    acc = upd = stale = qrn = 0
    reasons: Counter[str] = Counter()
    try:
        with session_factory() as session:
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
    parser = argparse.ArgumentParser(
        prog="fnb-refresh-kamereo",
        description="Tải lại và cập nhật dữ liệu công khai từ kamereo.vn vào fnb-supplier-api (kèm X-CustomHeader: HCM|HN).",
    )
    parser.add_argument("--regions", default="HCM,HN", help="Danh sách vùng cách nhau dấu phẩy (mặc định: HCM,HN).")
    parser.add_argument("--db-url", default=None, help="SQLAlchemy DATABASE_URL (mặc định lấy env/config).")
    parser.add_argument("--api-url", default=None, help="Tùy chọn: đẩy qua HTTP API thay vì ghi DB trực tiếp.")
    parser.add_argument("--dry-run", action="store_true", help="Chạy kiểm định in-memory SQLite, không ghi DB thật.")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số SP mỗi vùng (dùng để smoke test).")
    parser.add_argument("--delay-sec", type=float, default=0.5, help="Thời gian nghỉ giữa các request (giây).")
    parser.add_argument("--batch-size", type=int, default=250, help="Kích thước lô nạp (1..1000).")
    parser.add_argument("--skip-details", action="store_true", help="Bỏ qua batch product() (sẽ thiếu brand!).")
    parser.add_argument("--raw-out", default=None, help="Đường dẫn lưu raw snapshot JSON (nên đặt ngoài Git).")
    return parser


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

    requested_regions = [r.strip().upper() for r in args.regions.split(",") if r.strip()]
    fetched_at = datetime.now(UTC)

    regions_data: dict[str, dict[str, Any]] = {}
    targets: list[tuple[str, str]] = []
    seen_ids: set[str] = set()

    try:
        with KamereoClient(delay_sec=args.delay_sec) as client:
            sitemap_urls = client.fetch_sitemap_sku_urls()
            print(f"[kamereo] sitemap_vi_skus={len(sitemap_urls)}", flush=True)

            for rc in requested_regions:
                if rc not in SUPPORTED_REGIONS:
                    print(f"[kamereo] region={rc}: UNSUPPORTED (0 products)", flush=True)
                    continue
                total_results, items = client.fetch_region_products(rc, limit=args.limit)
                print(f"[kamereo] region={rc}: fetched={len(items)} / totalResults={total_results}", flush=True)
                regions_data[rc] = {"totalResults": total_results, "items": items}
                for it in items:
                    pid = it["id"]
                    if pid not in seen_ids:
                        seen_ids.add(pid)
                        targets.append((pid, rc))

            details: dict[str, dict[str, Any]] = {}
            if not args.skip_details and targets:
                details = client.fetch_product_details(targets)
                print(f"[kamereo] details_enriched={len(details)}/{len(targets)}", flush=True)
    except KamereoAPIError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.raw_out:
        raw_path = Path(args.raw_out).expanduser()
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(
            json.dumps(
                {
                    "fetched_at": fetched_at.isoformat().replace("+00:00", "Z"),
                    "regions": regions_data,
                    "details": details,
                    "sitemap_count": len(sitemap_urls),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"[kamereo] raw_snapshot_saved={raw_path}", flush=True)

    payloads: list[dict[str, Any]] = []
    for rc, rdata in regions_data.items():
        adapter = KamereoAdapter(region_code=rc, sitemap_urls=sitemap_urls, fetched_at=fetched_at)
        for it in rdata["items"]:
            payloads.append(adapter.to_raw_payload(it, detail=details.get(it["id"])))

    if not payloads:
        print("[kamereo] no items fetched; nothing to ingest.", flush=True)
        return 0

    keep_payloads, discard_payloads = split_non_fnb_payloads(payloads)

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
        f"[kamereo] DONE mode={mode} total={len(payloads)} accepted={acc} updated={upd} "
        f"ignored_stale={stale} quarantined={qrn} discarded={len(discard_payloads)} reasons={dict(reasons)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
