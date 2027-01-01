from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

TRAICAYNHAPKHAUSG_BASE_URL = "https://traicaynhapkhausg.com"
TRAICAYNHAPKHAUSG_PRODUCTS_API = f"{TRAICAYNHAPKHAUSG_BASE_URL}/wp-json/wc/store/v1/products"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TraiCayNhapKhauSGAPIError(RuntimeError):
    """Raised on upstream HTTP failure or incomplete WooCommerce Store API pagination."""


class TraiCayNhapKhauSGClient:
    """Public unauthenticated WooCommerce Store API client for https://traicaynhapkhausg.com (HCM)."""

    def __init__(
        self,
        *,
        base_url: str = TRAICAYNHAPKHAUSG_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.4,
        per_page: int = 100,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.products_url = f"{self.base_url}/wp-json/wc/store/v1/products"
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

    def __enter__(self) -> TraiCayNhapKhauSGClient:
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
            raise TraiCayNhapKhauSGAPIError(f"TraiCayNhapKhauSG HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_catalog(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if limit is not None and limit <= 0:
            return 0, []
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        total_results: int | None = None
        total_pages: int | None = None

        while True:
            resp = self._get(self.products_url, {"per_page": self.per_page, "page": page})
            data = resp.json()
            if not isinstance(data, list):
                raise TraiCayNhapKhauSGAPIError(f"TraiCayNhapKhauSG API returned {type(data).__name__} on page {page}.")
            if total_results is None:
                tr = resp.headers.get("X-WP-Total")
                tp = resp.headers.get("X-WP-TotalPages")
                if tr is None or not tr.isdigit():
                    raise TraiCayNhapKhauSGAPIError("TraiCayNhapKhauSG response missing X-WP-Total header.")
                total_results = int(tr)
                total_pages = int(tp) if tp and tp.isdigit() else 1
            if not data:
                break
            done_limit = False
            for row in data:
                pid = int(row["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        done_limit = True
                        break
            if done_limit:
                break
            page += 1
            if total_pages is not None and page > total_pages:
                break
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)

        if limit is None and total_results is not None and len(items) != total_results:
            raise TraiCayNhapKhauSGAPIError(
                f"Incomplete TraiCayNhapKhauSG fetch: got {len(items)} unique items, expected X-WP-Total={total_results}."
            )
        return total_results or 0, items[:limit] if limit is not None else items

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise TraiCayNhapKhauSGAPIError(f"Unsupported region_code for TraiCayNhapKhauSG: {region_code!r}")
        return self.fetch_catalog(limit=limit)
