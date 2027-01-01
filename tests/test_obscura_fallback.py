from __future__ import annotations

import sys

import pytest

from fnb_supplier_api.connectors.obscura_fallback import (
    FallbackResponse,
    ObscuraFallbackError,
    ObscuraFetcher,
    should_trigger_obscura_fallback,
)


def test_should_trigger_obscura_fallback_rules() -> None:
    assert should_trigger_obscura_fallback(200, "text/html; charset=utf-8") is True
    assert should_trigger_obscura_fallback(403, "text/html") is True
    assert should_trigger_obscura_fallback(503, "text/html") is True
    assert should_trigger_obscura_fallback(200, "application/json") is False
    assert should_trigger_obscura_fallback(429, "application/json") is False
    assert should_trigger_obscura_fallback(404, "text/html") is False
    assert should_trigger_obscura_fallback(500, "text/plain") is False


def test_fallback_response_json_parsing() -> None:
    ok = FallbackResponse(url="https://example.com", status_code=200, headers={}, text='[{"id": 1}]')
    assert ok.json() == [{"id": 1}]

    bad = FallbackResponse(url="https://example.com", status_code=200, headers={}, text="<html>not json</html>")
    with pytest.raises(ObscuraFallbackError, match="Invalid JSON"):
        bad.json()


def test_obscura_fetcher_fails_loudly_when_playwright_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    fetcher = ObscuraFetcher(cdp_url="http://127.0.0.1:9222")
    with pytest.raises(ObscuraFallbackError, match="playwright is not installed"):
        fetcher.fetch("https://example.com/api", params={"page": 1})
