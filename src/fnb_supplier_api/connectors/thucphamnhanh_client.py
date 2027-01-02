from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

THUCPHAMNHANH_BASE_URL = "https://thucphamnhanh.com"
PRODUCE_CATS: tuple[str, ...] = ("rau-cu-qua", "trai-cay", "nam")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class ThucPhamNhanhAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed Flatsome WooCommerce HTML."""


def parse_product_cards(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(r'class="box-text box-text-products">(.*?)(?=class="box-text box-text-products">|</ul>|</main>)', page_html, re.S):
        b = m.group(1)
        ma = re.search(r'<a\s+href="(https://thucphamnhanh\.com/[^"]+/)"[^>]*woocommerce-loop-product__link[^>]*>(.*?)</a>', b, re.S)
        if not ma:
            continue
        url = ma.group(1).strip()
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ma.group(2)))).strip()
        mp = re.search(r"<bdi>([\d.,]+).*?</bdi>([^<]*)", b, re.S)
        price = int(mp.group(1).replace(".", "").replace(",", "")) if mp else None
        unit_tail = html.unescape(mp.group(2)).strip() if mp else ""
        out.append({"category": cat_slug, "name": name, "url": url, "price": price, "unit_tail": unit_tail})
    return out


class ThucPhamNhanhClient:
    """Public SSR HTML client for https://thucphamnhanh.com (HCM, robots.txt allowed)."""

    def __init__(
        self,
        *,
        base_url: str = THUCPHAMNHANH_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.25,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_sec = max(0.0, delay_sec)
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={"Accept": "text/html", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ThucPhamNhanhClient:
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
            raise ThucPhamNhanhAPIError(f"ThucPhamNhanh HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise ThucPhamNhanhAPIError(f"Unsupported region_code for ThucPhamNhanh: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat in PRODUCE_CATS:
            for pg in range(1, 15):
                url = f"{self.base_url}/{cat}/" if pg == 1 else f"{self.base_url}/{cat}/page/{pg}/"
                page = self._get(url)
                cards = parse_product_cards(page, cat)
                new = 0
                for x in cards:
                    if x["url"] not in seen:
                        seen.add(x["url"])
                        items.append(x)
                        new += 1
                        if limit is not None and len(items) >= limit:
                            return len(items), items
                if new == 0 or f"/page/{pg + 1}/" not in page:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        return len(items), items
