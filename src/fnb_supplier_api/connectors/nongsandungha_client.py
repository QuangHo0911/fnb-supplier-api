from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

NONGSANDUNGHA_BASE_URL = "https://nongsandungha.com"
NONGSANDUNGHA_PRODUCTS_API = f"{NONGSANDUNGHA_BASE_URL}/wp-json/wc/store/v1/products"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class NongSanDungHaAPIError(RuntimeError):
    """Raised on upstream HTTP failure or incomplete WooCommerce Store API pagination."""


class NongSanDungHaClient:
    """Public unauthenticated WooCommerce Store API client for https://nongsandungha.com (HCM branch only)."""

    def __init__(
        self,
        *,
        base_url: str = NONGSANDUNGHA_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.25,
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
            headers={"Accept": "application/json", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> NongSanDungHaClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        resp = self._client.get(url, params=params)
        if resp.status_code != 200:
            raise NongSanDungHaAPIError(f"NongSanDungHa HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_paged(self, extra_params: dict[str, Any], *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if limit is not None and limit <= 0:
            return 0, []
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        total_results: int | None = None
        total_pages: int | None = None
        while True:
            resp = self._get(self.products_url, {**extra_params, "per_page": self.per_page, "page": page})
            data = resp.json()
            if not isinstance(data, list):
                raise NongSanDungHaAPIError(f"Unexpected response type {type(data).__name__} on page {page}.")
            if total_results is None:
                tr = resp.headers.get("X-WP-Total")
                tp = resp.headers.get("X-WP-TotalPages")
                total_results = int(tr) if tr and tr.isdigit() else 0
                total_pages = int(tp) if tp and tp.isdigit() else 1
            if not data:
                break
            done = False
            for row in data:
                pid = int(row["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        done = True
                        break
            if done or page >= (total_pages or 1):
                break
            page += 1
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return total_results or len(items), items

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise NongSanDungHaAPIError(f"Unsupported region_code for NongSanDungHa: {region_code!r}")
        _, parents = self.fetch_paged({})
        parent_cats = {int(p["id"]): p.get("categories") or [] for p in parents}
        _, all_vars = self.fetch_paged({"type": "variation"})
        hcm_vars: list[dict[str, Any]] = []
        for v in all_vars:
            vt = str(v.get("variation") or "").lower()
            if "hồ chí minh" in vt or "ho-chi-minh" in vt:
                v_copy = dict(v)
                v_copy["_parent_categories"] = parent_cats.get(int(v.get("parent") or 0), [])
                hcm_vars.append(v_copy)
                if limit is not None and len(hcm_vars) >= limit:
                    break
        return len(hcm_vars), hcm_vars
