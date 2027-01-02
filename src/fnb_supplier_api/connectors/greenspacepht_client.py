from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://greenspacepht.com"
LISTING_PATH = "/san-pham.html"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES = 25
_NON_FNB_RE = re.compile(r"\b(?:tonner|toner|tinh\s+dầu)\b", re.I)


class GreenSpaceAPIError(RuntimeError):
    pass


class GreenSpaceClient:
    """Fetch public SSR produce listings from http://greenspacepht.com (HTTPS cert broken -> HTTP)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> GreenSpaceClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for page in range(1, MAX_PAGES + 1):
            url = f"{BASE_URL}{LISTING_PATH}" if page == 1 else f"{BASE_URL}{LISTING_PATH}&p={page}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                break
            blocks = re.split(r'<h3>\s*<a title="([^"]+)" href="(san-pham/[^"]+\.html)"', resp.text)[1:]
            if not blocks:
                break
            new_in_page = 0
            for i in range(0, len(blocks) - 2, 3):
                raw_name, href, tail = blocks[i], blocks[i + 1], blocks[i + 2]
                if href in seen:
                    continue
                m_p = re.search(r"Giá:\s*<span>\s*([\d.,]+)\s*đ", tail, re.I)
                if not m_p:
                    continue
                digits = re.sub(r"[^\d]", "", m_p.group(1))
                if not digits:
                    continue
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                if _NON_FNB_RE.search(name):
                    continue
                m_o = re.search(r'class="xuatxu">\s*Xuất xứ:\s*([^<]+)</div>', tail, re.I)
                raw_origin = m_o.group(1).strip() if m_o else None
                slug = href.split("/")[-1].removesuffix(".html")
                seen[href] = {
                    "slug": slug,
                    "name": name,
                    "price": int(digits),
                    "origin": raw_origin,
                    "url": f"{BASE_URL}/{href}",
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
