from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any
from urllib.parse import urlencode

DEFAULT_OBSCURA_CDP_URL = os.getenv("OBSCURA_CDP_URL", "http://127.0.0.1:9222")
DEFAULT_OBSCURA_CDP_TOKEN = os.getenv("OBSCURA_CDP_TOKEN")


class ObscuraFallbackError(RuntimeError):
    """Raised when the optional Obscura CDP fallback cannot fetch or is not reachable."""


@dataclass(frozen=True)
class FallbackResponse:
    url: str
    status_code: int
    headers: dict[str, str]
    text: str

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except ValueError as exc:
            raise ObscuraFallbackError(f"Invalid JSON from Obscura fallback for {self.url}: {exc}") from exc


def should_trigger_obscura_fallback(status_code: int, content_type: str = "") -> bool:
    """Return True when a response may benefit from JS rendering via Obscura.

    Never triggers on 429 (rate limit), 404 (not found), or 500 (server error).
    Note: Obscura is intended for JS-rendered pages, not bypassing CAPTCHA/anti-bot gates.
    """
    if status_code == 200 and "html" in content_type.lower():
        return True
    if status_code in (403, 503):
        return True
    return False


class ObscuraFetcher:
    """Optional CDP fallback fetcher backed by a local/self-hosted Obscura instance.

    Intended for future supplier websites that require JavaScript rendering.
    Never persists cookies, storage state, or HAR files to disk/Git.
    """

    def __init__(
        self,
        *,
        cdp_url: str = DEFAULT_OBSCURA_CDP_URL,
        cdp_token: str | None = DEFAULT_OBSCURA_CDP_TOKEN,
        timeout_ms: int = 30000,
    ) -> None:
        self.cdp_url = cdp_url.rstrip("/")
        self.cdp_token = cdp_token or None
        self.timeout_ms = timeout_ms

    def fetch(self, url: str, *, params: dict[str, Any] | None = None) -> FallbackResponse:
        target_url = url
        if params:
            sep = "&" if "?" in url else "?"
            target_url = f"{url}{sep}{urlencode(params)}"

        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ObscuraFallbackError(
                "playwright is not installed in this environment. "
                "Install with: uv sync --extra browser"
            ) from exc

        try:
            with sync_playwright() as p:
                connect_kwargs: dict[str, Any] = {"timeout": self.timeout_ms}
                if self.cdp_token:
                    connect_kwargs["headers"] = {"Authorization": f"Bearer {self.cdp_token}"}
                browser = p.chromium.connect_over_cdp(self.cdp_url, **connect_kwargs)
                context = browser.new_context()
                try:
                    page = context.new_page()
                    resp = page.goto(target_url, timeout=self.timeout_ms, wait_until="domcontentloaded")
                    status = resp.status if resp is not None else 0
                    headers = {str(k).lower(): str(v) for k, v in (resp.headers.items() if resp is not None else [])}
                    if resp is not None and "json" in headers.get("content-type", "").lower():
                        text = resp.text()
                    else:
                        text = page.content()
                    return FallbackResponse(url=target_url, status_code=status, headers=headers, text=text)
                finally:
                    context.close()
        except ObscuraFallbackError:
            raise
        except Exception as exc:
            raise ObscuraFallbackError(
                f"Failed to fetch {target_url} via Obscura CDP ({self.cdp_url}): {exc}. "
                "Ensure Obscura is running (e.g. docker run --rm -p 9222:9222 h4ckf0r0day/obscura)."
            ) from exc
