from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://minhphuongfruit.com"
CATEGORIES: tuple[str, ...] = (
    "trai-cay-nhap-khau-cao-cap",
    "trai-cay-dac-san-viet-nam",
    "rau-cu-qua",
    "gio-qua-trai-cay-cao-cap",
    "hop-qua-trai-cay-cao-cap",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class MinhPhuongFruitAPIError(RuntimeError):
    pass


class MinhPhuongFruitClient:
    """Fetch public produce & gift-basket listings from https://minhphuongfruit.com."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> MinhPhuongFruitClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/san-pham/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for b in re.split(r'<div class="info_sp[^"]*">', resp.text)[1:]:
                m_a = re.search(r'<h3>\s*<a[^>]+href="([^"]+)"[^>]*>([^<]+)</a>', b, re.S)
                m_p = re.search(r'class="gia[^"]*">\s*<p>([^<]+)</p>', b, re.S)
                if not m_a or not m_p:
                    continue
                href = m_a.group(1).strip().lstrip("/")
                if not href or href in seen:
                    continue
                ptxt = html.unescape(m_p.group(1)).replace("\xa0", " ").strip()
                if "liên hệ" in ptxt.lower():
                    continue
                digits = re.sub(r"[^\d]", "", ptxt)
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                seen[href] = {
                    "category": cat,
                    "path": href,
                    "name": name,
                    "price": int(digits),
                    "url": f"{BASE_URL}/{href}",
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
