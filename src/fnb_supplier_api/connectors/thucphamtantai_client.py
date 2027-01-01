from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

THUCPHAMTANTAI_BASE_URL = "https://thucphamtantai.com"
THUCPHAMTANTAI_PRODUCTS_API = f"{THUCPHAMTANTAI_BASE_URL}/wp-json/wc/store/v1/products"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class ThucPhamTanTaiAPIError(RuntimeError):
    """Raised on upstream HTTP failure or incomplete WooCommerce Store API pagination."""


class ThucPhamTanTaiClient:
    """Public unauthenticated WooCommerce Store API client for https://thucphamtantai.com (HCM)."""

    def __init__(
        self,
        *,
        base_url: str = THUCPHAMTANTAI_BASE_URL,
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

    def __enter__(self) -> ThucPhamTanTaiClient:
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
            raise ThucPhamTanTaiAPIError(f"ThucPhamTanTai HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_catalog(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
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
                raise ThucPhamTanTaiAPIError(f"ThucPhamTanTai API returned {type(data).__name__} on page {page}.")
            if total_results is None:
                tr = resp.headers.get("X-WP-Total")
                tp = resp.headers.get("X-WP-TotalPages")
                if tr is None or not tr.isdigit():
                    raise ThucPhamTanTaiAPIError("ThucPhamTanTai response missing X-WP-Total header.")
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
            raise ThucPhamTanTaiAPIError(
                f"Incomplete ThucPhamTanTai fetch: got {len(items)} unique items, expected X-WP-Total={total_results}."
            )

        parent_ids = {int(r["id"]) for r in items if r.get("type") == "variable"}
        if parent_ids:
            vars_by_parent: dict[int, list[dict[str, Any]]] = {}
            seen_vids: set[int] = set()
            vpage = 1
            vtotal_results: int | None = None
            vtotal_pages: int | None = None
            while True:
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
                vresp = self._get(self.products_url, {"per_page": 100, "page": vpage, "type": "variation"})
                vdata = vresp.json()
                if not isinstance(vdata, list):
                    raise ThucPhamTanTaiAPIError(
                        f"ThucPhamTanTai variations API returned {type(vdata).__name__} on page {vpage}."
                    )
                if vtotal_results is None:
                    vtr = vresp.headers.get("X-WP-Total")
                    vtp = vresp.headers.get("X-WP-TotalPages")
                    if vtr is None or not vtr.isdigit():
                        raise ThucPhamTanTaiAPIError("ThucPhamTanTai variations response missing X-WP-Total header.")
                    vtotal_results = int(vtr)
                    vtotal_pages = int(vtp) if vtp and vtp.isdigit() else 1
                if not vdata:
                    break
                for v in vdata:
                    vid = int(v["id"])
                    if vid not in seen_vids:
                        seen_vids.add(vid)
                        par = int(v.get("parent") or 0)
                        if par in parent_ids:
                            vars_by_parent.setdefault(par, []).append(v)
                vpage += 1
                if vtotal_pages is not None and vpage > vtotal_pages:
                    break
            if vtotal_results is not None and len(seen_vids) != vtotal_results:
                raise ThucPhamTanTaiAPIError(
                    f"Incomplete ThucPhamTanTai variations fetch: got {len(seen_vids)} unique variations, expected X-WP-Total={vtotal_results}."
                )
            for row in items:
                if row.get("type") == "variable":
                    row["_variations_detail"] = vars_by_parent.get(int(row["id"]), [])

        return total_results or 0, items

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise ThucPhamTanTaiAPIError(f"Unsupported region_code for ThucPhamTanTai: {region_code!r}")
        return self.fetch_catalog(limit=limit)
