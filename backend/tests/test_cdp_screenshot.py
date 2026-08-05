from __future__ import annotations

import pytest

from core.browser.cdp_screenshot import (
    capture_cdp_screenshot,
    resolve_screenshot_mode,
    should_capture_screenshot,
)


class _FakeTab:
    async def evaluate(self, _script):
        return '{"width": 1280, "height": 720}'

    async def save_screenshot(self, **_kwargs):
        return "ZmFrZQ=="  # "fake" in base64


def test_resolve_screenshot_mode_defaults():
    assert resolve_screenshot_mode(scan_type="deep_scan", enable_screenshots=None) == "failure_only"
    assert resolve_screenshot_mode(scan_type="page_scan", enable_screenshots=None) == "disabled"
    assert resolve_screenshot_mode(scan_type="deep_scan", enable_screenshots=True) == "always"
    assert resolve_screenshot_mode(scan_type="deep_scan", enable_screenshots=False) == "disabled"


def test_should_capture_screenshot():
    assert should_capture_screenshot(mode="always", status="PASS") is True
    assert should_capture_screenshot(mode="failure_only", status="FAIL") is True
    assert should_capture_screenshot(mode="failure_only", status="PASS") is False


@pytest.mark.asyncio
async def test_capture_cdp_screenshot_disabled_returns_none():
    out = await capture_cdp_screenshot(_FakeTab(), mode="disabled", status="FAIL")
    assert out is None


@pytest.mark.asyncio
async def test_capture_cdp_screenshot_returns_metadata():
    out = await capture_cdp_screenshot(_FakeTab(), mode="always", status="PASS")
    assert out["captured"] is True
    assert out["mime_type"] == "image/png"
    assert out["width"] == 1280
