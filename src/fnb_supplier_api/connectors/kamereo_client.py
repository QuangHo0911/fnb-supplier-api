from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

KAMEREO_GRAPHQL_URL = "https://buyer-graphql.prod.kamereo.vn"
KAMEREO_SITEMAP_URL = "https://kamereo.vn/sitemap.xml"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM", "HN")

_DETAIL_LINK_RE = re.compile(r"https://kamereo\.vn/products/[A-Za-z0-9\-_]+")
_SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}

_PRODUCT_SEARCH_QUERY = """
query productSearch($sort: [ProductSort!]!, $filter: ProductFilter, $pagination: Pagination!) {
  productSearch(sort: $sort, filter: $filter, pagination: $pagination) {
    totalResults
    totalPage
    data {
      id
      supplier { id name }
      supplierInternalCode
      vat
      uom
      uomLocal
      price
      originalPrice
      savingAmount
      category { name nameLocal parent { name nameLocal } }
      inStock
      name
      tags
      note
      origin
      imageUrl
      baseUnit
      baseUom
      netUom
      netUnit
      netUomPrice
      baseUomPrice
      priceV2 { price originalPrice vat vatIncluded }
    }
  }
}
"""


class KamereoAPIError(RuntimeError):
    """Raised on upstream HTTP failure, GraphQL errors, or incomplete pagination."""


class KamereoClient:
    """Public unauthenticated GraphQL client for https://kamereo.vn/.

    CRITICAL: Always sends `X-CustomHeader: HCM|HN` per request so Kamereo returns
    region-accurate pricing and stock (verified during Step 2 live browser QA).
    """

    def __init__(
        self,
        *,
        graphql_url: str = KAMEREO_GRAPHQL_URL,
        sitemap_url: str = KAMEREO_SITEMAP_URL,
        timeout_sec: float = 45.0,
        delay_sec: float = 0.5,
        page_size: int = 200,
        detail_batch_size: int = 50,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.graphql_url = graphql_url
        self.sitemap_url = sitemap_url
        self.delay_sec = delay_sec
        self.page_size = page_size
        self.detail_batch_size = detail_batch_size
        self._client = httpx.Client(timeout=timeout_sec, transport=transport, follow_redirects=True)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> KamereoClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @staticmethod
    def _headers(region_code: str) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Language": "vi",
            "Origin": "https://kamereo.vn",
            "Referer": "https://kamereo.vn/",
            "X-Client-AppName": "BuyerWeb",
            # Mandatory for Kamereo backend to return real regional price & stock!
            "X-CustomHeader": region_code,
            "User-Agent": "fnb-supplier-api/0.1 (+public-catalog-sync)",
        }

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _post_graphql(
        self,
        region_code: str,
        query: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if variables is not None:
            payload["variables"] = variables
        if operation_name is not None:
            payload["operationName"] = operation_name

        resp = self._client.post(self.graphql_url, json=payload, headers=self._headers(region_code))
        if resp.status_code != 200:
            raise KamereoAPIError(
                f"Kamereo GraphQL HTTP {resp.status_code} for region={region_code}: {resp.text[:300]}"
            )
        body = resp.json()
        if body.get("errors"):
            first = body["errors"][0].get("message", "Unknown GraphQL error")
            raise KamereoAPIError(f"Kamereo GraphQL error ({region_code}): {first}")
        return body

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        """Fetch all (or up to `limit`) products for a Kamereo region (`HCM` or `HN`).

        Returns `(site_total_results, items)`. Returns `(0, [])` if upstream returns null (e.g. `DAD`).
        """
        rc = region_code.upper()
        items: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        page = 0
        total_results: int | None = None
        total_pages: int | None = None

        while True:
            sz = self.page_size if limit is None else min(self.page_size, max(1, limit - len(items)))
            body = self._post_graphql(
                rc,
                _PRODUCT_SEARCH_QUERY,
                {"sort": [], "filter": {"regionCode": rc}, "pagination": {"page": page, "size": sz}},
                "productSearch",
            )
            ps = (body.get("data") or {}).get("productSearch")
            if ps is None:
                if page == 0:
                    return 0, []
                raise KamereoAPIError(f"Unexpected null productSearch mid-pagination on {rc} page={page}.")
            if total_results is None:
                total_results = int(ps["totalResults"])
                total_pages = int(ps["totalPage"])
            batch = ps.get("data") or []
            if not batch:
                break
            for row in batch:
                pid = row["id"]
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        return total_results, items
            page += 1
            if total_pages is not None and page >= total_pages:
                break
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)

        if limit is None and total_results is not None and len(items) != total_results:
            raise KamereoAPIError(
                f"Incomplete fetch for {rc}: got {len(items)} unique items, expected totalResults={total_results}."
            )
        return total_results or 0, items

    def fetch_product_details(self, targets: list[tuple[str, str]]) -> dict[str, dict[str, Any]]:
        """Batch-fetch `brand`, `origin`, `nameLocal`, `category.id`, and `detail_url` via multi-alias GraphQL.

        `targets`: list of `(product_id, region_code)`.
        """
        by_region: dict[str, list[str]] = {}
        for pid, rc in targets:
            by_region.setdefault(rc.upper(), []).append(pid)

        details: dict[str, dict[str, Any]] = {}
        chunks: list[tuple[str, list[str]]] = []
        for rc, pids in by_region.items():
            for i in range(0, len(pids), self.detail_batch_size):
                chunks.append((rc, pids[i : i + self.detail_batch_size]))

        for idx, (rc, chunk_pids) in enumerate(chunks):
            parts = [
                f'p{j}: product(id: "{pid}", regionCode: "{rc}") {{ '
                "id supplierInternalCode origin preservationLocal "
                "brand { id slug name } "
                "supplier { id name private } "
                "category { id name nameLocal parent { id name nameLocal } } "
                "nameLocal { vi en } "
                "detailsV2 { content } "
                "}"
                for j, pid in enumerate(chunk_pids)
            ]
            body = self._post_graphql(rc, "query batchProducts { " + " ".join(parts) + " }")
            data = body.get("data") or {}
            for j, pid in enumerate(chunk_pids):
                prod = data.get(f"p{j}")
                if not prod:
                    continue
                found_url: str | None = None
                sku = (prod.get("supplierInternalCode") or "").upper()
                for blk in prod.get("detailsV2") or []:
                    m = _DETAIL_LINK_RE.search(blk.get("content") or "")
                    if m and sku and m.group(0).upper().endswith(sku):
                        found_url = m.group(0)
                        break
                prod.pop("detailsV2", None)
                prod["detail_url"] = found_url
                details[pid] = prod
            if idx + 1 < len(chunks) and self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return details

    def fetch_sitemap_sku_urls(self) -> dict[str, str]:
        """Parse Kamereo public XML sitemap into `{SKU_UPPER: product_url}`."""
        resp = self._client.get(
            self.sitemap_url,
            headers={"User-Agent": "fnb-supplier-api/0.1 (+public-catalog-sync)"},
        )
        if resp.status_code != 200:
            raise KamereoAPIError(f"Kamereo sitemap HTTP {resp.status_code}")
        root = ET.fromstring(resp.content)
        sku_to_url: dict[str, str] = {}
        for elem in root.findall(".//sm:loc", _SITEMAP_NS):
            url = elem.text or ""
            if "/products/" not in url or "lang=en" in url:
                continue
            slug = url.rsplit("/products/", 1)[1].split("?")[0]
            m = re.search(r"-([A-Za-z0-9_]+)$", slug)
            if m:
                sku_to_url[m.group(1).upper()] = url
        return sku_to_url
