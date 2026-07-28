"""Search probe must not pass Accurate without attributable internalSearch /ee calls."""

import json

from core.interaction.probes.beacon_capture import CaptureResult, CapturedBeacon
from core.interaction.probes.expected_signals import aep_signal_verdict
from core.interaction.probes.prescriptive_probe import _enforce_aep_probe_search_proof

EDGE = "https://edge.adobedc.net/ee/v1/interact?configId=test"


def _capture(event_type: str, *, name: str = "test") -> CaptureResult:
    xdm = {
        "eventType": event_type,
        "web": {"webInteraction": {"type": "other", "name": name}},
    }
    return CaptureResult(
        beacons=[
            CapturedBeacon(
                url=EDGE,
                post_data=json.dumps({"events": [{"xdm": xdm}]}),
                response_status=200,
            )
        ]
    )


def test_search_verdict_fails_when_no_interaction_beacons():
    status, detail = aep_signal_verdict(
        "search",
        CaptureResult(beacons=[]),
        control_label="Site search",
    )
    assert status == "FAIL"
    assert "cannot mark Accurate" in detail


def test_search_verdict_fails_on_wrong_event_shape():
    capture = _capture("web.webinteraction.linkClicks", name="Subscribe")
    status, detail = aep_signal_verdict("search", capture, control_label="Site search")
    assert status == "FAIL"
    assert "expected search" in detail.lower()


def test_search_verdict_passes_on_internal_search():
    capture = _capture("web.webinteraction.internalSearch", name="test")
    assert aep_signal_verdict("search", capture, control_label="Site search")[0] == "PASS"


def test_enforce_fails_when_compare_passed_but_no_edge_search():
    scenario = {"status": "PASS", "evidence": [], "details": "Tracking calls after interaction: 0"}
    out = _enforce_aep_probe_search_proof(
        scenario,
        capture=CaptureResult(beacons=[]),
        interaction_filter_key="search",
        control_label="Site search",
    )
    assert out["status"] == "FAIL"
    assert out["gap_code"] == "missing_tracking"


def test_enforce_fails_when_only_link_click_beacon():
    scenario = {"status": "PASS", "evidence": [], "details": "ok"}
    capture = _capture("web.webinteraction.linkClicks", name="Products")
    out = _enforce_aep_probe_search_proof(
        scenario,
        capture=capture,
        interaction_filter_key="search",
        control_label="Site search",
    )
    assert out["status"] == "FAIL"
    assert out["gap_code"] == "missing_tracking"


def test_enforce_passes_on_internal_search_beacon():
    scenario = {"status": "PASS", "evidence": [], "details": "ok"}
    capture = _capture("web.webinteraction.internalSearch", name="test")
    out = _enforce_aep_probe_search_proof(
        scenario,
        capture=capture,
        interaction_filter_key="search",
        control_label="Site search",
    )
    assert out["status"] == "PASS"
