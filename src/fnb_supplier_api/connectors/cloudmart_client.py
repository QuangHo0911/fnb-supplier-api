from __future__ import annotations

import html
import time
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://cloudmart.vn"
DEFAULT_TIMEOUT_SEC = 25.0
DEFAULT_PAGE_SIZE = 100
DEFAULT_MAX_RETRIES = 3


class CloudMartAPIError(RuntimeError):
    """Raised when the public Cloud Mart WooCommerce Store API fails or returns incomplete data."""


class CloudMartClient:
    """Polite public WooCommerce Store API client for https://cloudmart.vn (Đà Nẵng & TP.HCM)."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        delay_sec: float = 0.5,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_sec = max(0.0, delay_sec)
        self.max_retries = max(1, max_retries)
        self._last_req_at = 0.0
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            transport=transport,
            headers={
                "User-Agent": "fnb-supplier-api-bot/0.1 (public catalog sync)",
                "Accept": "application/json",
            },
        )

    def __enter__(self) -> CloudMartClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_req_at
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)
        self._last_req_at = time.monotonic()

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> tuple[Any, httpx.Headers]:
        url = f"{self.base_url}{path}"
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self._client.get(url, params=params)
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt == self.max_retries:
                    break
                time.sleep(min(2.0 * attempt, 5.0))
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                time.sleep(min(2.0 * attempt, 6.0))
                continue
            if resp.status_code != 200:
                raise CloudMartAPIError(f"HTTP {resp.status_code} for {url} params={params}")
            try:
                return resp.json(), resp.headers
            except ValueError as exc:
                raise CloudMartAPIError(f"Invalid JSON for {url}: {exc}") from exc
        raise CloudMartAPIError(f"Request failed after {self.max_retries} attempts for {url}: {last_exc}")

    def fetch_categories(self) -> dict[int, dict[str, Any]]:
        cats: dict[int, dict[str, Any]] = {}
        page = 1
        while True:
            data, headers = self._get_json(
                "/wp-json/wc/store/v1/products/categories",
                {"per_page": DEFAULT_PAGE_SIZE, "page": page},
            )
            if not isinstance(data, list):
                raise CloudMartAPIError(f"Expected list for categories page {page}")
            for row in data:
                if not isinstance(row, dict) or "id" not in row:
                    continue
                cats[int(row["id"])] = {
                    **row,
                    "name": html.unescape(str(row.get("name") or "")).strip(),
                }
            total_pages = int(headers.get("X-WP-TotalPages") or 1)
            if page >= total_pages or not data:
                break
            page += 1
        return cats

    def fetch_catalog(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        """Fetch Cloud Mart's single unified public catalog (serves DAD & HCM)."""
        items: list[dict[str, Any]] = []
        expected_total: int | None = None
        page = 1
        while True:
            per_page = DEFAULT_PAGE_SIZE
            if limit is not None:
                rem = limit - len(items)
                if rem <= 0:
                    break
                per_page = min(DEFAULT_PAGE_SIZE, rem)
            data, headers = self._get_json(
                "/wp-json/wc/store/v1/products",
                {"per_page": per_page, "page": page},
            )
            if not isinstance(data, list):
                raise CloudMartAPIError(f"Expected list for products page {page}")
            total_hdr = headers.get("X-WP-Total")
            if total_hdr is None or not str(total_hdr).isdigit():
                raise CloudMartAPIError("Missing X-WP-Total header from Cloud Mart Store API")
            if expected_total is None:
                expected_total = int(total_hdr)
            total_pages = int(headers.get("X-WP-TotalPages") or 1)
            if not data:
                if limit is None and len(items) < expected_total:
                    raise CloudMartAPIError(
                        f"Empty page {page} before reaching X-WP-Total={expected_total} (got {len(items)})"
                    )
                break
            for row in data:
                if not isinstance(row, dict) or "id" not in row:
                    raise CloudMartAPIError(f"Malformed product entry on page {page}")
                items.append(row)
                if limit is not None and len(items) >= limit:
                    break
            if limit is not None and len(items) >= limit:
                break
            if page >= total_pages:
                break
            page += 1

        if expected_total is None:
            raise CloudMartAPIError("No X-WP-Total received from Cloud Mart")
        if limit is None and len(items) < expected_total:
            raise CloudMartAPIError(f"Incomplete Cloud Mart fetch: got {len(items)} < total {expected_total}")
        return expected_total, items

    def fetch_region_products(
        self,
        region_code: str,
        *,
        limit: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Cloud Mart operates branches in DAD and HCM (no HAN branch)."""
        rc = region_code.strip().upper()
        if rc in ("HN", "HAN"):
            return 0, []
        if rc not in ("DAD", "HCM"):
            raise CloudMartAPIError(f"Unsupported region_code for Cloud Mart: {region_code!r}")
        return self.fetch_catalog(limit=limit)
