from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://360fruit.vn"
CATEGORIES: tuple[str, ...] = (
    "gio-trai-cay-sinh-nhat",
    "gio-trai-cay-khai-truong",
    "gio-trai-cay-dam-gio",
    "gio-trai-cay-chia-buon",
    "hop-qua-trai-cay",
    "gio-hoa-qua-bieu",
    "gio-hoa-qua-thap-huong",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class Fruit360APIError(RuntimeError):
    pass


class Fruit360Client:
    """Fetch public fruit gift basket listings from https://360fruit.vn (respects robots.txt)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> Fruit360Client:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/{cat}/"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for li in re.split(r"<li\b", resp.text)[1:]:
                li = li.split("</li>", 1)[0]
                if "pro-cate-title" not in li:
                    continue
                m = re.search(
                    r'<a[^>]+href="(/[a-z0-9\-]+\.html)"[^>]*>.*?<div class="pro-cate-title">([^<]+)</div>\s*<p>\s*([\d.,]+)',
                    li,
                    re.S,
                )
                if not m:
                    continue
                path = m.group(1).strip()
                if path in seen:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m.group(2)))).strip()
                digits = re.sub(r"[^\d]", "", m.group(3))
                if not digits:
                    continue
                seen[path] = {
                    "category": cat,
                    "path": path,
                    "name": name,
                    "price": int(digits),
                    "url": f"{BASE_URL}{path}",
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
