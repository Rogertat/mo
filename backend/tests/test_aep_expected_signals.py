"""F8 — per-interaction expected AEP signal assertion on the legacy probe verdict.

Covers the audit-wizard rows whose real-world XDM shape the Phase-2 ground-truth call log pins
down (docs/aep-interaction-call-log/, 2026-07-12) — e.g. "Media Interactions → Carousel/slider"
(a click: expects web.webinteraction.linkClicks) and "Scroll Interactions → Vertical scroll"
(expects web.webinteraction.scroll). Previously ANY non-page-view eventType in the capture
window PASSed every one of them.
"""

import json

from core.interaction.probes.beacon_capture import CaptureResult, CapturedBeacon
from core.interaction.probes.expected_signals import (
    aep_signal_verdict,
    expected_signal_for,
)

EDGE = "https://edge.adobedc.net/ee/v1/interact?configId=test"


def _capture(*event_types, web_interaction=None):
    beacons = []
    for event_type in event_types:
        xdm = {"eventType": event_type}
        if web_interaction is not None:
            xdm["web"] = {"webInteraction": web_interaction}
        beacons.append(
            CapturedBeacon(url=EDGE, post_data=json.dumps({"events": [{"xdm": xdm}]}),
                           response_status=200)
        )
    return CaptureResult(beacons=beacons)


def test_carousel_click_with_scroll_beacon_only_warns_not_passes():
    """Media Interactions → Carousel/slider: a scroll beacon landing in the click window is
    real tracking but the WRONG shape — WARN, never a silent PASS."""
    capture = _capture("web.webinteraction.scroll", web_interaction={"name": "Scroll 50"})
    status, detail = aep_signal_verdict("carousel_slider", capture)
    assert status == "WARN"
    assert "expected link_click" in detail


def test_carousel_click_with_link_click_passes():
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"name": "Next", "linkClicks": {"value": 1}})
    status, _ = aep_signal_verdict("carousel_slider", capture)
    assert status == "PASS"


def test_vertical_scroll_expects_scroll_event():
    capture = _capture("web.webinteraction.scroll", web_interaction={"name": "50"})
    assert aep_signal_verdict("scroll", capture)[0] == "PASS"
    click = _capture("web.webinteraction.linkClicks",
                     web_interaction={"name": "CTA", "linkClicks": {"value": 1}})
    assert aep_signal_verdict("scroll", click)[0] == "WARN"


def test_unconstrained_keys_keep_legacy_verdict():
    """Hover/gesture/video keys have no observed shape — never constrain them (would trade a
    false-PASS for a false-FAIL)."""
    for key in ("hover", "hover_zoom", "swipe", "pinch_zoom", "video_play_pause",
                "loading_indicators", "text_input"):
        assert expected_signal_for(key) is None
        assert aep_signal_verdict(key, _capture("anything.custom")) is None


def test_no_tracking_at_all_keeps_legacy_fail():
    assert aep_signal_verdict("button_click", CaptureResult(beacons=[])) is None


def test_unreadable_payload_keeps_legacy_pass():
    """Interaction beacon seen but body unrecoverable: can't disprove the shape — don't WARN."""
    capture = CaptureResult(
        beacons=[CapturedBeacon(url=EDGE, post_data="", response_status=200)]
    )
    if capture.interaction_count > 0:
        assert aep_signal_verdict("button_click", capture) is None


def test_link_click_naming_another_element_does_not_pass():
    """Beacon attribution: alloy queues early events behind its identity round trip, so an earlier
    probe's link-click can surface in this probe's window. A linkClicks beacon that names a
    DIFFERENT element must not PASS this control (live-found on the bench: a hamburger button
    'passed' on the beacon of a menu anchor clicked by the previous probe)."""
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"name": "Savings", "linkClicks": {"value": 1}})
    status, detail = aep_signal_verdict("dropdown", capture, control_label="☰")
    assert status == "FAIL"
    assert "names another element" in detail


def test_link_click_naming_this_control_passes():
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"name": "Open an Account", "linkClicks": {"value": 1}})
    status, _ = aep_signal_verdict("button_click", capture, control_label="Open an Account")
    assert status == "PASS"


def test_container_label_contains_submit_button_name():
    """Authentication Interactions → Login: the probed control is the FORM, whose text contains the
    submit button's name — attribution must accept that."""
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"name": "SIGN IN", "linkClicks": {"value": 1}})
    status, _ = aep_signal_verdict(
        "login", capture, control_label="Sign In\nEmail\nPassword\nSIGN IN"
    )
    assert status == "PASS"


def test_missing_name_with_known_control_label_fails_attribution():
    """Anonymous linkClicks + a known control label must not false-PASS (click-to-top case)."""
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"linkClicks": {"value": 1}})
    status, detail = aep_signal_verdict("button_click", capture, control_label="Buy now")
    assert status == "FAIL"
    assert "no webInteraction.name" in detail


def test_missing_control_label_keeps_pass_when_name_absent():
    """When the probe itself has no label, don't invent an attribution failure."""
    capture = _capture("web.webinteraction.linkClicks",
                       web_interaction={"linkClicks": {"value": 1}})
    assert aep_signal_verdict("button_click", capture, control_label="")[0] == "PASS"


def test_image_click_matches_img_alt_name():
    """dom_locator used stub 'Image link'; alloy names the img alt — live label must match."""
    capture = _capture(
        "web.webinteraction.linkClicks",
        web_interaction={"name": "Xera Bank — Home", "linkClicks": {"value": 1}},
    )
    assert (
        aep_signal_verdict(
            "image_click", capture, control_label="Xera Bank — Home"
        )[0]
        == "PASS"
    )


def test_image_click_stub_label_does_not_match_alt_name():
    """Guard: generic stubs must not be treated as relating to a real alloy name."""
    capture = _capture(
        "web.webinteraction.linkClicks",
        web_interaction={"name": "Xera Bank — Home", "linkClicks": {"value": 1}},
    )
    status, detail = aep_signal_verdict(
        "image_click", capture, control_label="Image link"
    )
    assert status == "FAIL"
    assert "Xera Bank" in detail
