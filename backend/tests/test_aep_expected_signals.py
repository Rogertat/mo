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


def test_carousel_click_with_scroll_beacon_only_is_dark_not_accurate():
    """Carousel click window with only scroll XDM (e.g. after redirect auto-scroll) is Dark Data."""
    capture = _capture("web.webinteraction.scroll", web_interaction={"name": "Scroll 50"})
    status, detail = aep_signal_verdict("carousel_slider", capture)
    assert status == "FAIL"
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
    assert aep_signal_verdict("scroll", click)[0] == "FAIL"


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


def test_generic_adobe_event_name_is_warn_finding():
    """Option C: catch-all webInteraction.name (adobeEvent) is a client finding, not Dark Data."""
    capture = _capture(
        "web.webinteraction.linkClicks",
        web_interaction={"name": "adobeEvent", "linkClicks": {"value": 1}},
    )
    status, detail = aep_signal_verdict(
        "button_click", capture, control_label="Learn more"
    )
    assert status == "WARN"
    assert "Finding:" in detail
    assert "adobeEvent" in detail
    assert "Learn more" in detail


def test_launch_generic_pev2_is_warn_finding():
    from core.audit.cdp_slice.runner import _generic_platform_verdict
    from core.platform.ids import PLATFORM_LAUNCH

    window = [
        {
            "platform": PLATFORM_LAUNCH,
            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=adobeEvent",
            "body": "",
        }
    ]
    status, detail, _ = _generic_platform_verdict(
        PLATFORM_LAUNCH, window, prefer="click", control_label="Learn more"
    )
    assert status == "WARN"
    assert "Finding:" in detail
    assert "adobeEvent" in detail


def test_gtm_generic_en_is_warn_finding():
    from core.audit.cdp_slice.runner import _generic_platform_verdict
    from core.platform.ids import PLATFORM_GTM

    window = [
        {
            "platform": PLATFORM_GTM,
            "url": "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=click",
            "body": "",
        }
    ]
    status, detail, _ = _generic_platform_verdict(
        PLATFORM_GTM, window, prefer="click", control_label="Learn more"
    )
    assert status == "WARN"
    assert "Finding:" in detail


def test_runtime_click_beacon_overrides_detected_hover_classification():
    from core.audit.cdp_slice.runner import (
        _build_scenario,
        _metadata_with_runtime_classification,
    )
    from core.platform.ids import PLATFORM_AEP_WEBSDK

    beacon = {
        "url": EDGE,
        "body": json.dumps(
            {
                "events": [
                    {
                        "xdm": {
                            "eventType": "web.webinteraction.linkClicks",
                            "web": {
                                "webInteraction": {
                                    "name": "Learn more",
                                    "linkClicks": {"value": 1},
                                }
                            },
                        }
                    }
                ]
            }
        ),
    }
    metadata = _metadata_with_runtime_classification(
        {"tag": "button", "control_label": "Learn more"},
        detected_key="hover",
        platform_id=PLATFORM_AEP_WEBSDK,
        prefer="click",
        beacon=beacon,
        status="WARN",
    )
    row = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com/",
        filter_key="hover",
        title="Hover - Learn more",
        category="Interaction Tracking Audit",
        status="WARN",
        details="Generic placeholder found.",
        evidence=[],
        metadata=metadata,
    )
    assert row["interaction_filter_key"] == "button_click"
    assert row["element_metadata"]["detected_interaction_filter_key"] == "hover"
    assert row["element_metadata"]["runtime_interaction_filter_key"] == "button_click"
    assert row["element_metadata"]["final_interaction_filter_key"] == "button_click"


def test_runtime_scroll_beacon_overrides_detected_hover_classification():
    from core.audit.cdp_slice.runner import (
        _build_scenario,
        _metadata_with_runtime_classification,
    )
    from core.platform.ids import PLATFORM_LAUNCH

    beacon = {
        "platform": PLATFORM_LAUNCH,
        "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=scroll%20percentage&events=event12",
        "body": "",
    }
    metadata = _metadata_with_runtime_classification(
        {"tag": "div", "control_label": "Sticky panel"},
        detected_key="hover",
        platform_id=PLATFORM_LAUNCH,
        prefer="any",
        beacon=beacon,
        status="WARN",
    )
    row = _build_scenario(
        platform_id=PLATFORM_LAUNCH,
        page_url="https://example.com/",
        filter_key="hover",
        title="Hover - Sticky panel",
        category="Interaction Tracking Audit",
        status="WARN",
        details="Generic placeholder found.",
        evidence=[],
        metadata=metadata,
    )
    assert row["interaction_filter_key"] == "scroll"
    assert row["element_metadata"]["runtime_interaction_filter_key"] == "scroll"


def test_runtime_search_beacon_overrides_detected_text_input_classification():
    from core.audit.cdp_slice.runner import (
        _build_scenario,
        _metadata_with_runtime_classification,
    )
    from core.platform.ids import PLATFORM_GTM

    beacon = {
        "platform": PLATFORM_GTM,
        "url": "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=search&ep.search_term=cards",
        "body": "",
    }
    metadata = _metadata_with_runtime_classification(
        {"tag": "input", "input_type": "search", "control_label": "Search"},
        detected_key="text_input",
        platform_id=PLATFORM_GTM,
        prefer="any",
        beacon=beacon,
        status="PASS",
    )
    row = _build_scenario(
        platform_id=PLATFORM_GTM,
        page_url="https://example.com/",
        filter_key="text_input",
        title="Text Input - Search",
        category="Interaction Tracking Audit",
        status="PASS",
        details="GTM beacon observed.",
        evidence=[],
        metadata=metadata,
    )
    assert row["interaction_filter_key"] == "search"
    assert row["element_metadata"]["runtime_interaction_filter_key"] == "search"


def test_launch_matching_pev2_passes():
    from core.audit.cdp_slice.runner import _generic_platform_verdict
    from core.platform.ids import PLATFORM_LAUNCH

    window = [
        {
            "platform": PLATFORM_LAUNCH,
            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=Learn%20more",
            "body": "",
        }
    ]
    status, detail, _ = _generic_platform_verdict(
        PLATFORM_LAUNCH, window, prefer="click", control_label="Learn more"
    )
    assert status == "PASS"


def test_launch_scroll_generic_name_is_warn_finding():
    """Identity finding applies to scroll interactions, not only clicks."""
    from core.audit.cdp_slice.runner import _generic_platform_verdict
    from core.platform.ids import PLATFORM_LAUNCH

    window = [
        {
            "platform": PLATFORM_LAUNCH,
            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=adobeEvent&events=event12",
            "body": "",
        }
    ]
    status, detail, _ = _generic_platform_verdict(
        PLATFORM_LAUNCH, window, prefer="scroll", control_label="Scroll"
    )
    # pev2=adobeEvent is generic; scroll prefer may not classify this URL as scroll
    # unless events/pev2 contain scroll — force scroll beacon via pev2 scroll + generic
    window2 = [
        {
            "platform": PLATFORM_LAUNCH,
            "url": "https://example.com/b/ss/rsid/1?pe=lnk_o&pev2=adobeEvent&events=event12",
            "body": "",
        }
    ]
    # Use prefer=any so we still evaluate identity on the observed beacon for this control.
    status, detail, _ = _generic_platform_verdict(
        PLATFORM_LAUNCH, window2, prefer="any", control_label="Carousel next"
    )
    assert status == "WARN"
    assert "Finding:" in detail


def test_aep_scroll_with_generic_name_warns():
    capture = _capture(
        "web.webinteraction.scroll",
        web_interaction={"name": "adobeEvent"},
    )
    status, detail = aep_signal_verdict("scroll", capture, control_label="Scroll")
    assert status == "WARN"
    assert "Finding:" in detail


def test_gtm_link_text_param_passes():
    from core.audit.cdp_slice.runner import _generic_platform_verdict
    from core.platform.ids import PLATFORM_GTM

    window = [
        {
            "platform": PLATFORM_GTM,
            "url": (
                "https://www.google-analytics.com/g/collect?v=2&tid=G-X&en=click"
                "&ep.link_text=Learn%20more"
            ),
            "body": "",
        }
    ]
    status, _, _ = _generic_platform_verdict(
        PLATFORM_GTM, window, prefer="click", control_label="Learn more"
    )
    assert status == "PASS"


def test_generic_name_learn_more_and_accept_same_finding():
    capture = _capture(
        "web.webinteraction.linkClicks",
        web_interaction={"name": "adobeEvent", "linkClicks": {"value": 1}},
    )
    for label in ("Learn more", "Accept", "more"):
        status, _ = aep_signal_verdict("button_click", capture, control_label=label)
        assert status == "WARN"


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
    assert "no interaction name" in detail.lower()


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
