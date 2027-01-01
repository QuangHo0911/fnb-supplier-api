from __future__ import annotations

import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

MEKONGGOURMET_BASE_URL = "https://mekonggourmet.com"
MEKONGGOURMET_PRODUCTS_API = f"{MEKONGGOURMET_BASE_URL}/collections/all/products.json"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class MekongGourmetAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed Haravan JSON response."""


class MekongGourmetClient:
    """Public unauthenticated Haravan /collections/all/products.json client for https://mekonggourmet.com (HCM)."""

    def __init__(
        self,
        *,
        base_url: str = MEKONGGOURMET_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.4,
        limit_per_page: int = 50,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.products_url = f"{self.base_url}/collections/all/products.json"
        self.delay_sec = max(0.0, delay_sec)
        self.limit_per_page = max(1, min(50, limit_per_page))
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

    def __enter__(self) -> MekongGourmetClient:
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
            raise MekongGourmetAPIError(f"MekongGourmet HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_catalog(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if limit is not None and limit <= 0:
            return 0, []
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1

        while True:
            resp = self._get(self.products_url, {"limit": self.limit_per_page, "page": page})
            data = resp.json()
            if not isinstance(data, dict) or not isinstance(data.get("products"), list):
                raise MekongGourmetAPIError(f"Unexpected Haravan JSON shape on page {page}.")
            batch = data["products"]
            if not batch:
                break
            added = 0
            for row in batch:
                pid = int(row["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(row)
                    added += 1
                    if limit is not None and len(items) >= limit:
                        return len(items), items[:limit]
            if len(batch) == 0 or added == 0:
                break
            page += 1
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)

        return len(items), items

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise MekongGourmetAPIError(f"Unsupported region_code for MekongGourmet: {region_code!r}")
        return self.fetch_catalog(limit=limit)
