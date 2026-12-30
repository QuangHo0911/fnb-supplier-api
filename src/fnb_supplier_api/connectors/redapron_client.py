from __future__ import annotations

import time
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://redapron.vn"
DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; FnBSupplierBot/1.0)"
SUPPORTED_REGIONS: tuple[str, ...] = ("HCM", "HAN", "DAD")


class RedapronAPIError(RuntimeError):
    """Raised when the public Haravan catalog API at redapron.vn fails or returns invalid JSON."""


def normalize_region_code(region: str) -> str:
    code = (region or "").strip().upper()
    if code in ("HN", "HAN", "HANOI"):
        return "HAN"
    if code in ("HCM", "HCMC", "SG", "SGN"):
        return "HCM"
    if code in ("DN", "DAD", "DANANG"):
        return "DAD"
    raise RedapronAPIError(f"Unsupported region code for redapron: {region!r} (expected HAN, HCM, DAD)")


class RedapronClient:
    """Polite client for the public Haravan /collections/all/products.json endpoint at https://redapron.vn."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        delay_sec: float = 0.55,
        timeout_sec: float = 30.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if delay_sec < 0:
            raise ValueError("delay_sec must be >= 0")
        self.base_url = base_url.rstrip("/")
        self.delay_sec = delay_sec
        self.max_retries = max_retries
        self._last_request_at = 0.0
        self._client = httpx.Client(
            timeout=timeout_sec,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> RedapronClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _throttle(self) -> None:
        if self.delay_sec <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self.delay_sec:
            time.sleep(self.delay_sec - elapsed)

    def _get_page(self, page: int, limit: int = 50) -> list[dict[str, Any]]:
        url = f"{self.base_url}/collections/all/products.json"
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self._client.get(url, params={"limit": limit, "page": page})
                self._last_request_at = time.monotonic()
            except httpx.HTTPError as exc:
                last_err = exc
                time.sleep(min(2.0 * attempt, 5.0))
                continue
            if resp.status_code != 200:
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(min(2.0 * attempt, 5.0))
                    continue
                raise RedapronAPIError(f"HTTP {resp.status_code} fetching {url}?page={page}")
            try:
                payload = resp.json()
            except ValueError as exc:
                raise RedapronAPIError(f"Invalid JSON from {url}?page={page}: {exc}") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("products"), list):
                raise RedapronAPIError(f"Unexpected payload shape from {url}?page={page}")
            return payload["products"]
        raise RedapronAPIError(f"Failed fetching {url}?page={page}: {last_err}")

    def fetch_all_products(self, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        items: list[dict[str, Any]] = []
        seen_ids: set[int] = set()
        page = 1
        page_size = min(50, limit) if limit else 50
        while True:
            batch = self._get_page(page, limit=page_size)
            if not batch:
                break
            for prod in batch:
                pid = int(prod["id"])
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    items.append(prod)
                    if limit is not None and len(items) >= limit:
                        return len(items), items
            if len(batch) < page_size:
                break
            page += 1
        return len(items), items

    def fetch_region_products(self, region: str, *, limit: int | None = None) -> tuple[int, list[dict[str, Any]]]:
        normalize_region_code(region)
        return self.fetch_all_products(limit=limit)
