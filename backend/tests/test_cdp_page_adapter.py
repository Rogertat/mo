"""Unit tests for CDP page adapter helpers (no live Chromium)."""

from __future__ import annotations

import json

import pytest

from core.browser.cdp_page_adapter import (
    CdpPageAdapter,
    _RequestLike,
    _decode_nodriver_deep_value,
    _parse_evaluate_result,
    coerce_evaluate_object,
)


class _FakeTab:
    def __init__(self) -> None:
        self.calls = []
        self.handlers = {}
        self.url = "https://example.com/"
        self.next_result = {"ok": True}
        self.json_payload = {"ok": True, "hasAlloy": True}
        self.simulate_deep_object = False

    async def evaluate(self, script: str):
        self.calls.append(("evaluate", script))
        if "document.querySelector" in script and "getBoundingClientRect" in script:
            return True
        if "JSON.stringify" in script:
            # Simulate nodriver deep-serializing the JSON string as a plain str,
            # or (regression) as object entry lists when stringify is skipped.
            if self.simulate_deep_object:
                return [
                    ["hasAlloy", True],
                    ["hasAlloyNS", False],
                    ["hasSatellite", True],
                ]
            return json.dumps(self.json_payload)
        if script.startswith("(") and ")(" in script:
            return "wrapped"
        return self.next_result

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
    assert result == {"ok": True, "hasAlloy": True}
    assert any("JSON.stringify" in str(c[1]) for c in tab.calls if c[0] == "evaluate")
    assert any("#cta" in str(c[1]) or '"#cta"' in str(c[1]) for c in tab.calls if c[0] == "evaluate")


@pytest.mark.asyncio
async def test_evaluate_invokes_zero_arg_arrow():
    from core.browser.cdp_page_adapter import _normalize_js_for_nodriver

    normalized = _normalize_js_for_nodriver("() => ({ hasS: true })")
    assert normalized.startswith("(")
    assert normalized.endswith(")()")


@pytest.mark.asyncio
async def test_evaluate_decodes_json_object_for_alloy_signals():
    tab = _FakeTab()
    tab.json_payload = {
        "hasAlloy": True,
        "hasAlloyNS": True,
        "hasSatellite": False,
        "hasGoogleTagManager": True,
    }
    page = CdpPageAdapter(tab)
    result = await page.evaluate("() => ({ hasAlloy: true })")
    assert isinstance(result, dict)
    assert result["hasAlloy"] is True
    assert result["hasAlloyNS"] is True


@pytest.mark.asyncio
async def test_evaluate_fallback_decodes_deep_serialized_object_list():
    tab = _FakeTab()
    tab.simulate_deep_object = True
    page = CdpPageAdapter(tab)
    result = await page.evaluate("() => ({ hasAlloy: true })")
    assert result == {
        "hasAlloy": True,
        "hasAlloyNS": False,
        "hasSatellite": True,
    }


def test_decode_nodriver_deep_value_object_entries():
    raw = [
        ["hasAlloy", True],
        ["nested", [["a", 1], ["b", False]]],
        ["scripts", ["a.js", "b.js"]],
    ]
    assert _decode_nodriver_deep_value(raw) == {
        "hasAlloy": True,
        "nested": {"a": 1, "b": False},
        "scripts": ["a.js", "b.js"],
    }


def test_parse_evaluate_result_and_coerce():
    assert _parse_evaluate_result('{"hasAlloy": true}') == {"hasAlloy": True}
    assert coerce_evaluate_object([["hasAlloy", True]]) == {"hasAlloy": True}
    assert coerce_evaluate_object(["not", "pairs"]) == {}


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
