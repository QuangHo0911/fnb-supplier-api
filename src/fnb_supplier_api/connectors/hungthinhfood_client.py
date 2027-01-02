from __future__ import annotations

import html
import re
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

HUNGTHINHFOOD_BASE_URL = "https://hungthinhfood.com"
HUNGTHINHFOOD_PRICE_PAGE = f"{HUNGTHINHFOOD_BASE_URL}/bang-gia"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class HungThinhFoodAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed /bang-gia HTML table."""


def parse_bang_gia_html(page_html: str) -> list[dict[str, Any]]:
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", page_html, re.S | re.I)
    items: list[dict[str, Any]] = []
    cur_cat = ""
    for tr in rows:
        ths = re.findall(r"<th[^>]*>(.*?)</th>", tr, re.S | re.I)
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
        if ths and not tds:
            txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ths[0]))).strip()
            if txt.lower() not in ("mặt hàng", ""):
                cur_cat = txt
            continue
        if ths and tds:
            name = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ths[0]))).strip()
            cells = [html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip() for c in tds]
            m_href = re.search(r'href="([^"]+)"', ths[0])
            href = m_href.group(1) if m_href else ""
            if not name:
                continue
            items.append(
                {
                    "category": cur_cat,
                    "name": name,
                    "unit_raw": cells[0] if len(cells) > 0 else "",
                    "price_raw": cells[1] if len(cells) > 1 else "",
                    "retail_price_raw": cells[2] if len(cells) > 2 else "",
                    "href": href,
                }
            )
    return items


class HungThinhFoodClient:
    """Public SSR HTML client for https://hungthinhfood.com/bang-gia (respects robots.txt Disallow: /api/)."""

    def __init__(
        self,
        *,
        base_url: str = HUNGTHINHFOOD_BASE_URL,
        timeout_sec: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.price_url = f"{self.base_url}/bang-gia"
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={"Accept": "text/html", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> HungThinhFoodClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get_html(self) -> str:
        resp = self._client.get(self.price_url)
        if resp.status_code != 200:
            raise HungThinhFoodAPIError(f"HungThinhFood HTTP {resp.status_code} for {self.price_url}: {resp.text[:200]}")
        return resp.text

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise HungThinhFoodAPIError(f"Unsupported region_code for HungThinhFood: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        items = parse_bang_gia_html(self._get_html())
        if not items:
            raise HungThinhFoodAPIError("No table rows parsed from /bang-gia.")
        total = len(items)
        return total, (items[:limit] if limit is not None else items)
