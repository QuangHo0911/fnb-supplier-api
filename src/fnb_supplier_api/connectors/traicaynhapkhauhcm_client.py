from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://traicaynhapkhauhcm.com"
CATEGORIES: tuple[str, ...] = ("trai-cay-nhap-khau", "trai-cay-ba-mien", "gio-qua-trai-cay", "gio-qua-tet")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class TraiCayNhapKhauHCMAPIError(RuntimeError):
    pass


class TraiCayNhapKhauHCMClient:
    """Fetch public SSR fruit listings from http://traicaynhapkhauhcm.com (HTTPS cert broken -> HTTP)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> TraiCayNhapKhauHCMClient:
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
            for b in re.split(r'<div class="product-item">', resp.text)[1:]:
                m_a = re.search(r'<a[^>]+href="(/[^"]+)"[^>]*>', b)
                m_n = re.search(r'class="product-item__name[^"]*">([^<]+)</h3>', b, re.S)
                m_p = re.search(r'price--new">([\d.,]+)\s*[đ₫]', b, re.I)
                if not m_a or not m_n or not m_p:
                    continue
                path = m_a.group(1).strip()
                if path in seen:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(m_n.group(1)))).strip()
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
