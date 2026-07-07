"""Tests for sendBeacon body recovery (the AEP /ee/.../collect false-negative fix).

Background: alloy sends link clicks to /ee/.../v1/collect via navigator.sendBeacon(url, Blob).
Chromium hides the Blob body from Playwright (post_data AND post_data_buffer are both None), so the
interaction was invisible. An in-page hook (services.audit_sendbeacon_hook) captures the payload; the
capture path merges the readable body so the interaction is counted. Adobe Analytics never had this
problem (its event id is in the URL query).
"""
import json

import pytest

from services.audit_sendbeacon_hook import SENDBEACON_CAPTURE_GLOBAL
from services.interaction_probes.beacon_capture import capture_tracking_during

EE_URL = "https://adobedc.demdex.net/ee/ind1/v1/collect?configId=abc"


def _linkclick_body():
    return json.dumps({"events": [{"xdm": {"eventType": "web.webinteraction.linkClicks"}}]})


class _FakePage:
    """Minimal page double: no network events; serves canned sendBeacon capture entries via evaluate."""

    def __init__(self, sendbeacon_entries):
        self._sb = list(sendbeacon_entries)

    def on(self, *a, **k):
        pass

    def remove_listener(self, *a, **k):
        pass

    async def evaluate(self, script, *args):
        s = str(script)
        if "__healProofResyncLayers" in s:
            return None
        if "__healProofPushes" in s:
            return []
        if "__aepSendBeaconCapture && window.__aepSendBeaconCapture.length" in s:
            return len(self._sb)  # "before" snapshot; new entries appear after the action below
        if "slice(n)" in s:
            n = args[0] if args else 0
            return self._sb[n:]
        return None


class _BrokenPage:
    """Page double whose JS bridge is unavailable (e.g. closed/navigating page)."""

    def on(self, *a, **k):
        pass

    def remove_listener(self, *a, **k):
        pass

    async def evaluate(self, *a, **k):
        raise RuntimeError("execution context was destroyed")


async def test_capture_merges_readable_sendbeacon_link_click():
    # Three sendBeacon calls arrive DURING the action: a real AEP link click (recovered + counted),
    # a non-analytics asset (filtered by is_tracking_request), and an empty body (skipped).
    page = _FakePage([])  # before-snapshot = 0

    async def action():
        page._sb = [
            {"url": EE_URL, "body": _linkclick_body()},
            {"url": "https://cdn.example.com/app.js", "body": "irrelevant"},
            {"url": EE_URL, "body": ""},
        ]

    result = await capture_tracking_during(page, action, settle_seconds=0)
    assert result.interaction_count == 1
    assert len(result.beacons) == 1
    assert result.beacons[0].url == EE_URL


async def test_capture_without_hook_is_unchanged():
    # No sendBeacon entries and no network beacons -> empty result, no crash (non-audit pages).
    page = _FakePage([])

    async def action():
        pass

    result = await capture_tracking_during(page, action, settle_seconds=0)
    assert result.tracking_count == 0
    assert result.interaction_count == 0


async def test_capture_survives_sendbeacon_read_failure():
    # If the JS bridge raises, capture must not crash; it just yields no merged beacons.
    async def action():
        pass

    result = await capture_tracking_during(_BrokenPage(), action, settle_seconds=0)
    assert result.tracking_count == 0


class _FakeContext:
    def __init__(self):
        self.init_scripts = []

    async def new_page(self):
        return None

    async def add_init_script(self, script):
        self.init_scripts.append(script)


class _FakeBrowser:
    def __init__(self):
        self.context = _FakeContext()

    async def new_context(self, **kwargs):
        return self.context


class _EvalPage:
    """Page double returning canned window.__aepSendBeaconCapture entries from evaluate()."""

    def __init__(self, entries):
        self._entries = entries

    async def evaluate(self, script, *args):
        return self._entries


async def test_cta_engine_recovers_sendbeacon_aep_hits():
    # The CTA-button engine's separate capture loop must also recover sendBeacon /collect link-clicks.
    from services.cta_tracking_engine import _read_sendbeacon_aep_hits

    linkclick = json.dumps({"events": [{"xdm": {
        "eventType": "web.webinteraction.linkClicks",
        "web": {"webInteraction": {"linkClicks": {"value": 1}, "name": "CTA"}},
    }}]})
    page = _EvalPage([
        {"url": "https://smetrics.brand.com/ee/ind1/v1/collect", "body": linkclick, "t": 1_000_000},
        {"url": "https://cdn.brand.com/app.js", "body": "irrelevant", "t": 1_000_000},   # not AEP
        {"url": "https://smetrics.brand.com/ee/ind1/v1/collect", "body": "{}", "t": 5},  # out of window
    ])
    hits = await _read_sendbeacon_aep_hits(page, t0=999.0, t1=1001.0)  # first entry ts = 1_000_000/1000 = 1000.0
    assert len(hits) == 1
    assert hits[0]["url"].endswith("/ee/ind1/v1/collect")
    assert hits[0]["event_type"] == "web.webinteraction.linkClicks"
    assert hits[0]["via_sendbeacon"] is True


async def test_cta_engine_sendbeacon_read_survives_failure():
    from services.cta_tracking_engine import _read_sendbeacon_aep_hits

    class _Broken:
        async def evaluate(self, *a, **k):
            raise RuntimeError("no execution context")

    assert await _read_sendbeacon_aep_hits(_Broken(), 0.0, 1.0) == []


async def test_new_audit_context_installs_sendbeacon_hook(monkeypatch):
    # The shared audit context factory must install the sendBeacon hook (before any page script runs).
    monkeypatch.setenv("AUDIT_PLAYWRIGHT_STEALTH", "false")  # skip stealth coupling in the test
    from services.playwright_audit_browser import new_audit_browser_context

    browser = _FakeBrowser()
    context = await new_audit_browser_context(browser)
    joined = "\n".join(context.init_scripts)
    assert SENDBEACON_CAPTURE_GLOBAL in joined
    assert "navigator.sendBeacon" in joined
