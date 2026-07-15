"""Click-to-top / AEP probe must not pass Accurate without attributable linkClicks."""

import json

from core.interaction.probes.beacon_capture import CaptureResult, CapturedBeacon
from core.interaction.probes.expected_signals import aep_signal_verdict
from core.interaction.probes.prescriptive_probe import _enforce_aep_probe_link_click_proof

EDGE = "https://edge.adobedc.net/ee/v1/interact?configId=test"


def _capture(event_type: str, *, name: str = "", link_clicks: bool = True) -> CaptureResult:
    wi = {"type": "other"}
    if name:
        wi["name"] = name
    if link_clicks:
        wi["linkClicks"] = {"value": 1}
    xdm = {"eventType": event_type, "web": {"webInteraction": wi}}
    return CaptureResult(
        beacons=[
            CapturedBeacon(
                url=EDGE,
                post_data=json.dumps({"events": [{"xdm": xdm}]}),
                response_status=200,
            )
        ]
    )


def test_click_to_top_anonymous_link_click_does_not_pass():
    capture = _capture("web.webinteraction.linkClicks", name="")
    status, detail = aep_signal_verdict("click_to_top", capture, control_label="Scroll to top")
    assert status == "FAIL"
    assert "no webInteraction.name" in detail


def test_click_to_top_wrong_named_beacon_does_not_pass():
    capture = _capture("web.webinteraction.linkClicks", name="Subscribe")
    status, detail = aep_signal_verdict("click_to_top", capture, control_label="Scroll to top")
    assert status == "FAIL"
    assert "Subscribe" in detail


def test_click_to_top_matching_name_passes():
    capture = _capture("web.webinteraction.linkClicks", name="Scroll to top")
    assert (
        aep_signal_verdict("click_to_top", capture, control_label="Scroll to top")[0]
        == "PASS"
    )


def test_click_to_top_scroll_vs_back_synonym_passes():
    """Config/inventory may say 'Scroll to top' while alloy names aria-label 'Back to top'."""
    capture = _capture("web.webinteraction.linkClicks", name="Back to top")
    assert (
        aep_signal_verdict("click_to_top", capture, control_label="Scroll to top")[0]
        == "PASS"
    )
    capture2 = _capture("web.webinteraction.linkClicks", name="Scroll to top")
    assert (
        aep_signal_verdict("click_to_top", capture2, control_label="Back to top")[0]
        == "PASS"
    )


def test_click_to_top_synonym_does_not_open_other_keys():
    """Synonym family must not false-PASS unrelated text_link CTAs."""
    capture = _capture("web.webinteraction.linkClicks", name="Back to top")
    status, _ = aep_signal_verdict(
        "text_link", capture, control_label="Scroll to top"
    )
    assert status == "FAIL"


def test_enforce_fails_when_no_interact_beacons():
    scenario = {
        "status": "PASS",
        "details": '"scroll to top" click is tracked.',
        "evidence": [],
    }
    empty = CaptureResult(beacons=[])
    out = _enforce_aep_probe_link_click_proof(
        scenario,
        capture=empty,
        interaction_filter_key="click_to_top",
        control_label="Scroll to top",
    )
    assert out["status"] == "FAIL"
    assert out["gap_code"] == "missing_tracking"


def test_enforce_fails_when_only_datalayer_no_edge():
    """Site DL noise must not make click-to-top Accurate without /ee."""
    scenario = {"status": "PASS", "evidence": [], "details": "ok"}
    # CaptureResult with no Edge beacons (interaction_count 0)
    out = _enforce_aep_probe_link_click_proof(
        scenario,
        capture=CaptureResult(beacons=[], datalayer_pushes=[{"event": "cta_click"}]),
        interaction_filter_key="click_to_top",
        control_label="Scroll to top",
    )
    assert out["status"] == "FAIL"


def test_enforce_fails_on_misattributed_pass():
    scenario = {"status": "PASS", "evidence": [], "details": "ok"}
    capture = _capture("web.webinteraction.linkClicks", name="Read More")
    out = _enforce_aep_probe_link_click_proof(
        scenario,
        capture=capture,
        interaction_filter_key="click_to_top",
        control_label="Scroll to top",
    )
    assert out["status"] == "FAIL"
