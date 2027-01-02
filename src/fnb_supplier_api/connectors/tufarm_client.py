from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://www.tu-farm.com"
CATEGORIES: tuple[str, ...] = (
    "sau-rieng",
    "trai-cay-nhap-khau",
    "trai-cay-noi-dia",
    "trai-cay-cat-san",
    "gio-trai-cay",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TuFarmAPIError(RuntimeError):
    pass


class TuFarmClient:
    """Fetch public SSR fruit listings from https://www.tu-farm.com (respects robots.txt)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TuFarmClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/categories/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for b in re.split(r'<div class="grid-product--info">', resp.text)[1:]:
                m_a = re.search(
                    r'<a href="(/products/[^"]+)"[^>]*>.*?class="grid-product--title grid-product--title-inner">\s*([^<]+)\s*</span>',
                    b,
                    re.S,
                )
                m_p = re.search(r'class="grid-product--retail-price[^"]*">\s*([\d.,]+)\s*₫', b, re.S)
                if not m_a or not m_p:
                    continue
                path = m_a.group(1).strip()
                if path in seen:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                seen[path] = {
                    "category": cat,
                    "path": path,
                    "name": name,
                    "price": int(digits),
                    "url": f"{BASE_URL}{path}",
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
