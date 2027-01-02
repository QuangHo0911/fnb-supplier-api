from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://chuyensitraicay.com"
LISTING_PATH = "/san-pham"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class ChuyenSiTraiCayAPIError(RuntimeError):
    pass


class ChuyenSiTraiCayClient:
    """Fetch public wholesale fruit listings from https://chuyensitraicay.com/san-pham (excludes 'Liên hệ')."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> ChuyenSiTraiCayClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        url = f"{BASE_URL}{LISTING_PATH}"
        resp = self._client.get(url)
        if resp.status_code != 200:
            raise ChuyenSiTraiCayAPIError(f"HTTP {resp.status_code} on {url}")
        seen: dict[str, dict[str, Any]] = {}
        for b in re.split(r'<div class="info-product">', resp.text)[1:]:
            m_a = re.search(r'<h3 class="name-product"><a[^>]+href="([^"]+)"[^>]*>([^<]+)</a>', b, re.S)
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
            price = int(digits)
            name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
            seen[slug] = {"slug": slug, "name": name, "price": price, "url": f"{BASE_URL}/{slug}"}
            if limit is not None and len(seen) >= limit:
                break
        items = list(seen.values())
        return len(items), items
