"""Phase 4 — the real Playwright AEP proof driver, exercised with a FAKE page (no Chromium).

The driver's two browser-touching seams (per-trigger DOM actions + request capture) are
injectable; here a fake page emits canned Edge requests so the navigate→interact→capture→shape
and negative-control composition are tested without launching a browser.
"""

from __future__ import annotations

import json

import pytest

from core.heal.aep.plan import build_aep_heal_plan
from core.heal.aep.proof_driver import build_aep_proof_driver, verify_aep_heal

EDGE = "https://x.adobedc.net/ee/v2/interact"


def _edge_post(event_type="web.webinteraction.linkClicks", correlation=None, tenant="_xerago"):
    xdm = {"eventType": event_type, "web": {"webInteraction": {"name": "x"}}}
    if correlation is not None:
        xdm[tenant] = {"healCorrelationId": correlation}
    return json.dumps({"events": [{"xdm": xdm}]})


class FakeRequest:
    def __init__(self, url, post_data, method="POST"):
        self.url = url
        self.post_data = post_data
        self.method = method


class FakeResponse:
    """Fake Playwright Response with an ASYNC ``body()`` (matches the real API)."""

    def __init__(self, url, status=200, body=""):
        self.url = url
        self.status = status
        self._body = body

    async def body(self):
        if self._body is None:
            raise RuntimeError("no body")  # e.g. a 204 sendBeacon reply -> UNKNOWN
        return self._body.encode("utf-8") if isinstance(self._body, str) else self._body


class FakePage:
    def __init__(self, url="", click_emit=None):
        self.url = url
        self._handlers = []
        self._response_handlers = []
        self.goto_calls = []
        self.reloaded = 0
        self.click_emit = click_emit
        self.last_click_selector = None

    async def goto(self, url, **_kw):
        self.goto_calls.append(url)
        self.url = url

    async def wait_for_load_state(self, *_a, **_kw):
        return None

    async def reload(self, **_kw):
        self.reloaded += 1

    def on(self, event, cb):
        if event == "request":
            self._handlers.append(cb)
        elif event == "response":
            self._response_handlers.append(cb)

    def remove_listener(self, event, cb):
        if cb in self._handlers:
            self._handlers.remove(cb)
        if cb in self._response_handlers:
            self._response_handlers.remove(cb)

    async def evaluate(self, *_a, **_kw):
        return None

    async def click(self, *_a, **_kw):
        if _a:
            self.last_click_selector = _a[0]
        if self.click_emit is not None:
            self.emit(self.click_emit)

    async def hover(self, *_a, **_kw):
        return None

    def emit(self, req):
        for cb in list(self._handlers):
            cb(req)

    def emit_response(self, resp):
        for cb in list(self._response_handlers):
            cb(resp)


def _payload(**kw):
    base = {"url": "https://site.com", "trigger": "click", "_correlation_id": "heal-1",
            "interaction_filter_key": "aep_button_click_tracking",
            "expected_event_type": "web.webinteraction.linkClicks"}
    base.update(kw)
    return base


async def test_driver_captures_aep_beacon():
    page = FakePage(url="https://site.com")

    async def emit(p, _payload):
        p.emit(FakeRequest(EDGE, _edge_post(correlation="heal-1")))

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, actions={"click": emit})
    out = await driver(_payload())
    assert len(out["beacons"]) == 1
    assert out["beacons"][0]["url"] == EDGE


async def test_default_capture_reads_edge_receipt_after_settle():
    # Regression for the 2026-07-05 fix: a SYNC response handler stashes the response and the
    # body is read after settle — an async handler lost the receipt (edge_receipt_seen=false live).
    from core.heal.aep.proof_driver import _default_capture

    page = FakePage(url="https://site.com")
    accepted_body = json.dumps({"handle": [{"type": "identity:result"}]})

    async def action():
        page.emit(FakeRequest(EDGE, _edge_post(correlation="heal-1")))
        page.emit_response(FakeResponse(EDGE, status=200, body=accepted_body))
        page.emit_response(FakeResponse("https://google.com/collect", status=204, body=None))  # non-AEP, ignored

    captured = await _default_capture(page, action, settle_seconds=0)
    assert len(captured["beacons"]) == 1
    assert len(captured["responses"]) == 1  # only the AEP response
    receipt = captured["responses"][0]
    assert receipt["url"] == EDGE
    assert receipt["status"] == 200
    assert "identity:result" in receipt["body"]


async def test_default_capture_unreadable_body_is_unknown_not_crash():
    # A 204 sendBeacon reply with no body -> recorded with body=None (UNKNOWN), never raises.
    from core.heal.aep.proof_driver import _default_capture

    page = FakePage(url="https://site.com")

    async def action():
        page.emit_response(FakeResponse(EDGE, status=204, body=None))

    captured = await _default_capture(page, action, settle_seconds=0)
    assert captured["responses"] == [{"url": EDGE, "status": 204, "body": None}]


async def test_driver_filters_non_aep_requests():
    page = FakePage(url="https://site.com")

    async def emit(p, _payload):
        p.emit(FakeRequest("https://google.com/pagead/interaction/", "{}"))
        p.emit(FakeRequest(EDGE, _edge_post(correlation="heal-1")))

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, actions={"click": emit})
    out = await driver(_payload())
    assert len(out["beacons"]) == 1


async def test_driver_action_error_is_isolated():
    page = FakePage(url="https://site.com")

    async def boom(_p, _payload):
        raise RuntimeError("missing selector")

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, actions={"click": boom})
    out = await driver(_payload())
    assert out["beacons"] == []  # did not crash


async def test_driver_navigates_only_when_url_differs():
    page = FakePage(url="https://old.com")

    async def noop(_p, _payload):
        return None

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=True, actions={"click": noop})
    await driver(_payload(url="https://new.com/x"))
    assert "https://new.com/x" in page.goto_calls

    page2 = FakePage(url="https://site.com/p")
    driver2 = build_aep_proof_driver(page2, settle_seconds=0, navigate=True, actions={"click": noop})
    await driver2(_payload(url="https://site.com/p"))
    assert page2.goto_calls == []  # already there -> no navigation


async def test_negative_control_flags_uncorrelated_interaction():
    page = FakePage(url="https://site.com")

    async def control(p, _payload):
        p.emit(FakeRequest(EDGE, _edge_post(correlation=None)))  # linkClicks w/o our id

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, control_action=control)
    out = await driver(_payload(_control=True))
    assert out["fired_filters"] == ["link_interaction"]


async def test_negative_control_clean_for_correlated_and_pageview():
    page = FakePage(url="https://site.com")

    async def control(p, _payload):
        p.emit(FakeRequest(EDGE, _edge_post(correlation="heal-1")))  # our healed rule -> ok
        p.emit(FakeRequest(EDGE, _edge_post(event_type="web.webpagedetails.pageViews")))  # page view excluded

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, control_action=control)
    out = await driver(_payload(_control=True))
    assert out["fired_filters"] == []


async def test_verify_aep_heal_passes_when_correlated_beacon_fires():
    # Default "click" action -> page.click(); make the fake page emit a correlated beacon on click.
    page = FakePage(url="https://site.com", click_emit=FakeRequest(EDGE, _edge_post(correlation="heal-1")))
    plan = build_aep_heal_plan(None, {"scenario_ids": ["aep_button_click_tracking"]})
    out = await verify_aep_heal(page, plan, url="https://site.com", correlation_id="heal-1", settle_seconds=0, retry_delay_s=0)
    assert out["proof"]["all_pass"] is True
    assert out["negative_control"]["ok"] is True
    assert out["proof"]["summary"]["PASS"] == 1


async def test_gestureswipe_trigger_uses_pointer_swipe_not_click():
    page = FakePage(url="https://site.com")
    page.last_evaluate = None

    async def capture_fn(_page, do, *, settle_seconds):
        await do()
        return {"beacons": [], "responses": []}

    original_evaluate = page.evaluate

    async def tracking_evaluate(*args, **kwargs):
        page.last_evaluate = args
        return await original_evaluate(*args, **kwargs)

    page.evaluate = tracking_evaluate
    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, capture=capture_fn)
    await driver(_payload(trigger="gestureswipe", element_selector=".swiper"))
    assert page.last_click_selector is None
    assert page.last_evaluate is not None
    source = page.last_evaluate[0] if page.last_evaluate else ""
    assert "pointerdown" in source
    assert "pointerup" in source


async def test_filterselect_trigger_uses_filter_selector_when_row_selector_missing():
    page = FakePage(url="https://site.com")

    async def capture_fn(_page, do, *, settle_seconds):
        await do()
        return {"beacons": [], "responses": []}

    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False, capture=capture_fn)
    await driver(_payload(trigger="filterselect", element_selector=""))
    assert page.last_click_selector is not None
    assert "[data-filter]" in page.last_click_selector
