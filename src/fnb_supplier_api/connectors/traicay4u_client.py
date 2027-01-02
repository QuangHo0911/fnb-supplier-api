from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://traicay4u.vn"
CATEGORIES: tuple[str, ...] = ("trai-cay-van-phong", "trai-cay-dam", "nuoc-ep-trai-cay", "sinh-to")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TraiCay4UAPIError(RuntimeError):
    pass


class TraiCay4UClient:
    """Fetch public Schema.org WooCommerce listings from http://traicay4u.vn (HTTPS cert broken -> HTTP)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TraiCay4UClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/danh-muc/{cat}/"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for b in re.split(r'itemtype="http://schema\.org/Product"', resp.text)[1:]:
                m_a = re.search(r'<div class="product-name">\s*<h5[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>([^<]+)</a>', b, re.S)
                m_p = re.search(r'woocommerce-Price-amount amount">([\d.,]+)', b)
                if not m_a or not m_p:
                    continue
                purl = m_a.group(1).strip()
                if purl in seen:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                slug = purl.rstrip("/").split("/")[-1]
                seen[purl] = {
                    "category": cat,
                    "slug": slug,
                    "name": name,
                    "price": int(digits),
                    "url": purl,
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
