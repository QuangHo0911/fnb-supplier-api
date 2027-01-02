from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

ORFARM_BASE_URL = "https://orfarm.com.vn"
PRODUCE_CATS: tuple[str, ...] = (
    "rau-cu-qua-tieu-chuan-cao-c13.html",
    "rau-huu-co-c28.html",
    "rau-chat-luong-gap-toan-cau-c22.html",
    "rau-thao-duoc-c15.html",
    "hoa-qua-nhap-khau-c16.html",
    "gao-huu-co-c20.html",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class OrfarmAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed Schema.org HTML listing."""


def parse_listing_items(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(
        r'<li>\s*<a\s+href="(https?://orfarm\.com\.vn/[^"]*-p\d+\.html)"[^>]*>(.*?)</a>\s*</li>',
        page_html,
        re.S | re.I,
    ):
        url, inner = m.group(1).strip(), m.group(2)
        mp = re.search(r'itemprop="price"\s+content="(\d+)"', inner, re.I)
        price = int(mp.group(1)) if mp else None
        mt = re.search(r"<h[234][^>]*>(.*?)</h[234]>", inner, re.S | re.I) or re.search(r'alt="([^"]+)"', inner, re.I)
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mt.group(1)))).strip() if mt else ""
        if name:
            out.append({"category": cat_slug, "name": name, "url": url, "price": price})
    return out


class OrfarmClient:
    """Public Schema.org HTML client for https://orfarm.com.vn (HCM online warehouse, robots.txt allowed)."""

    def __init__(
        self,
        *,
        base_url: str = ORFARM_BASE_URL,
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

    def __enter__(self) -> OrfarmClient:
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
            raise OrfarmAPIError(f"Orfarm HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise OrfarmAPIError(f"Unsupported region_code for Orfarm: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat in PRODUCE_CATS:
            for pg in range(1, 10):
                url = f"{self.base_url}/{cat}" if pg == 1 else f"{self.base_url}/{cat}?page={pg}"
                page = self._get(url)
                rows = parse_listing_items(page, cat)
                new = 0
                for r in rows:
                    if r["url"] not in seen:
                        seen.add(r["url"])
                        items.append(r)
                        new += 1
                        if limit is not None and len(items) >= limit:
                            return len(items), items
                if new == 0 or f"page={pg + 1}" not in page:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        return len(items), items
