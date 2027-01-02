from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://www.happyfruits.vn"
CATEGORIES: tuple[str, ...] = ("/vi/gio-trai-cay", "/vi/hop-qua-trai-cay", "/vi/hoa-trai-cay")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class HappyFruitsAPIError(RuntimeError):
    pass


class HappyFruitsClient:
    """Fetch public fruit gift basket/box listings from http://www.happyfruits.vn (never touches /dat-hang or /order)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> HappyFruitsClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for path in CATEGORIES:
            url = f"{BASE_URL}{path}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                continue
            for pid, raw_name, raw_price in re.findall(
                r'showProduct\((\d+).*?<span class="product_name efruit-vi">([^<]+)</span>.*?class="y-source">([\d.,]+)',
                resp.text,
                re.S,
            ):
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                dk = f"{pid}:{name.lower()}"
                if dk in seen:
                    continue
                digits = re.sub(r"[^\d]", "", raw_price)
                if not digits:
                    continue
                seen[dk] = {
                    "category": path.strip("/").split("/")[-1],
                    "product_id": pid,
                    "name": name,
                    "price": int(digits),
                    "url": url,
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
