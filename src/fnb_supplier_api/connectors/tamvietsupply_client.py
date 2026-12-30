from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

TAMVIETSUPPLY_BASE_URL = "https://tamvietsupply.vn"
TAMVIETSUPPLY_PRODUCTS_API = f"{TAMVIETSUPPLY_BASE_URL}/wp-json/wc/store/v1/products"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TamVietSupplyAPIError(RuntimeError):
    """Raised on upstream HTTP failure or incomplete WooCommerce Store API pagination."""


class TamVietSupplyClient:
    """Public unauthenticated WooCommerce Store API client for https://tamvietsupply.vn (TP.HCM).

    Fetches both parent products (for descriptions/brands/categories + simple items) and
    `type=variation` records so variable SKUs emit exact per-size prices and SKUs.
    """

    def __init__(
        self,
        *,
        base_url: str = TAMVIETSUPPLY_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.5,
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

    def __enter__(self) -> TamVietSupplyClient:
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
            raise TamVietSupplyAPIError(f"TamVietSupply HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def _fetch_by_type(self, *, product_type: str | None = None, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        total_results: int | None = None
        total_pages: int | None = None

        while True:
            pp = self.per_page if limit is None else min(self.per_page, max(1, limit - len(items)))
            params: dict[str, Any] = {"per_page": pp, "page": page}
            if product_type:
                params["type"] = product_type
            resp = self._get(self.products_url, params)
            data = resp.json()
            if not isinstance(data, list):
                raise TamVietSupplyAPIError(f"TamVietSupply API returned {type(data).__name__} on page {page}.")
            if total_results is None:
                tr = resp.headers.get("X-WP-Total")
                tp = resp.headers.get("X-WP-TotalPages")
                if tr is None or not tr.isdigit():
                    raise TamVietSupplyAPIError("TamVietSupply response missing X-WP-Total header.")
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
            raise TamVietSupplyAPIError(
                f"Incomplete TamVietSupply fetch ({product_type or 'all'}): got {len(items)}, expected X-WP-Total={total_results}."
            )
        return total_results or 0, items

    def fetch_region_catalog(
        self,
        region_code: str,
        *,
        limit: int | None = None,
    ) -> tuple[int, list[dict[str, Any]], list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc in ("HAN", "HN", "DAD"):
            return 0, [], []
        if rc != "HCM":
            raise TamVietSupplyAPIError(f"Unsupported region_code for TamVietSupply: {region_code!r}")

        total_parents, parents = self._fetch_by_type(product_type=None, limit=limit)
        parent_ids = {int(p["id"]) for p in parents}
        if limit is None:
            _tv, variations = self._fetch_by_type(product_type="variation", limit=None)
        else:
            # Polite bounded variation fetch for --limit runs (e.g. idempotency check).
            _tv, all_vars = self._fetch_by_type(product_type="variation", limit=None)
            variations = [v for v in all_vars if v.get("parent") in parent_ids]
        return total_parents, parents, variations
