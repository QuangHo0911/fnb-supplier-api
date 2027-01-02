from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://dt-pro.vn"
LISTING_PATH = "/san-pham"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES = 30


class DtProAPIError(RuntimeError):
    pass


class DtProClient:
    """Fetch public retail fruit listings from https://dt-pro.vn/san-pham (robots.txt allows /san-pham)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> DtProClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for page in range(1, MAX_PAGES + 1):
            url = f"{BASE_URL}{LISTING_PATH}" if page == 1 else f"{BASE_URL}{LISTING_PATH}?page={page}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                raise DtProAPIError(f"HTTP {resp.status_code} on {url}")
            blocks = re.split(r'<div class="box_sanpham', resp.text)[1:]
            if not blocks:
                break
            new_in_page = 0
            for b in blocks:
                m_a = re.search(r'<div class="name_sanpham">.*?href="([^"]+)"[^>]*>.*?<h2[^>]*>([^<]+)</h2>', b, re.S)
                if not m_a:
                    continue
                slug = m_a.group(1).strip().lstrip("/")
                if not slug or slug in seen:
                    continue
                m_p = re.search(r'class="giaban">\s*([\d.,]+)\s*(?:VNĐ|đ)(?:\s*/\s*([^<]+))?', b, re.I)
                if not m_p:
                    continue
                price = int(re.sub(r"[.,]", "", m_p.group(1)))
                raw_uom = m_p.group(2).strip() if m_p.group(2) else None
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                seen[slug] = {
                    "slug": slug,
                    "name": name,
                    "price": price,
                    "uom": raw_uom,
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
