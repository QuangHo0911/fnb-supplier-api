from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://lovelyfruits.vn"
CATEGORIES: tuple[str, ...] = ("300k", "400k", "500k", "550k", "600k", "700k", "800k", "900k", "1000k", "1200k", "1500k")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class LovelyFruitsAPIError(RuntimeError):
    pass


class LovelyFruitsClient:
    """Fetch public gift-basket price-tier listings from http://lovelyfruits.vn."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> LovelyFruitsClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for b in re.split(r'<div class="product-items">', resp.text)[1:]:
                m_a = re.search(r'<a[^>]+href="([^"]+)"[^>]*>\s*<h2[^>]*>([^<]+)</h2>', b, re.S)
                m_p = re.search(r'class="price-sale">\s*([\d.,]+)', b)
                if not m_a or not m_p:
                    continue
                slug = m_a.group(1).strip().lstrip("/")
                if not slug or slug in seen:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                seen[slug] = {
                    "category": cat,
                    "slug": slug,
                    "name": name,
                    "price": int(digits),
                    "url": f"{BASE_URL}/{slug}",
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
