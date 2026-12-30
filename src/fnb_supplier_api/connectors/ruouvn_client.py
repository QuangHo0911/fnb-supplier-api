from __future__ import annotations

import time
from typing import Any

import httpx

BASE_URL = "https://ruouvn.com"
STORE_API_URL = f"{BASE_URL}/wp-json/wc/store/v1/products"
REGION_CODES = ("HAN", "HCM", "DAD")


class RuouvnAPIError(RuntimeError):
    """Raised when ruouvn.com public Store API fails or returns malformed data."""


def normalize_region_code(region: str) -> str:
    code = region.strip().upper()
    if code == "HN":
        code = "HAN"
    if code not in REGION_CODES:
        raise RuouvnAPIError(f"Unsupported region code for ruouvn: {region!r} (allowed: {REGION_CODES})")
    return code


class RuouvnClient:
    """Public WooCommerce Store API client for https://ruouvn.com (respects robots.txt)."""

    def __init__(
        self,
        *,
        delay_sec: float = 0.55,
        timeout: float = 30.0,
        per_page: int = 100,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if delay_sec < 0:
            raise ValueError("delay_sec must be >= 0")
        self.delay_sec = delay_sec
        self.per_page = max(1, min(per_page, 100))
        self.max_retries = max(1, max_retries)
        self._last_req = 0.0
        self._client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
            headers={
                "User-Agent": "fnb-supplier-api-bot/0.1 (public-catalog-audit)",
                "Accept": "application/json",
            },
        )

    def __enter__(self) -> RuouvnClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_req
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)

    def _get_json(self, params: dict[str, Any]) -> tuple[list[dict[str, Any]], httpx.Headers]:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self._client.get(STORE_API_URL, params=params)
                self._last_req = time.monotonic()
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(1.0 * attempt)
                    continue
                raise RuouvnAPIError(f"Network error calling ruouvn Store API: {exc}") from exc
            if resp.status_code != 200:
                if resp.status_code in (429, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(1.5 * attempt)
                    continue
                raise RuouvnAPIError(f"ruouvn Store API returned HTTP {resp.status_code} for params={params}")
            try:
                data = resp.json()
            except ValueError as exc:
                raise RuouvnAPIError(f"Malformed JSON from ruouvn Store API: {exc}") from exc
            if not isinstance(data, list):
                raise RuouvnAPIError(f"Expected JSON list from ruouvn Store API, got {type(data).__name__}")
            return data, resp.headers
        raise RuouvnAPIError(f"ruouvn Store API failed after retries: {last_exc}")

    def fetch_all_products(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if limit is not None and limit < 1:
            raise ValueError("limit must be >= 1")
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        total_expected: int | None = None
        total_pages: int | None = None
        page_size = min(self.per_page, limit) if limit is not None else self.per_page
        while True:
            batch, headers = self._get_json({"per_page": page_size, "page": page})
            if total_expected is None:
                raw_tot = headers.get("X-WP-Total") or headers.get("x-wp-total")
                raw_pages = headers.get("X-WP-TotalPages") or headers.get("x-wp-totalpages")
                if raw_tot is None or not str(raw_tot).strip().isdigit():
                    raise RuouvnAPIError(f"Missing/invalid X-WP-Total header: {raw_tot!r}")
                total_expected = int(raw_tot)
                total_pages = int(raw_pages) if raw_pages and str(raw_pages).strip().isdigit() else None
            if not batch:
                break
            for row in batch:
                rid = row.get("id")
                if isinstance(rid, int) and rid in seen_ids:
                    continue
                if isinstance(rid, int):
                    seen_ids.add(rid)
                items.append(row)
                if limit is not None and len(items) >= limit:
                    return total_expected, items[:limit]
            if total_pages is not None and page >= total_pages:
                break
            if len(batch) < page_size:
                break
            page += 1
        if limit is None and total_expected is not None and len(items) < total_expected:
            raise RuouvnAPIError(f"Incomplete fetch from ruouvn: got {len(items)} / {total_expected}")
        return total_expected or len(items), items

    def fetch_region_products(self, region: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        normalize_region_code(region)
        return self.fetch_all_products(limit=limit)
