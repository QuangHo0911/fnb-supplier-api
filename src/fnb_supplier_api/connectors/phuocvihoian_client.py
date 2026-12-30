from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

PHUOCVIHOIAN_BASE_URL = "https://phuocvihoian.com"
PHUOCVIHOIAN_PRODUCTS_API = f"{PHUOCVIHOIAN_BASE_URL}/wp-json/wc/store/v1/products"
PHUOCVIHOIAN_CATEGORIES_API = f"{PHUOCVIHOIAN_BASE_URL}/wp-json/wc/store/v1/products/categories"
SUPPORTED_REGIONS: tuple[str, ...] = ("DAD",)


class PhuocViHoiAnAPIError(RuntimeError):
    """Raised on upstream HTTP failure or incomplete WooCommerce Store API pagination."""


class PhuocViHoiAnClient:
    """Public unauthenticated WooCommerce Store API client for https://phuocvihoian.com (Đà Nẵng)."""

    def __init__(
        self,
        *,
        base_url: str = PHUOCVIHOIAN_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.5,
        per_page: int = 100,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.products_url = f"{self.base_url}/wp-json/wc/store/v1/products"
        self.categories_url = f"{self.base_url}/wp-json/wc/store/v1/products/categories"
        self.delay_sec = max(0.0, delay_sec)
        self.per_page = max(1, min(100, per_page))
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={
                "Accept": "application/json",
                "User-Agent": "fnb-supplier-api/0.1 (+public-catalog-sync)",
            },
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PhuocViHoiAnClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get(self, url: str, params: dict[str, Any]) -> httpx.Response:
        resp = self._client.get(url, params=params)
        if resp.status_code != 200:
            raise PhuocViHoiAnAPIError(f"PhuocViHoiAn HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_categories(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        total_pages: int | None = None
        while True:
            resp = self._get(self.categories_url, {"per_page": 100, "page": page})
            data = resp.json()
            if not isinstance(data, list):
                raise PhuocViHoiAnAPIError("PhuocViHoiAn categories API did not return a JSON list.")
            if total_pages is None:
                tp = resp.headers.get("X-WP-TotalPages")
                total_pages = int(tp) if tp and tp.isdigit() else 1
            items.extend(data)
            if page >= total_pages or not data:
                break
            page += 1
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return items

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc in ("HCM", "HAN", "HN"):
            return 0, []
        if rc != "DAD":
            raise PhuocViHoiAnAPIError(f"Unsupported region_code for PhuocViHoiAn: {region_code!r}")

        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        total_results: int | None = None
        total_pages: int | None = None

        while True:
            pp = self.per_page if limit is None else min(self.per_page, max(1, limit - len(items)))
            resp = self._get(self.products_url, {"per_page": pp, "page": page})
            data = resp.json()
            if not isinstance(data, list):
                raise PhuocViHoiAnAPIError(f"PhuocViHoiAn products API returned {type(data).__name__} on page {page}.")
            if total_results is None:
                tr = resp.headers.get("X-WP-Total")
                tp = resp.headers.get("X-WP-TotalPages")
                if tr is None or not tr.isdigit():
                    raise PhuocViHoiAnAPIError("PhuocViHoiAn response missing X-WP-Total header.")
                total_results = int(tr)
                total_pages = int(tp) if tp and tp.isdigit() else 1
            if not data:
                break
            for row in data:
                pid = int(row["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        return total_results, items
            page += 1
            if total_pages is not None and page > total_pages:
                break
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)

        if limit is None and total_results is not None and len(items) != total_results:
            raise PhuocViHoiAnAPIError(
                f"Incomplete PhuocViHoiAn fetch: got {len(items)} unique items, expected X-WP-Total={total_results}."
            )
        return total_results or 0, items
