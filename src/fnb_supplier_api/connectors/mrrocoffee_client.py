from __future__ import annotations

import time
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://mrrocoffee.vn"
DEFAULT_TIMEOUT_SEC = 25.0
DEFAULT_PAGE_SIZE = 50
DEFAULT_MAX_RETRIES = 3
SUPPORTED_REGIONS: tuple[str, ...] = ("DAD",)


class MrrocoffeeAPIError(RuntimeError):
    """Raised when the public Mr.Ro Coffee Haravan /collections/all/products.json API fails or returns malformed data."""


class MrrocoffeeClient:
    """Polite public Haravan JSON client for https://mrrocoffee.vn (Đà Nẵng)."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        delay_sec: float = 0.5,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.delay_sec = max(0.0, delay_sec)
        self.max_retries = max(1, max_retries)
        self._last_req_at = 0.0
        self._client = httpx.Client(
            timeout=timeout_sec,
            follow_redirects=True,
            transport=transport,
            headers={
                "User-Agent": "fnb-supplier-api/0.1 (+public-catalog-sync)",
                "Accept": "application/json",
            },
        )

    def __enter__(self) -> MrrocoffeeClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_req_at
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)
        self._last_req_at = time.monotonic()

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self._client.get(url, params=params)
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt == self.max_retries:
                    break
                time.sleep(min(2.0 * attempt, 5.0))
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                time.sleep(min(2.0 * attempt, 6.0))
                continue
            if resp.status_code != 200:
                raise MrrocoffeeAPIError(f"HTTP {resp.status_code} for {url} params={params}")
            try:
                return resp.json()
            except ValueError as exc:
                raise MrrocoffeeAPIError(f"Invalid JSON for {url}: {exc}") from exc
        raise MrrocoffeeAPIError(f"Request failed after {self.max_retries} attempts for {url}: {last_exc}")

    def fetch_region_products(
        self,
        region_code: str,
        *,
        limit: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Mr.Ro Coffee operates its roastery/warehouse in Đà Nẵng (DAD)."""
        rc = region_code.strip().upper()
        if rc in ("HCM", "HN", "HAN"):
            return 0, []
        if rc != "DAD":
            raise MrrocoffeeAPIError(f"Unsupported region_code for Mr.Ro Coffee: {region_code!r}")

        items: list[dict[str, Any]] = []
        page = 1
        while True:
            per_page = DEFAULT_PAGE_SIZE
            if limit is not None:
                rem = limit - len(items)
                if rem <= 0:
                    break
                per_page = min(DEFAULT_PAGE_SIZE, rem)
            data = self._get_json("/collections/all/products.json", {"limit": per_page, "page": page})
            if not isinstance(data, dict) or not isinstance(data.get("products"), list):
                raise MrrocoffeeAPIError(f"Malformed /collections/all/products.json payload on page {page}")
            batch = data["products"]
            if not batch:
                break
            for row in batch:
                if not isinstance(row, dict) or "id" not in row:
                    raise MrrocoffeeAPIError(f"Malformed product entry on page {page}")
                items.append(row)
                if limit is not None and len(items) >= limit:
                    break
            if limit is not None and len(items) >= limit:
                break
            if len(batch) < per_page:
                break
            page += 1
        return len(items), items
