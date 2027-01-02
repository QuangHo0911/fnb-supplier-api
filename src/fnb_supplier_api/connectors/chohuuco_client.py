from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "https://chohuuco.vn"
CATEGORIES: tuple[str, ...] = (
    "rau-la-huu-co",
    "rau-cu-qua",
    "trai-cay-nhap-khau",
    "trai-cay-theo-mua",
    "trai-cay-viet",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class ChoHuuCoAPIError(RuntimeError):
    pass


class ChoHuuCoClient:
    """Fetch public SSR produce listings from https://chohuuco.vn (robots.txt 404; never touch /login or /checkout)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> ChoHuuCoClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            url = f"{BASE_URL}/c/{cat}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                raise ChoHuuCoAPIError(f"HTTP {resp.status_code} on {url}")
            for block in re.split(r'<div class="product-card"', resp.text)[1:]:
                m_a = re.search(r'<a href="(/p/[^"]+)" class="pc-name">([^<]+)</a>', block)
                if not m_a:
                    continue
                path, raw_name = m_a.group(1).strip(), m_a.group(2)
                if path in seen:
                    continue
                m_p = re.search(r'<span class="pc-now">([\d.,]+)', block)
                price = int(re.sub(r"[.,]", "", m_p.group(1))) if m_p else None
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                seen[path] = {
                    "category": cat,
                    "path": path,
                    "name": name,
                    "price": price,
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
