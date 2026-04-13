"""Tests for GA4 batched collect scroll detection (scroll_depth_analyzer)."""

from services.scroll_depth_analyzer import (
    _build_analysis_result,
    _compute_websdk_scroll_milestones,
    _ga4_request_contains_scroll_event,
    _is_ga4_scroll_hit,
    _parse_ga4_event_from_request,
)


def test_batch_first_en_not_scroll_still_detects_later_scroll():
    body = (
        "tid=G-TEST&en=contact_form_load&ep.foo=1"
        "&en=Scroll&ep.event_name=Scroll%20Depth&ep.event_category=Page%20Scroll"
        "&ep.event_action=Scroll&ep.event_label=25%25"
    )
    assert _ga4_request_contains_scroll_event("https://www.google-analytics.com/g/collect?v=2", body)


def test_single_en_scroll():
    body = "tid=G-TEST&en=Scroll&ep.event_label=50%25"
    assert _ga4_request_contains_scroll_event("https://www.google-analytics.com/g/collect?v=2", body)


def test_embedur_style_ep_params_without_en_in_first_position():
    # Simulates: first parsed `en` could be non-scroll if order wrong; ep.* pair still matches
    body = (
        "tid=G-DYDLJFFF8E&en=Scroll&ep.event_name=Scroll%20Depth"
        "&ep.event_category=Page%20Scroll&ep.event_action=Scroll&ep.event_label=75%25"
    )
    assert _ga4_request_contains_scroll_event("https://www.google-analytics.com/g/collect?v=2", body)


def test_is_ga4_scroll_hit_uses_batch_not_only_first_parsed():
    body = "en=other_event&en=Scroll&ep.event_label=25%25"
    parsed = _parse_ga4_event_from_request(
        "https://www.google-analytics.com/g/collect?v=2", body
    )
    assert parsed.get("event_name") == "other_event"
    assert _is_ga4_scroll_hit("https://www.google-analytics.com/g/collect?v=2", body, parsed)


def test_websdk_milestones_from_percent_only():
    m = _compute_websdk_scroll_milestones([80], [])
    assert m["websdk_scroll_milestones"] == {"25": True, "75": True, "100": False}
    assert m["websdk_scroll_milestones_met_count"] == 2
    assert m["websdk_scroll_milestones_all_met"] is False


def test_websdk_milestones_all_from_buckets():
    m = _compute_websdk_scroll_milestones([], [25, 75, 100])
    assert m["websdk_scroll_milestones_all_met"] is True
    assert m["websdk_scroll_milestones_met_count"] == 3


def test_websdk_milestones_bucket_25_covers_first_threshold_only():
    m = _compute_websdk_scroll_milestones([], [25])
    assert m["websdk_scroll_milestones"] == {"25": True, "75": False, "100": False}


def test_gtm_scroll_pass_requires_depth_milestone():
    scroll = [{"type": "GA4", "is_scroll_event": True, "percent": None}]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["result"] == "FAIL"
    assert r["ga4_scroll_milestones_met_count"] == 0


def test_gtm_scroll_warn_when_only_partial_milestones():
    scroll = [{"type": "GA4", "is_scroll_event": True, "percent": 50}]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["result"] == "WARN"
    assert r["ga4_scroll_milestones_all_met"] is False
    assert r["ga4_scroll_milestones_met_count"] >= 1


def test_gtm_scroll_pass_when_all_milestones_from_single_percent():
    scroll = [{"type": "GA4", "is_scroll_event": True, "percent": 100}]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["result"] == "PASS"
    assert r["ga4_scroll_milestones_all_met"] is True
