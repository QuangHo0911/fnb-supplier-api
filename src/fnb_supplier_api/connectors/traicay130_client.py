from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://traicay130.vn"
CATEGORIES: tuple[str, ...] = (
    "trai-cay-nhap-khau",
    "trai-cay-viet-nam",
    "trai-cay-so-che-san",
    "gio-qua-trai-cay",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES = 10


class TraiCay130APIError(RuntimeError):
    pass


class TraiCay130Client:
    """Fetch public WooCommerce SSR cards from https://traicay130.vn (retries transient 500)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.5) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TraiCay130Client:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _get(self, url: str) -> httpx.Response | None:
        for attempt in range(3):
            resp = self._client.get(url)
            if resp.status_code == 200:
                return resp
            if resp.status_code == 404:
                return None
            if resp.status_code >= 500 and attempt < 2:
                time.sleep(1.5)
                continue
            return None
        return None

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            for page in range(1, MAX_PAGES + 1):
                url = f"{BASE_URL}/danh-muc-san-pham/{cat}/" if page == 1 else f"{BASE_URL}/danh-muc-san-pham/{cat}/page/{page}/"
                resp = self._get(url)
                if resp is None:
                    break
                cards = re.split(r'<div class="mona-card__body">', resp.text)[1:]
                if not cards:
                    break
                new_in_page = 0
                for c in cards:
                    m_a = re.search(r'<a class="mona-card__name" href="([^"]+)">([^<]+)</a>', c, re.S)
                    m_p = re.search(r'class="mecom-price__now">\s*([\d.,]+)\s*₫', c, re.S)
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
