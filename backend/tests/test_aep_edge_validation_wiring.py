"""Fix 1 wiring — the Edge 'delivery receipt' flows driver -> runner and gates PASS behind the flag.

Uses a FAKE page (no Chromium) that emits both a request beacon and Edge responses, so the
navigate->interact->capture(request+response)->classify->PASS/FAIL composition is tested end-to-end.
"""

from __future__ import annotations

import json
import types

from services.aep_heal_plan import build_aep_heal_plan
from services.aep_heal_proof_driver import build_aep_proof_driver, verify_aep_heal

EDGE = "https://x.adobedc.net/ee/v2/interact"


def _edge_post(event_type="web.webinteraction.linkClicks", correlation="heal-1", tenant="_xerago"):
    xdm = {"eventType": event_type, "web": {"webInteraction": {"name": "x"}}}
    if correlation is not None:
        xdm[tenant] = {"healCorrelationId": correlation}
    return json.dumps({"events": [{"xdm": xdm}]})


_ACCEPTED_BODY = {"handle": [{"type": "identity:result", "payload": [{"id": "1"}]}]}
_REJECT_ERRORS_BODY = {"errors": [{"code": "EXEG-0503-422", "title": "Datastream not found"}]}


class FakeRequest:
    def __init__(self, url=EDGE, post_data=None, method="POST"):
        self.url = url
        self.post_data = post_data if post_data is not None else _edge_post()
        self.method = method


class FakeResponse:
    def __init__(self, url=EDGE, status=200, body=None):
        self.url = url
        self.status = status
        self._body = body
        self.request = types.SimpleNamespace(method="POST")

    async def body(self):
        if self._body is None:
            return b""
        if isinstance(self._body, (bytes, bytearray)):
            return bytes(self._body)
        if isinstance(self._body, dict):
            return json.dumps(self._body).encode("utf-8")
        return str(self._body).encode("utf-8")


class FakePage:
    def __init__(self, url="https://site.com", emit_request=None, emit_responses=None):
        self.url = url
        self._req_handlers = []
        self._resp_handlers = []
        self.emit_request = emit_request
        self.emit_responses = list(emit_responses or [])

    async def goto(self, url, **_kw):
        self.url = url

    async def wait_for_load_state(self, *_a, **_kw):
        return None

    async def reload(self, **_kw):
        return None

    def on(self, event, cb):
        if event == "request":
            self._req_handlers.append(cb)
        elif event == "response":
            self._resp_handlers.append(cb)

    def remove_listener(self, event, cb):
        for lst in (self._req_handlers, self._resp_handlers):
            if cb in lst:
                lst.remove(cb)

    async def evaluate(self, *_a, **_kw):
        return None

    async def click(self, *_a, **_kw):
        if self.emit_request is not None:
            for cb in list(self._req_handlers):
                cb(self.emit_request)
        # Response handlers are SYNCHRONOUS (2026-07-05 fix — the driver stashes the response
        # object and reads its body after settle; real Playwright calls sync handlers this way).
        for resp in self.emit_responses:
            for cb in list(self._resp_handlers):
                cb(resp)

    async def hover(self, *_a, **_kw):
        return None


def _payload(**kw):
    base = {"url": "https://site.com", "trigger": "click", "_correlation_id": "heal-1",
            "interaction_filter_key": "aep_button_click_tracking",
            "expected_event_type": "web.webinteraction.linkClicks"}
    base.update(kw)
    return base


# ---- driver-level: the receipt summary is produced ------------------------------------------ #

async def test_driver_emits_edge_summary_accepted_with_identity():
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(status=200, body=_ACCEPTED_BODY)])
    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False)
    out = await driver(_payload())
    assert len(out["beacons"]) == 1
    assert out["edge_summary"] == {"seen": True, "any_rejected": False,
                                   "any_accepted": True, "identity_confirmed": True}


async def test_driver_emits_edge_summary_rejected():
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(status=403, body=None)])
    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False)
    out = await driver(_payload())
    assert out["edge_summary"]["any_rejected"] is True
    assert out["edge_summary"]["any_accepted"] is False


async def test_driver_no_responses_gives_empty_summary():
    # request-only page (no responses emitted) -> UNKNOWN receipt, unchanged behaviour.
    page = FakePage(emit_request=FakeRequest(), emit_responses=[])
    driver = build_aep_proof_driver(page, settle_seconds=0, navigate=False)
    out = await driver(_payload())
    assert out["edge_summary"]["seen"] is False


# ---- runner-level: the flag gates the downgrade --------------------------------------------- #

def _plan():
    return build_aep_heal_plan(None, {"scenario_ids": ["aep_button_click_tracking"]})


async def _verify(page, edge_validation):
    return await verify_aep_heal(
        page, _plan(), url="https://site.com", correlation_id="heal-1",
        settle_seconds=0, retry_delay_s=0, edge_validation=edge_validation,
    )


async def test_flag_off_keeps_pass_even_when_edge_rejected():
    # Correlated event fires, but Edge rejects (errors). Flag OFF -> behaviour byte-identical: PASS.
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(status=200, body=_REJECT_ERRORS_BODY)])
    out = await _verify(page, edge_validation=False)
    assert out["proof"]["all_pass"] is True
    row = out["proof"]["rows"][0]
    assert row["status"] == "PASS"
    # …but the rejection IS recorded as evidence for the operator.
    assert any(a["edge_rejected"] for a in row["attempts"])


async def test_flag_on_downgrades_pass_to_low_confidence_on_pure_rejection():
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(status=200, body=_REJECT_ERRORS_BODY)])
    out = await _verify(page, edge_validation=True)
    row = out["proof"]["rows"][0]
    assert row["status"] == "LOW_CONFIDENCE"
    assert "Edge Network rejected" in row["note"]
    assert out["proof"]["all_pass"] is False


async def test_flag_on_still_passes_when_edge_accepts():
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(status=200, body=_ACCEPTED_BODY)])
    out = await _verify(page, edge_validation=True)
    row = out["proof"]["rows"][0]
    assert row["status"] == "PASS"
    assert any(a["identity_confirmed"] for a in row["attempts"])


async def test_flag_on_does_not_downgrade_on_unreadable_receipt():
    # sendBeacon /collect 204 no body -> UNKNOWN -> never a failure, even with the flag on.
    page = FakePage(emit_request=FakeRequest(), emit_responses=[FakeResponse(url=EDGE.replace("interact", "collect"), status=204, body=None)])
    out = await _verify(page, edge_validation=True)
    assert out["proof"]["rows"][0]["status"] == "PASS"


async def test_flag_on_does_not_downgrade_when_acceptance_also_seen():
    # A transient rejection AND an acceptance across attempts -> pipe works -> no downgrade.
    page = FakePage(emit_request=FakeRequest(), emit_responses=[
        FakeResponse(status=200, body=_REJECT_ERRORS_BODY),
        FakeResponse(status=200, body=_ACCEPTED_BODY),
    ])
    out = await _verify(page, edge_validation=True)
    assert out["proof"]["rows"][0]["status"] == "PASS"
