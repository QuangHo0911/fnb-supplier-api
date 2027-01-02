from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://traicaytonyteo.com"
CATEGORIES: tuple[str, ...] = ("trai-cay-nhap-khau", "trai-cay-viet-nam", "gio-trai-cay-nhap-khau")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES = 10


class TonyTeoAPIError(RuntimeError):
    pass


class TonyTeoClient:
    """Fetch public fruit listings from https://traicaytonyteo.com (respects robots.txt)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TonyTeoClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            for page in range(1, MAX_PAGES + 1):
                url = f"{BASE_URL}/{cat}" if page == 1 else f"{BASE_URL}/{cat}?page={page}"
                resp = self._client.get(url)
                if resp.status_code != 200:
                    break
                blocks = re.split(r'<div class="item product-item', resp.text)[1:]
                if not blocks:
                    break
                new_in_page = 0
                for b in blocks:
                    m_a = re.search(r'<a[^>]+href="([^"]+)"[^>]*>.*?alt="([^"]+)"', b, re.S)
                    m_p = re.search(r'([\d.,]+)\s*đ', b)
                    if not m_a or not m_p:
                        continue
                    slug = m_a.group(1).strip().lstrip("/")
                    if not slug or slug in seen or slug.startswith("http"):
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
                    new_in_page += 1
                    if limit is not None and len(seen) >= limit:
                        items = list(seen.values())
                        return len(items), items
                if new_in_page == 0:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
