from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://grandmarket.vn"
# Respects robots.txt Disallow: /?* and /*?p= (NO query strings!)
CATEGORIES: tuple[str, ...] = (
    "trai-cay-tuoi-moi-moi-ngay",
    "gio-trai-cay-nhap-khau-cao-cap",
    "khay-hop-trai-cay-nhap-khau",
    "trai-cay-say-dac-biet",
    "cac-loai-hat-dinh-duong",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class GrandMarketAPIError(RuntimeError):
    pass


class GrandMarketClient:
    """Fetch static category listings from https://grandmarket.vn (respects Disallow: /?*)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> GrandMarketClient:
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
            for b in re.split(r'class="box-product text-decoration-none"', resp.text)[1:]:
                m_a = re.search(r'class="name-product[^"]*">\s*<a[^>]+href="([^"]+)"[^>]*>([^<]+)</a>', b, re.S)
                m_p = re.search(r'class="price-new">([^<]+)<', b)
                if not m_a or not m_p:
                    continue
                slug = m_a.group(1).strip().lstrip("/")
                if not slug or slug in seen:
                    continue
                price_txt = m_p.group(1).strip()
                if "liên hệ" in price_txt.lower():
                    continue
                digits = re.sub(r"[^\d]", "", price_txt)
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
