from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

DALATFARM_BASE_URL = "https://dalatfarm.net"
CATEGORIES: tuple[str, ...] = (
    "https://dalatfarm.net/rau-cu-qua-tuoi/",
    "https://dalatfarm.net/rau-cu-qua-sach/",
    "https://dalatfarm.net/rau-cu-qua-say/",
)
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class DalatFarmAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed WooCommerce HTML listing."""


def parse_dalatfarm_cards(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(r'class="product-info[^"]*">(.*?)(?=class="product-info|</ul>|</main>)', page_html, re.S):
        b = m.group(1)
        ma = re.search(r'<a\s+href="(https://dalatfarm\.net/san-pham/[^"]+/)"[^>]*>(.*?)</a>', b, re.S)
        if not ma:
            continue
        url = ma.group(1).strip()
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ma.group(2)))).strip()
        mp = re.search(r"<bdi>([\d.,]+)", b)
        price = int(mp.group(1).replace(".", "").replace(",", "")) if mp else None
        out.append({"category": cat_slug, "name": name, "url": url, "price": price})
    return out


class DalatFarmClient:
    """Public SSR HTML client for https://dalatfarm.net (HCM, robots.txt allowed)."""

    def __init__(
        self,
        *,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.25,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.delay_sec = max(0.0, delay_sec)
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={"Accept": "text/html", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> DalatFarmClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get(self, url: str) -> str:
        resp = self._client.get(url)
        if resp.status_code != 200:
            raise DalatFarmAPIError(f"DalatFarm HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise DalatFarmAPIError(f"Unsupported region_code for DalatFarm: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat_url in CATEGORIES:
            slug = cat_url.rstrip("/").split("/")[-1]
            for pg in range(1, 15):
                url = cat_url if pg == 1 else f"{cat_url}page/{pg}/"
                page = self._get(url)
                cards = parse_dalatfarm_cards(page, slug)
                new = 0
                for row in cards:
                    if row["url"] not in seen:
                        seen.add(row["url"])
                        items.append(row)
                        new += 1
                        if limit is not None and len(items) >= limit:
                            return len(items), items
                if new == 0 or f"/page/{pg + 1}/" not in page:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        return len(items), items
