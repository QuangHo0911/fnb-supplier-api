from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://foodmap.asia"
CATEGORIES: tuple[str, ...] = ("trai-cay-tuoi-ngon", "trai-cay-noi-dia", "trai-cay-say")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class FoodMapAPIError(RuntimeError):
    pass


class FoodMapClient:
    """Fetch public SSR fruit listings from https://foodmap.asia (robots.txt allows all)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> FoodMapClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/category/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                raise FoodMapAPIError(f"HTTP {resp.status_code} on {url}")
            for block in re.split(r'<div class="item product_box"', resp.text)[1:]:
                m_id = re.search(r'data-product-id="([^"]+)"', block)
                m_a = re.search(r'<h3[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([^<]+)</a>', block, re.S)
                if not m_id or not m_a:
                    continue
                pid = m_id.group(1).strip()
                if pid in seen:
                    continue
                href, raw_name = m_a.group(1).strip(), m_a.group(2)
                m_p = re.search(r"<strong>\s*([\d.,]+)\s*₫", block)
                price = int(re.sub(r"[.,]", "", m_p.group(1))) if m_p else None
                m_b = re.search(r'/brands/[^"]+"[^>]*>([^<]+)</a>', block)
                brand = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_b.group(1)))).strip() if m_b else None
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                seen[pid] = {
                    "category": cat,
                    "product_id": pid,
                    "name": name,
                    "url": href,
                    "price": price,
                    "brand": brand,
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
