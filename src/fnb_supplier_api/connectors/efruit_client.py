from __future__ import annotations

import html
import re
import time
from typing import Any
import unicodedata

import httpx

BASE_URL = "http://www.efruit.vn"
CATEGORIES: tuple[str, ...] = ("/vi/trai-cay-kg", "/vi/hop-trai-cay")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)


class EFruitAPIError(RuntimeError):
    pass


class EFruitClient:
    """Fetch public fresh-fruit-by-kg and fruit-box listings from http://www.efruit.vn (never touches /dat-hang or /order)."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> EFruitClient:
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
                raise EFruitAPIError(f"HTTP {resp.status_code} on {url}")
            for pid, raw_name, raw_price in re.findall(
                r'showProduct\((\d+).*?<span class="product_name efruit-vi">([^<]+)</span>.*?class="y-source">([\d.,]+)',
                resp.text,
                re.S,
            ):
                key = f"{path}:{pid}"
                name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(raw_name))).strip()
                # Note: page occasionally pairs same modal ID with distinct item name (e.g. "Muối sấy" + "Dâu"); dedupe on (pid, name).
                dedupe_key = f"{pid}:{name.lower()}"
                if dedupe_key in seen:
                    continue
                price = int(re.sub(r"[.,]", "", raw_price))
                seen[dedupe_key] = {
                    "category": path.strip("/").split("/")[-1],
                    "product_id": pid,
                    "slug_key": f"{pid}-{len(seen) + 1}",
                    "name": name,
                    "price": price,
                    "url": url,
                }
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
