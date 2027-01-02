from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://giotraicaynhapkhau.vn"
# Respects robots.txt (Disallow: /*?page*, /*?tags*, /*?sort-by*, /*?num*, /*?categories*, /*?brands* -> NO query strings!)
CATEGORIES: tuple[str, ...] = (
    "gio-trai-cay-cao-cap",
    "gio-trai-cay-nhap-khau",
    "gio-trai-cay-chuc-mung",
    "gio-trai-cay-sinh-nhat",
    "gio-trai-cay-khai-truong",
    "gio-trai-cay-tham-benh",
    "gio-trai-cay-dam-gio",
    "gio-trai-cay-dam-tang",
    "hop-qua-trai-cay",
    "gio-trai-cay-qua-tang",
    "gio-trai-cay-tan-gia",
    "gio-trai-cay-dang-le",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class GioTraiCayNhapKhauAPIError(RuntimeError):
    pass


class GioTraiCayNhapKhauClient:
    """Fetch static collection pages from https://giotraicaynhapkhau.vn (Citi Fruit; respects Disallow: /*?page*)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> GioTraiCayNhapKhauClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/collections/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for b in re.split(r'<div class="product-content-wrap">', resp.text)[1:]:
                m_a = re.search(r'<a href="(https://giotraicaynhapkhau\.vn/products/[^"]+)" title="([^"]+)"', b)
                m_p = re.search(r'data-bb-value="product-price"[^>]*>([\d.,]+)\s*₫', b)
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
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
