from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://emartmall.com.vn"
CATEGORIES: tuple[str, ...] = ("8_9", "8_12")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES_PER_CAT = 15


class EmartMallAPIError(RuntimeError):
    pass


class EmartMallClient:
    """Fetch public OpenCart produce listings from https://emartmall.com.vn (robots.txt allows all)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> EmartMallClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for path in CATEGORIES:
            for page in range(1, MAX_PAGES_PER_CAT + 1):
                url = f"{BASE_URL}/index.php?route=product/category&path={path}&page={page}"
                resp = self._client.get(url)
                if resp.status_code != 200:
                    raise EmartMallAPIError(f"HTTP {resp.status_code} on {url}")
                blocks = re.split(r'<div class="product-meta">', resp.text)[1:]
                if not blocks:
                    break
                new_in_page = 0
                for b in blocks:
                    m_a = re.search(
                        r'<div class="name">\s*<a[^>]+href="([^"]*product_id=(\d+)[^"]*)"[^>]*>([^<]+)</a>',
                        b,
                        re.S,
                    )
                    if not m_a:
                        continue
                    href, pid, raw_name = html.unescape(m_a.group(1)).strip(), m_a.group(2).strip(), m_a.group(3)
                    if pid in seen:
                        continue
                    m_p = re.search(r'class="price-new">\s*([\d.,]+)\s*₫', b)
                    if not m_p:
                        m_p = re.search(r'<div class="price">\s*([\d.,]+)\s*₫', b, re.S)
                    price = int(re.sub(r"[.,]", "", m_p.group(1))) if m_p else None
                    name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                    seen[pid] = {
                        "category": path,
                        "product_id": pid,
                        "name": name,
                        "url": href,
                        "price": price,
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
