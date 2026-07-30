"""Unit tests for CDP page adapter helpers (no live Chromium)."""

from __future__ import annotations

import asyncio

import pytest

from core.browser.cdp_page_adapter import CdpPageAdapter, _RequestLike


class _FakeTab:
    def __init__(self) -> None:
        self.calls = []
        self.handlers = {}
        self.url = "https://example.com/"

    async def evaluate(self, script: str):
        self.calls.append(("evaluate", script))
        if "document.querySelector" in script and "getBoundingClientRect" in script:
            return True
        if script.startswith("(") and ")(" in script:
            return "wrapped"
        return {"ok": True}

    async def send(self, *_args, **_kwargs):
        self.calls.append(("send", _args, _kwargs))

    async def get(self, url: str):
        self.url = url
        self.calls.append(("get", url))

    def add_handler(self, event_type, handler):
        self.handlers[event_type] = handler


@pytest.mark.asyncio
async def test_evaluate_wraps_playwright_style_arg():
    tab = _FakeTab()
    page = CdpPageAdapter(tab)
    result = await page.evaluate("(sel) => sel", "#cta")
    assert result == "wrapped"
    assert any("(#cta)" in str(c[1]) or '"#cta"' in str(c[1]) for c in tab.calls if c[0] == "evaluate")


@pytest.mark.asyncio
async def test_evaluate_invokes_zero_arg_arrow():
    from core.browser.cdp_page_adapter import _normalize_js_for_nodriver

    normalized = _normalize_js_for_nodriver("() => ({ hasS: true })")
    assert normalized.startswith("(")
    assert normalized.endswith(")()")


@pytest.mark.asyncio
async def test_request_handler_receives_request_like():
    tab = _FakeTab()
    page = CdpPageAdapter(tab)
    seen = []

    def on_request(req):
        seen.append(req.url)

    page.on("request", on_request)
    page._dispatch(page._request_handlers, _RequestLike(url="https://example.com/b/ss/x"))
    assert seen == ["https://example.com/b/ss/x"]


@pytest.mark.asyncio
async def test_wait_for_timeout():
    page = CdpPageAdapter(_FakeTab())
    await page.wait_for_timeout(10)
