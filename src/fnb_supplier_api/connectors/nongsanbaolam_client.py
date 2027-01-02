from __future__ import annotations

import json
import time
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

NONGSANBAOLAM_BASE_URL = "https://nongsanbaolam.vn"
NONGSANBAOLAM_PRODUCTS_API = f"{NONGSANBAOLAM_BASE_URL}/wp-json/wc/store/v1/products"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM",)
DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class NongSanBaoLamAPIError(RuntimeError):
    """Raised on upstream HTTP failure or malformed WooCommerce Store API response."""


def _parse_prefixed_json(text: str) -> list[dict[str, Any]]:
    # nongsanbaolam.vn emits raw PHP source before the JSON array; locate the JSON array start.
    idx = text.find('[{"id":')
    if idx < 0:
        stripped = text.strip()
        if stripped.endswith("[]"):
            return []
        idx = text.find("[")
    if idx < 0:
        raise NongSanBaoLamAPIError("Could not locate JSON array in NongSanBaoLam response.")
    data = json.loads(text[idx:])
    if not isinstance(data, list):
        raise NongSanBaoLamAPIError(f"Unexpected response type {type(data).__name__}.")
    return data


class NongSanBaoLamClient:
    """Public unauthenticated WooCommerce Store API client for https://nongsanbaolam.vn (respects Crawl-delay: 10)."""

    def __init__(
        self,
        *,
        base_url: str = NONGSANBAOLAM_BASE_URL,
        timeout_sec: float = 30.0,
        delay_sec: float = 10.0,
        per_page: int = 100,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.products_url = f"{self.base_url}/wp-json/wc/store/v1/products"
        self.delay_sec = max(0.0, delay_sec)
        self.per_page = max(1, min(100, per_page))
        self._client = httpx.Client(
            timeout=timeout_sec,
            transport=transport,
            follow_redirects=True,
            headers={"Accept": "application/json", "User-Agent": DEFAULT_UA},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> NongSanBaoLamClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1.0, min=1.0, max=8.0),
        retry=retry_if_exception_type((httpx.TransportError, httpx.TimeoutException)),
    )
    def _get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        resp = self._client.get(url, params=params)
        if resp.status_code != 200:
            raise NongSanBaoLamAPIError(f"NongSanBaoLam HTTP {resp.status_code} for {url}: {resp.text[:300]}")
        return resp

    def fetch_region_products(self, region_code: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        rc = region_code.strip().upper()
        if rc not in SUPPORTED_REGIONS:
            raise NongSanBaoLamAPIError(f"Unsupported region_code for NongSanBaoLam: {region_code!r}")
        if limit is not None and limit <= 0:
            return 0, []
        items: list[dict[str, Any]] = []
        seen: set[int] = set()
        page = 1
        while page <= 20:
            resp = self._get(self.products_url, {"per_page": self.per_page, "page": page})
            data = _parse_prefixed_json(resp.text)
            if not data:
                break
            new = 0
            for row in data:
                pid = int(row["id"])
                if pid not in seen:
                    seen.add(pid)
                    items.append(row)
                    new += 1
                    if limit is not None and len(items) >= limit:
                        return len(items), items
            if len(data) < self.per_page or new == 0:
                break
            page += 1
            if self.delay_sec > 0:
                time.sleep(self.delay_sec)
        return len(items), items
