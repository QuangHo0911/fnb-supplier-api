from __future__ import annotations

import html
import re
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

PHANPHOITHUCPHAM_BASE_URL = "https://phanphoithucpham.com.vn"
PRODUCE_CATEGORIES: tuple[str, ...] = ("rau-cu-qua", "combo-rau-cu-qua", "trai-cay", "rau-huu-co", "cu-qua-huu-co")
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class PhanPhoiThucPhamAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed HTML listing."""


def parse_category_cards(page_html: str, cat_slug: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in re.finditer(r'<div class="pcard__body">(.*?)</div>\s*</div>', page_html, re.S | re.I):
        b = m.group(1)
        mh = re.search(r'<h3 class="pcard__name"><a href="([^"]+)">(.*?)</a></h3>', b, re.S | re.I)
        if not mh:
            continue
        href = mh.group(1).strip()
        name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mh.group(2)))).strip()
        mp = re.search(r'<div class="pcard__price">(.*?)</div>', b, re.S | re.I)
        ptxt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mp.group(1)))).strip() if mp else ""
        mb = re.search(r"<b>([^<]+)</b>", mp.group(1), re.I) if mp else None
        p_main = html.unescape(mb.group(1)).strip() if mb else ptxt
        out.append({"category": cat_slug, "name": name, "url": href, "price_raw": p_main})
    return out


class PhanPhoiThucPhamClient:
    """Public SSR HTML client for produce categories on https://phanphoithucpham.com.vn (VIFOOD HCM)."""

    def __init__(
        self,
        *,
        base_url: str = PHANPHOITHUCPHAM_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 0.2,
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

    def __enter__(self) -> PhanPhoiThucPhamClient:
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
            raise PhanPhoiThucPhamAPIError(f"PhanPhoiThucPham HTTP {resp.status_code} for {url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise PhanPhoiThucPhamAPIError(f"Unsupported region_code for PhanPhoiThucPham: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        seen: set[str] = set()
        items: list[dict[str, Any]] = []
        for cat in PRODUCE_CATEGORIES:
            for pg in range(1, 15):
                url = f"{self.base_url}/{cat}/" if pg == 1 else f"{self.base_url}/page-{pg}-{cat}/"
                page = self._get(url)
                cards = parse_category_cards(page, cat)
                if not cards:
                    break
                for c in cards:
                    if c["url"] not in seen:
                        seen.add(c["url"])
                        items.append(c)
                        if limit is not None and len(items) >= limit:
                            return len(items), items
                if f"page-{pg + 1}-{cat}/" not in page:
                    break
                if self.delay_sec > 0:
                    time.sleep(self.delay_sec)
        return len(items), items
