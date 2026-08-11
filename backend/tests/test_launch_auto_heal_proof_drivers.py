"""Unit tests for launch_auto_heal proof drivers and evidence (Phase 4)."""

from __future__ import annotations

import pytest

from core.heal.launch.core.proof_drivers.registry import (
    PROOF_DRIVER_KEYS,
    get_interaction_script,
    get_proof_driver_key_for_row,
    resolve_proof_driver_key,
)
from core.heal.launch.core.proof_evidence import (
    beacon_carries_correlation_id,
    evaluate_negative_control_evidence,
    evaluate_proof_driver_evidence,
)
from core.heal.launch.core.proof_runner_bridge import ProfileProofDriver


def test_proof_driver_keys_match_profiles():
    assert PROOF_DRIVER_KEYS == frozenset(
        {"page_load", "click", "scroll", "search", "form", "hover", "video", "gesture"}
    )
    for key in PROOF_DRIVER_KEYS:
        assert get_interaction_script(key) is not None


@pytest.mark.parametrize(
    ("scenario_id", "expected_key"),
    [
        ("button_click_tracking", "click"),
        ("scroll_depth_tracking", "scroll"),
        ("internal_search_tracking", "search"),
        ("form_tracking_0_formstart", "form"),
        ("hover_interaction_tracking", "hover"),
        ("video_play_pause_tracking", "video"),
        ("adobe_launch", "page_load"),
        ("cdp_launch_swipe_1", "gesture"),
        ("swipe_tracking", "gesture"),
    ],
)
def test_get_proof_driver_key_for_row(scenario_id, expected_key):
    row = {"scenario_id": scenario_id}
    assert get_proof_driver_key_for_row(row) == expected_key
    assert resolve_proof_driver_key({"proof_driver_key": expected_key}) == expected_key


@pytest.mark.parametrize(
    "row",
    [
        {"interaction_filter_key": "login", "scenario_id": "cdp_launch_login_1"},
        {"interaction_filter_key": "password_toggle", "proof_driver_key": "form"},
        {
            "scenario_id": "login_tracking",
            "category": "Authentication Interactions",
            "proof_driver_key": "form",
        },
        {"scenario_id": "cdp_launch_password_toggle_1", "proof_driver_key": "form"},
    ],
)
def test_auth_heal_rows_use_click_proof_driver(row):
    """Auth inject heals must click submit/toggle — Form focus proof misses the AA beacon."""
    assert get_proof_driver_key_for_row(row) == "click"
    assert resolve_proof_driver_key(row) == "click"


def test_swipe_heal_rows_use_gesture_proof_driver():
    """Gesture inject listens for real swipe — Hover/Click proof never fires the rule."""
    rows = [
        {"interaction_filter_key": "swipe", "proof_driver_key": "hover"},
        {"interaction_filter_key": "swipe", "scenario_id": "cdp_launch_swipe_1"},
        {"scenario_id": "cdp_gtm_swipe_1", "proof_driver_key": "click"},
    ]
    for row in rows:
        assert get_proof_driver_key_for_row(row) == "gesture"
        assert resolve_proof_driver_key(row) == "gesture"


def test_beacon_carries_correlation_id_in_evar():
    url = (
        "https://metrics.example.com/b/ss/rsid/?events=event5"
        "&v42=heal-cid-abc123"
    )
    assert beacon_carries_correlation_id(url, "heal-cid-abc123") is True
    assert beacon_carries_correlation_id(url, "other-id") is False


def test_evaluate_proof_driver_evidence_passes_with_correlation():
    url = (
        "https://metrics.example.com/b/ss/rsid/?events=event5"
        "&v42=heal-cid-xyz"
    )
    evidence = evaluate_proof_driver_evidence(
        [url],
        correlation_id="heal-cid-xyz",
        datalayer_event_name="internalcampaignClick",
        event_id="event5",
    )
    assert evidence["beacon_count"] == 1
    assert evidence["matched_event_name"] is True
    assert evidence["has_correlation_id"] is True


def test_evaluate_proof_driver_evidence_low_confidence_without_correlation():
    url = "https://metrics.example.com/b/ss/rsid/?events=event5"
    evidence = evaluate_proof_driver_evidence(
        [url],
        correlation_id="heal-cid-missing",
        datalayer_event_name="internalcampaignClick",
        event_id="event5",
    )
    assert evidence["beacon_count"] == 1
    assert evidence["matched_event_name"] is True
    assert evidence["has_correlation_id"] is False


def test_beacon_satisfies_adobe_page_view_audit_requires_rsid_and_pagename():
    from core.heal.launch.core.proof_evidence import (
        beacon_satisfies_adobe_page_view_audit,
        evaluate_adobe_page_view_proof_evidence,
    )

    complete = (
        "https://123.112.2o7.net/b/ss/rsid1/1/JS-2.27.0/s123?"
        "AQB=1&pageName=About%20Us&g=https%3A%2F%2Fexample.com%2Fabout.html"
    )
    missing_pagename = (
        "https://123.112.2o7.net/b/ss/rsid1/1/JS-2.27.0/s123?"
        "AQB=1&g=https%3A%2F%2Fexample.com%2Fabout.html"
    )
    assert beacon_satisfies_adobe_page_view_audit(complete) is True
    assert beacon_satisfies_adobe_page_view_audit(missing_pagename) is False

    pass_evidence = evaluate_adobe_page_view_proof_evidence([complete])
    assert pass_evidence["matched_event_name"] is True
    assert pass_evidence["page_view_audit_pass"] is True

    fail_evidence = evaluate_adobe_page_view_proof_evidence([missing_pagename])
    assert fail_evidence["matched_event_name"] is False
    assert fail_evidence["page_view_audit_pass"] is False


def test_evaluate_negative_control_detects_bleed():
    url = "https://metrics.example.com/b/ss/rsid/?events=event5"
    evidence = evaluate_negative_control_evidence(
        [url],
        datalayer_event_name="",
        event_id="event5",
    )
    assert evidence["control_fired"] is True


@pytest.mark.asyncio
async def test_profile_proof_driver_uses_mock_evidence():
    driver = ProfileProofDriver()
    row = {
        "row_key": "r1",
        "source_url": "https://example.com",
        "_correlation_id": "cid-1",
        "_mock_evidence": {
            "beacon_count": 2,
            "matched_event_name": True,
            "has_correlation_id": True,
            "samples": ["https://example.com/b/ss/"],
        },
    }
    evidence = await driver(row)
    assert evidence["has_correlation_id"] is True


@pytest.mark.asyncio
async def test_profile_proof_driver_without_page_returns_empty():
    driver = ProfileProofDriver()
    evidence = await driver(
        {
            "row_key": "r1",
            "source_url": "https://example.com",
            "_correlation_id": "cid-1",
            "proof_driver_key": "click",
        }
    )
    assert evidence["beacon_count"] == 0
    assert evidence["matched_event_name"] is False
