from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

MERONFARM_BASE_URL = "https://www.meronfarm.vn"
CATEGORY_PATHS: tuple[str, ...] = (
    "/",
    "/trai-cay-tuoi",
    "/rau-la",
    "/cu-qua",
    "/rau-gia-vi",
    "/rau-khac",
    "/rau-cu",
    "/nam-tuoi-kho",
    "/gao",
    "/dau-hu",
    "/do-kho",
    "/gia-vi-kho",
    "/mat-ong",
    "/dac-san-vung-mien",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class MeronFarmAPIError(RuntimeError):
    """Raised on upstream HTTP failure or empty SSR HTML parse."""


def parse_meronfarm_cards(page_html: str, cat_label: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(r'data-product-url="([^"]+)"\s+data-product-name="([^"]+)"(.*?)(?=data-product-url=|</html>)', page_html, re.S):
        url_p = m.group(1).strip()
        name = html.unescape(m.group(2)).strip()
        tail = m.group(3)[:1500]
        mw = re.search(r'weight-preset"[^>]*>(.*?)</div>', tail, re.S)
        wt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mw.group(1)))).strip() if mw else ""
        mp = re.search(r'product-price"[^>]*>\s*([\d.,]+)', tail, re.S)
        price = int(mp.group(1).replace(".", "").replace(",", "")) if mp else None
        out.append({"category": cat_label.strip("/") or "home", "name": name, "url": f"{MERONFARM_BASE_URL}{url_p}", "unit_raw": wt, "price": price})
    return out


class MeronFarmClient:
    """Public SSR HTML client for https://www.meronfarm.vn (respects robots.txt Disallow: /*?*page=, /*?*q=)."""

    def __init__(
        self,
        *,
        base_url: str = MERONFARM_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.2,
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

    def __enter__(self) -> MeronFarmClient:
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
            raise MeronFarmAPIError(f"MeronFarm HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise MeronFarmAPIError(f"Unsupported region_code for MeronFarm: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for path in CATEGORY_PATHS:
            page = self._get(f"{self.base_url}{path}")
            for row in parse_meronfarm_cards(page, path):
                slug = row["url"].rstrip("/").split("/")[-1]
                if slug not in seen:
                    seen.add(slug)
                    items.append(row)
                    if limit is not None and len(items) >= limit:
                        return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return len(items), items
