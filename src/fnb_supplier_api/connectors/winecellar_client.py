from __future__ import annotations

import time
from typing import Any

import httpx

from .obscura_fallback import ObscuraFallbackError, ObscuraFetcher, should_trigger_obscura_fallback

DEFAULT_BASE_URL = "https://winecellar.vn"
DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; FnBSupplierBot/1.0)"


class WinecellarAPIError(RuntimeError):
    """Raised when the public WooCommerce Store API at winecellar.vn fails or returns invalid data."""


def normalize_region_code(region: str) -> str:
    code = (region or "").strip().upper()
    if code in ("HN", "HAN", "HANOI"):
        return "HAN"
    if code in ("HCM", "HCMC", "SG", "SGN"):
        return "HCM"
    if code in ("DN", "DAD", "DANANG"):
        return "DAD"
    raise WinecellarAPIError(f"Unsupported region code for winecellar: {region!r} (expected HAN, HCM, DAD)")


class WinecellarClient:
    """Polite client for the public WooCommerce Store API at https://winecellar.vn (HAN, HCM, DAD)."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        delay_sec: float = 0.55,
        timeout_sec: float = 30.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
        obscura_fetcher: ObscuraFetcher | None = None,
        use_obscura: bool = False,
    ) -> None:
        if delay_sec < 0:
            raise ValueError("delay_sec must be >= 0")
        self.base_url = base_url.rstrip("/")
        self.delay_sec = delay_sec
        self.max_retries = max_retries
        self.obscura_fetcher = obscura_fetcher
        self.use_obscura = use_obscura
        self._last_request_at = 0.0
        self._client = httpx.Client(
            timeout=timeout_sec,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> WinecellarClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)

    def _parse_page_response(
        self,
        url: str,
        page: int,
        data: Any,
        headers: dict[str, str] | httpx.Headers,
    ) -> tuple[int, int, list[dict[str, Any]]]:
        if not isinstance(data, list):
            raise WinecellarAPIError(f"Unexpected payload shape from {url}?page={page}")
        raw_tot = headers.get("X-WP-Total") or headers.get("x-wp-total")
        raw_tp = headers.get("X-WP-TotalPages") or headers.get("x-wp-totalpages")
        if raw_tot is None:
            raise WinecellarAPIError(f"Missing X-WP-Total header from {url}?page={page}")
        return int(raw_tot), int(raw_tp or 1), data

    def _fetch_page_via_obscura(self, url: str, page: int, per_page: int) -> tuple[int, int, list[dict[str, Any]]]:
        if self.obscura_fetcher is None:
            raise WinecellarAPIError("obscura_fetcher is not configured")
        try:
            fb_resp = self.obscura_fetcher.fetch(url, params={"per_page": per_page, "page": page})
        except ObscuraFallbackError as exc:
            raise WinecellarAPIError(f"Obscura fallback failed for {url}?page={page}: {exc}") from exc
        if fb_resp.status_code != 200:
            raise WinecellarAPIError(f"HTTP {fb_resp.status_code} via Obscura fetching {url}?page={page}")
        try:
            data = fb_resp.json()
        except ObscuraFallbackError as exc:
            raise WinecellarAPIError(f"Invalid JSON via Obscura from {url}?page={page}: {exc}") from exc
        return self._parse_page_response(url, page, data, fb_resp.headers)

    def _get_page(self, page: int, per_page: int = 100) -> tuple[int, int, list[dict[str, Any]]]:
        url = f"{self.base_url}/wp-json/wc/store/v1/products"
        if self.use_obscura:
            self._throttle()
            result = self._fetch_page_via_obscura(url, page, per_page)
            self._last_request_at = time.monotonic()
            return result
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self._client.get(url, params={"per_page": per_page, "page": page})
                self._last_request_at = time.monotonic()
            except httpx.HTTPError as exc:
                last_err = exc
                time.sleep(min(2.0 * attempt, 5.0))
                continue
            content_type = resp.headers.get("content-type", "")
            if self.obscura_fetcher is not None and should_trigger_obscura_fallback(resp.status_code, content_type):
                return self._fetch_page_via_obscura(url, page, per_page)
            if resp.status_code != 200:
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(min(2.0 * attempt, 5.0))
                    continue
                raise WinecellarAPIError(f"HTTP {resp.status_code} fetching {url}?page={page}")
            try:
                data = resp.json()
            except ValueError as exc:
                raise WinecellarAPIError(f"Invalid JSON from {url}?page={page}: {exc}") from exc
            return self._parse_page_response(url, page, data, resp.headers)
        raise WinecellarAPIError(f"Failed fetching {url}?page={page}: {last_err}")

    def fetch_all_products(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        per_page = min(100, limit) if limit else 100
        page = 1
        total_expected = 0
        total_pages = 1
        while page <= total_pages:
            tot, tp, batch = self._get_page(page, per_page=per_page)
            if page == 1:
                total_expected = tot
                total_pages = tp
            if not batch:
                break
            for prod in batch:
                pid = int(prod["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(prod)
                    if limit is not None and len(items) >= limit:
                        return total_expected, items
            page += 1
        if limit is None and len(items) != total_expected:
            raise WinecellarAPIError(f"Count mismatch for winecellar: fetched={len(items)} vs X-WP-Total={total_expected}")
        return total_expected, items

    def fetch_region_products(self, region: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        normalize_region_code(region)
        return self.fetch_all_products(limit=limit)
