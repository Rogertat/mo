"""Unit tests for the AEP Web SDK heal runtime-proof (closed-loop verification).

Mirrors the VERIFY-SPEC enforced by services.runtime_proof_runner, but for AEP: the
correlation id rides in a tenant-namespaced XDM field and is matched inside captured
Edge Network /ee/.../v2/interact beacons. No browser is started — a scripted async fake
``driver`` supplies captured beacons per attempt.
"""

from __future__ import annotations

import json

import pytest

from core.heal.aep.runtime_proof import (
    FAIL,
    LOW_CONFIDENCE,
    PASS,
    AepHealRuntimeProof,
    event_type_of,
    extract_correlation_id,
    iter_xdm_events,
    proof_rows_from_heal_plan,
    xdm_matches_event,
)

EDGE_URL = "https://edge.adobedc.net/ee/v2/interact?datastreamId=abc"


def _click_xdm(correlation=None, tenant="_xerago"):
    xdm = {
        "eventType": "web.webinteraction.linkClicks",
        "web": {"webInteraction": {"name": "CTA", "linkClicks": {"value": 1}, "type": "other"}},
    }
    if correlation is not None:
        xdm[tenant] = {"healCorrelationId": correlation}
    return xdm


def _beacon(xdm, url=EDGE_URL):
    return {"url": url, "post_data": json.dumps({"events": [{"xdm": xdm}]})}


def _scripted_driver(scripts):
    """Return an async driver that yields ``scripts[i]`` on attempt i (repeats the last)."""
    state = {"n": 0}

    async def driver(_payload):
        i = state["n"]
        state["n"] += 1
        return scripts[min(i, len(scripts) - 1)]

    return driver


# ----------------------------- pure helpers ----------------------------- #
def test_extract_correlation_id_from_tenant_namespace():
    assert extract_correlation_id(_click_xdm(correlation="heal-123")) == "heal-123"


def test_extract_correlation_id_absent():
    assert extract_correlation_id(_click_xdm()) is None
    assert extract_correlation_id({}) is None
    assert extract_correlation_id(None) is None


def test_event_type_of_normalizes():
    assert event_type_of({"eventType": "Web.WebInteraction.LinkClicks"}) == "web.webinteraction.linkclicks"
    assert event_type_of({}) == ""


def test_iter_xdm_events_filters_non_aep_and_parses_events_array():
    events = iter_xdm_events(_beacon(_click_xdm("c1")))
    assert len(events) == 1
    assert event_type_of(events[0]) == "web.webinteraction.linkclicks"
    # A Google Ads /pagead/interaction/ url must NOT be treated as an AEP edge call.
    assert iter_xdm_events({"url": "https://google.com/pagead/interaction/", "post_data": "{}"}) == []


def test_iter_xdm_events_handles_top_level_xdm_and_location_hint_url():
    hinted = "https://edge.adobedc.net/ee/irl1/v2/interact?datastreamId=abc"
    beacon = {"url": hinted, "post_data": json.dumps({"xdm": _click_xdm("c2")})}
    assert len(iter_xdm_events(beacon)) == 1


def test_xdm_matches_event_exact_and_webinteraction_fallback():
    assert xdm_matches_event(_click_xdm(), "web.webinteraction.linkClicks")
    scroll = {"eventType": "web.webinteraction.scroll", "web": {"webInteraction": {"name": "s"}}}
    assert xdm_matches_event(scroll, "web.webinteraction.scroll")
    # A page view must not satisfy a web-interaction expectation.
    page_view = {"eventType": "web.webpagedetails.pageViews", "web": {"webPageDetails": {}}}
    assert not xdm_matches_event(page_view, "web.webinteraction.linkClicks")


# --------------------- runner: PASS / LOW_CONFIDENCE / FAIL --------------------- #
async def test_run_pass_with_correlation_two_attempts():
    runner = AepHealRuntimeProof(default_retry_delay_s=0)
    driver = _scripted_driver(
        [{"beacons": [_beacon(_click_xdm("heal-1"))]}, {"beacons": [_beacon(_click_xdm("heal-1"))]}]
    )
    rows = [
        {
            "row_key": "r1",
            "interaction_filter_key": "button_click",
            "scenario_id": "aep_button_click_tracking",
            "expected_event_type": "web.webinteraction.linkClicks",
        }
    ]
    report = await runner.run(rows, url="https://site.com", correlation_id="heal-1", driver=driver, retry_delay_s=0)
    assert report.rows[0].status == PASS
    assert report.all_pass
    assert report.summary()[PASS] == 1
    assert report.rows[0].passed_attempts == 2


async def test_run_pass_event_without_correlation():
    """Network-signal-only: matched /interact without healCorrelationId still PASSes."""
    runner = AepHealRuntimeProof(default_retry_delay_s=0)
    driver = _scripted_driver([{"beacons": [_beacon(_click_xdm())]}, {"beacons": [_beacon(_click_xdm())]}])
    rows = [{"row_key": "r1", "expected_event_type": "web.webinteraction.linkClicks"}]
    report = await runner.run(rows, url="u", correlation_id="heal-1", driver=driver, retry_delay_s=0)
    assert report.rows[0].status == PASS
    assert report.all_pass


async def test_run_low_confidence_single_match_below_threshold():
    runner = AepHealRuntimeProof(default_retry_delay_s=0)
    driver = _scripted_driver(
        [{"beacons": [_beacon(_click_xdm("heal-1"))]}, {"beacons": []}, {"beacons": []}]
    )
    rows = [{"row_key": "r1", "expected_event_type": "web.webinteraction.linkClicks"}]
    report = await runner.run(rows, url="u", correlation_id="heal-1", driver=driver, retry_delay_s=0)
    assert report.rows[0].status == LOW_CONFIDENCE
    assert report.rows[0].passed_attempts == 1


async def test_run_fail_no_event():
    runner = AepHealRuntimeProof(default_retry_delay_s=0)
    driver = _scripted_driver([{"beacons": []}])
    rows = [{"row_key": "r1", "expected_event_type": "web.webinteraction.linkClicks"}]
    report = await runner.run(rows, url="u", correlation_id="heal-1", driver=driver, retry_delay_s=0)
    assert report.rows[0].status == FAIL


async def test_run_requires_correlation_id():
    runner = AepHealRuntimeProof()
    with pytest.raises(ValueError):
        await runner.run([], url="u", correlation_id="", driver=_scripted_driver([{}]))


async def test_run_driver_error_is_isolated():
    runner = AepHealRuntimeProof(default_retry_delay_s=0)

    async def bad_driver(_payload):
        raise RuntimeError("boom")

    rows = [{"row_key": "r1", "expected_event_type": "web.webinteraction.linkClicks"}]
    report = await runner.run(rows, url="u", correlation_id="heal-1", driver=bad_driver, retry_delay_s=0)
    assert report.rows[0].status == FAIL  # did not crash the proof


# ----------------------------- negative control ----------------------------- #
async def test_negative_control_detects_bleed():
    runner = AepHealRuntimeProof()

    async def driver(_payload):
        return {"fired_filters": ["button_click", "hover"]}

    rows = [
        {
            "row_key": "r1",
            "interaction_filter_key": "button_click",
            "expected_event_type": "web.webinteraction.linkClicks",
        }
    ]
    nc = await runner.run_negative_control(rows, url="u", correlation_id="heal-1", driver=driver)
    assert nc.bleed_filters == ["hover"]
    assert not nc.ok


async def test_negative_control_clean():
    runner = AepHealRuntimeProof()

    async def driver(_payload):
        return {"fired_filters": ["button_click"]}

    rows = [
        {
            "row_key": "r1",
            "interaction_filter_key": "button_click",
            "expected_event_type": "web.webinteraction.linkClicks",
        }
    ]
    nc = await runner.run_negative_control(rows, url="u", correlation_id="heal-1", driver=driver)
    assert nc.ok


# ----------------------------- heal-plan bridge ----------------------------- #
def test_proof_rows_from_heal_plan_tier1_only():
    plan = {
        "fixes": [
            {
                "scenario_id": "aep_button_click_tracking",
                "recipe_id": "aep_button_click_tracking",
                "event_type": "web.webinteraction.linkClicks",
                "xdm_path": "web.webInteraction.linkClicks",
                "trigger": "click",
            },
            {
                "scenario_id": "aep_duplicate_events",
                "recipe_id": "aep_duplicate_events",
                "fix_type": "correct_firing",
                "correction": "dedupe",
            },
        ]
    }
    rows = proof_rows_from_heal_plan(plan)
    assert len(rows) == 1
    assert rows[0]["scenario_id"] == "aep_button_click_tracking"
    assert rows[0]["expected_event_type"] == "web.webinteraction.linkClicks"


def test_proof_rows_from_heal_plan_empty():
    assert proof_rows_from_heal_plan({}) == []
    assert proof_rows_from_heal_plan({"fixes": []}) == []
