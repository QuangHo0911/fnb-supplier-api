from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

COOPONLINE_BASE_URL = "https://cooponline.vn"
PRODUCE_CATS: tuple[str, ...] = (
    "/c/rau-cu-trai-cay",
    "/c/rau-cu",
    "/c/cu",
    "/c/rau-nem-rau-thom",
    "/c/rau-xao-nau-canh",
    "/c/xa-lach",
    "/c/trai-cay",
    "/c/trai-cay-khac",
    "/c/gio-qua-hop-qua-trai-cay",
    "/c/rau-cu-trai-cay-nhan-hang-coop",
    "/c/rau-cu-rau-cu-trai-cay-nhan-hang-coop",
    "/c/trai-cay-rau-cu-trai-cay-nhan-hang-coop",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class CoopOnlineAPIError(RuntimeError):
    """Raised on upstream HTTP failure or missing __NEXT_DATA__ payload."""


def parse_coop_next_data(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page_html, re.S)
    if not m:
        return []
    prods = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("serverProducts") or []
    out: list[dict[str, Any]] = []
    for p in prods:
        sku = str(p.get("sku") or "").strip()
        if not sku:
            continue
        pr = p.get("price") or {}
        lk = (p.get("link") or {}).get("as") or {}
        out.append(
            {
                "category": cat_slug,
                "sku": sku,
                "sellerSku": p.get("sellerSku"),
                "name": p.get("name"),
                "price": pr.get("latestPrice") or pr.get("supplierRetailPrice"),
                "brand": (p.get("brand") or {}).get("name"),
                "uom": p.get("uom"),
                "path": lk.get("pathname"),
            }
        )
    return out


class CoopOnlineClient:
    """Public Next.js SSR client for https://cooponline.vn (Saigon Co.op HCM, robots.txt allowed)."""

    def __init__(
        self,
        *,
        base_url: str = COOPONLINE_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.25,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_sec = max(0.0, delay_sec)
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={"Accept": "text/html", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> CoopOnlineClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get(self, url: str) -> str:
        resp = self._client.get(url)
        if resp.status_code != 200:
            raise CoopOnlineAPIError(f"CoopOnline HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise CoopOnlineAPIError(f"Unsupported region_code for CoopOnline: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat in PRODUCE_CATS:
            slug = cat.strip("/").split("/")[-1]
            for row in parse_coop_next_data(self._get(f"{self.base_url}{cat}"), slug):
                if row["sku"] not in seen:
                    seen.add(row["sku"])
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return len(items), items
