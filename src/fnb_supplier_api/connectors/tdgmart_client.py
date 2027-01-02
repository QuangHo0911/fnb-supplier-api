from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://tdgmart.com"
CATEGORIES: tuple[str, ...] = ("rau-cu-qua-22-11.html",)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TdgMartAPIError(RuntimeError):
    pass


class TdgMartClient:
    """Fetch public priced produce items from SSR HTML on https://tdgmart.com (HCM)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TdgMartClient:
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
                raise TdgMartAPIError(f"HTTP {resp.status_code} on {url}")
            for block in re.split(r'class="product-item|class="item-product|class="box-product', resp.text)[1:]:
                m_a = re.search(r'href="([^"]+\.html)"[^>]*>([^<]{3,160})</a>', block)
                if not m_a:
                    continue
                href, raw_name = m_a.group(1).strip(), m_a.group(2)
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                m_p = re.search(r"(\d{1,3}(?:[.,]\d{3})+)\s*(?:đ|₫|vnđ|vnd)", block, re.I)
                if not m_p:
                    continue
                price = int(re.sub(r"[.,]", "", m_p.group(1)))
                full_url = href if href.startswith("http") else f"{BASE_URL}/{href.lstrip('/')}"
                if full_url in seen:
                    continue
                seen[full_url] = {"category": cat, "name": name, "url": full_url, "price": price}
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
