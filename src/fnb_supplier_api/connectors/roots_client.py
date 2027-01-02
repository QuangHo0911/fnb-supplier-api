from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

BASE_URL = "https://roots.vn"
CATEGORY_PATH = "/danh-muc/trai-cay-rau-cu"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
MAX_PAGES = 60


class RootsAPIError(RuntimeError):
    pass


class RootsClient:
    """Fetch embedded product JSON arrays from https://roots.vn/danh-muc/trai-cay-rau-cu."""

    def __init__(self, *, timeout_sec: float = 20.0, delay_sec: float = 0.25) -> None:
        self.delay_sec = delay_sec
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; fnb-supplier-api/0.1)", "Accept": "text/html"},
        )

    def __enter__(self) -> RootsClient:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        if region_code.upper() not in SUPPORTED_REGIONS:
            return 0, []
        seen: dict[str, dict[str, Any]] = {}
        for page in range(1, MAX_PAGES + 1):
            url = f"{BASE_URL}{CATEGORY_PATH}" if page == 1 else f"{BASE_URL}{CATEGORY_PATH}?page={page}"
            resp = self._client.get(url)
            if resp.status_code != 200:
                raise RootsAPIError(f"HTTP {resp.status_code} on {url}")
            m = re.search(r'(\[\{"id":\d+,"MaNoiBo":.*?\}\])', resp.text, re.S)
            if not m:
                break
            arr = json.loads(m.group(1))
            if not isinstance(arr, list) or not arr:
                break
            new_in_page = 0
            for p in arr:
                pid = str(p.get("id") or "").strip()
                if not pid or pid in seen:
                    continue
                seen[pid] = p
                new_in_page += 1
                if limit is not None and len(seen) >= limit:
                    items = list(seen.values())
                    return len(items), items
            if new_in_page == 0 or len(arr) < 40:
                break
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        items = list(seen.values())
        return len(items), items
