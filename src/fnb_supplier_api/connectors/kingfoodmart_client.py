from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any

import httpx

BASE_URL = "https://kingfoodmart.com"
CATEGORIES: tuple[str, ...] = ("rau-cu-qua", "trai-cay")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES_PER_CAT = 60


class KingFoodMartAPIError(RuntimeError):
    pass


class KingFoodMartClient:
    """Fetch public produce catalog from Next.js __NEXT_DATA__ on https://kingfoodmart.com."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)",
                "Accept": "text/html,application/xhtml+xml",
            },
        )

    def __enter__(self) -> KingFoodMartClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _parse_next_data(self, html_text: str) -> list[dict[str, Any]]:
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html_text, re.S)
        if not m:
            return []
        data = json.loads(m.group(1))
        props = (data.get("props") or {}).get("pageProps") or {}
        cat_data = props.get("categoryData") or {}
        products = cat_data.get("products") or []
        return products if isinstance(products, list) else []

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for cat in CATEGORIES:
            for page in range(1, MAX_PAGES_PER_CAT + 1):
                url = f"{BASE_URL}/{cat}?page={page}"
                resp = self._client.get(url)
                if resp.status_code != 200:
                    raise KingFoodMartAPIError(f"HTTP {resp.status_code} on {url}")
                products = self._parse_next_data(resp.text)
                if not products:
                    break
                new_in_page = 0
                for p in products:
                    pid = str(p.get("id") or "").strip()
                    slug = str(p.get("slug") or "").strip()
                    if not pid or pid in seen:
                        continue
                    seen[pid] = {
                        "category": cat,
                        "id": pid,
                        "name": p.get("name"),
                        "slug": slug,
                        "originalPrice": p.get("originalPrice"),
                        "discountPrice": p.get("discountPrice"),
                        "inStock": p.get("inStock"),
                        "unit": p.get("unit"),
                        "variantLabel": p.get("variantLabel"),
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
