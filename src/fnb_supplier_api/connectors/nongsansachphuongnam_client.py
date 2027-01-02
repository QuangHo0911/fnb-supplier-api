from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

NONGSA_PHUONGNAM_BASE_URL = "https://nongsansachphuongnam.com"
CATEGORIES: tuple[str, ...] = (
    "kho-rau-cu-qua",
    "kho-trai-cay",
    "kho-gao-phuong-nam",
    "kho-gao-st25-ong-cua",
    "kho-gao-lut",
    "kho-dac-san-vung-mien",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class NongSanPhuongNamAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed HTML listing."""


def parse_product_cards(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(r'<div class="info">(.*?)class="cart-product', page_html, re.S | re.I):
        b = m.group(1)
        ma = re.search(r'<a\s+href="([^"]+)"[^>]*>.*?<h3[^>]*>(.*?)</h3>', b, re.S | re.I)
        if not ma:
            continue
        href = ma.group(1).strip().lstrip("/")
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ma.group(2)))).strip()
        mp = re.search(r'class="price-product"[^>]*>(.*?)</div>', b, re.S | re.I)
        ptxt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mp.group(1)))).strip() if mp else ""
        url = href if href.startswith("http") else f"{NONGSA_PHUONGNAM_BASE_URL}/{href}"
        out.append({"category": cat_slug, "name": name, "url": url, "price_raw": ptxt})
    return out


class NongSanPhuongNamClient:
    """Public SSR HTML client for https://nongsansachphuongnam.com (HCM)."""

    def __init__(
        self,
        *,
        base_url: str = NONGSA_PHUONGNAM_BASE_URL,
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

    def __enter__(self) -> NongSanPhuongNamClient:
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
            raise NongSanPhuongNamAPIError(f"NongSanPhuongNam HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise NongSanPhuongNamAPIError(f"Unsupported region_code for NongSanPhuongNam: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat in CATEGORIES:
            for pg in range(1, 15):
                url = f"{self.base_url}/{cat}" if pg == 1 else f"{self.base_url}/{cat}?p={pg}"
                page = self._get(url)
                cards = parse_product_cards(page, cat)
                if not cards:
                    break
                new = 0
                for c in cards:
                    if c["url"] not in seen:
                        seen.add(c["url"])
                        items.append(c)
                        new += 1
                        if limit is not None and len(items) >= limit:
                            return len(items), items
                if f"p={pg + 1}" not in page or new == 0:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        return len(items), items
