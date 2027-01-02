from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://traicayhuybao.com"
CATEGORIES: tuple[str, ...] = ("trai-cay-nhap-khau", "sau-rieng", "gio-qua-tang", "gio-qua-tet")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TraiCayHuyBaoAPIError(RuntimeError):
    pass


class TraiCayHuyBaoClient:
    """Fetch public fruit & gift-basket listings from http://traicayhuybao.com (Hóc Môn, HCM)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TraiCayHuyBaoClient:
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
            for b in re.split(r'<div class="info-product">', resp.text)[1:]:
                m_a = re.search(r'<a[^>]+href="(/[^"]+)"[^>]*>([^<]+)</a>', b, re.S)
                m_p = re.search(r'class="price-new">\s*([\d.,]+)\s*(?:đ|₫|vnđ)(?:\s*/\s*([^<]+))?', b, re.I)
                if not m_a or not m_p:
                    continue
                path = m_a.group(1).strip()
                if path in seen:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                uom = m_p.group(2).strip() if m_p.group(2) else None
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_a.group(2)))).strip()
                seen[path] = {
                    "category": cat,
                    "path": path,
                    "name": name,
                    "price": int(digits),
                    "uom": uom,
                    "url": f"{BASE_URL}{path}",
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
