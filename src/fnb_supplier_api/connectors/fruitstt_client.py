from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://fruitstt.vn"
# Respects robots.txt Crawl-Delay: 10 (delay_sec defaults to 10.0)
CATEGORIES: tuple[str, ...] = ("trai-cay-xuat-khau", "rau-cu-qua-da-lat", "combo-rau-cu-qua")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES_PER_CAT = 10


class FruitsTTAPIError(RuntimeError):
    pass


class FruitsTTClient:
    """Fetch public WooCommerce SSR cards from https://fruitstt.vn (respects Crawl-Delay: 10)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 10.0) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> FruitsTTClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        req_count = 0
        for cat in CATEGORIES:
            for page in range(1, MAX_PAGES_PER_CAT + 1):
                if req_count > 0 and self.delay_sec > 0:
                    time.sleep(self.delay_sec)
                url = (
                    f"{BASE_URL}/danh-muc-san-pham/{cat}/"
                    if page == 1
                    else f"{BASE_URL}/danh-muc-san-pham/{cat}/page/{page}/"
                )
                resp = self._client.get(url)
                req_count += 1
                if resp.status_code != 200:
                    break
                blocks = re.split(r'class="box-text box-text-products[^"]*">', resp.text)[1:]
                if not blocks:
                    break
                new_in_page = 0
                for b in blocks:
                    m_a = re.search(r'<a href="(https://fruitstt\.vn/shop/[^"]+)">([^<]+)</a>', b, re.S)
                    m_p = re.search(r'woocommerce-Price-amount amount">([\d.,]+)', b)
                    if not m_a or not m_p:
                        continue
                    purl = m_a.group(1).strip()
                    if purl in seen:
                        continue
                    digits = re.sub(r"[^\d]", "", m_p.group(1))
                    if not digits:
                        continue
                    m_s = re.search(r'devvn_woocommerce_price_suffix">\s*([^<]+)<', b)
                    suffix = m_s.group(1).strip() if m_s else None
                    name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                    slug = purl.rstrip("/").split("/")[-1]
                    seen[purl] = {
                        "category": cat,
                        "slug": slug,
                        "name": name,
                        "price": int(digits),
                        "suffix": suffix,
                        "url": purl,
                    }
                    new_in_page += 1
                    if limit is not None and len(seen) >= limit:
                        items = list(seen.values())
                        return len(items), items
                if new_in_page == 0 or not re.search(r'class="next\s+page-number"', resp.text):
                    break
        items = list(seen.values())
        return len(items), items
