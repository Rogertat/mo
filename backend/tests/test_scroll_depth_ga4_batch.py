"""Tests for GA4 batched collect scroll detection (scroll_depth_analyzer)."""

import json

from core.interaction.scroll_engine import (
    GA4_TYPE,
    _aa_beacon_pev2,
    _build_analysis_result,
    _compute_websdk_scroll_milestones,
    _ga4_qs_contains_scroll_event,
    _ga4_request_contains_scroll_event,
    _ga4_scroll_events_include_depth_at_least,
    _is_ga4_scroll_hit,
    _parse_datalayer_scroll_percent,
    _parse_ga4_event_from_request,
    compute_datalayer_scroll_milestones,
    merge_scroll_datalayer_milestones,
    session_scroll_evidence_from_ga4_hits,
)
from urllib.parse import parse_qs


def test_ga4_qs_contains_scroll_event_category_action_params():
    qs = parse_qs("en=custom_event&ep.category=Scroll%20Depth&ep.action=Scroll")
    assert _ga4_qs_contains_scroll_event(qs) is True


def _norm_url_like_engine(u: str) -> str:
    from urllib.parse import urlparse, unquote

    raw = unquote((u or "").strip())
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    p = urlparse(raw)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return f"{host}{path}"


def test_session_scroll_evidence_from_ga4_hits_matches_normalized_url():
    target = "https://www.example.com/account.html"
    nt = _norm_url_like_engine(target)
    hits = [
        {
            "eventName": "Scroll Depth",
            "pageUrl": "https://example.com/account.html",
            "parameters": {
                "ep.category": "Scroll Depth",
                "ep.action": "Scroll",
                "ep.label": "percent",
            },
        }
    ]
    ev = session_scroll_evidence_from_ga4_hits(hits, normalized_target=nt, normalize_url=_norm_url_like_engine)
    assert ev["scroll_hit_count"] == 1
    assert ev["sample_event_names"] == ["Scroll Depth"]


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


def test_ga4_scroll_events_include_depth_at_least_detects_100():
    ev = [
        {"type": GA4_TYPE, "is_scroll_event": True, "percents": [25, 50], "percent": "25"},
        {"type": GA4_TYPE, "is_scroll_event": True, "percents": [100], "percent": "100"},
    ]
    assert _ga4_scroll_events_include_depth_at_least(ev, 100) is True
    assert _ga4_scroll_events_include_depth_at_least(ev, 101) is False


def test_timbertech_style_en_scroll_25_scroll_50_in_one_collect():
    """Custom GA4 event names scroll_25 + scroll_50 batched in one POST (depth in en, not epn.percent_scrolled)."""
    body = "tid=G-0XBNC3VWWJ&dl=https%3A%2F%2Fwww.timbertech.com%2F&en=scroll_25&_tu=CA&en=scroll_50"
    assert _ga4_request_contains_scroll_event("https://www.google-analytics.com/g/collect?v=2", body)
    parsed = _parse_ga4_event_from_request(
        "https://www.google-analytics.com/g/collect?v=2", body
    )
    assert parsed.get("percents") == [25, 50]
    assert _is_ga4_scroll_hit("https://www.google-analytics.com/g/collect?v=2", body, parsed)
    scroll = [
        {
            "type": "GA4",
            "is_scroll_event": True,
            "percent": parsed.get("percent"),
            "percents": parsed.get("percents") or [],
        }
    ]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["ga4_scroll_percents"] == ["25", "50"]
    assert r["ga4_scroll_milestones"]["25"] is True
    assert r["ga4_scroll_milestones"]["50"] is True


def test_batched_scroll_one_post_collects_all_ep_event_label_percents():
    """GTM may send two scroll events in one collect body; both labels must count for milestones."""
    body = (
        "tid=G-DYDLJFFF8E&en=Scroll&ep.event_name=Scroll%20Depth&ep.event_category=Page%20Scroll"
        "&ep.event_action=Scroll&ep.event_label=50%25&ep.pageURL=https%3A%2F%2Fexample.com%2F"
        "&en=Scroll&ep.event_name=Scroll%20Depth&ep.event_category=Page%20Scroll"
        "&ep.event_action=Scroll&ep.event_label=75%25&ep.pageURL=https%3A%2F%2Fexample.com%2F"
    )
    parsed = _parse_ga4_event_from_request(
        "https://www.google-analytics.com/g/collect?v=2", body
    )
    assert parsed.get("percents") == [50, 75]
    scroll = [
        {
            "type": "GA4",
            "is_scroll_event": True,
            "percent": parsed.get("percent"),
            "percents": parsed.get("percents") or [],
        }
    ]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["ga4_scroll_percents"] == ["50", "75"]
    assert r["ga4_scroll_milestones"]["50"] is True
    assert r["ga4_scroll_milestones"]["75"] is True


def test_is_ga4_scroll_hit_uses_batch_not_only_first_parsed():
    body = "en=other_event&en=Scroll&ep.event_label=25%25"
    parsed = _parse_ga4_event_from_request(
        "https://www.google-analytics.com/g/collect?v=2", body
    )
    assert parsed.get("event_name") == "other_event"
    assert _is_ga4_scroll_hit("https://www.google-analytics.com/g/collect?v=2", body, parsed)


def test_websdk_milestones_from_percent_only():
    m = _compute_websdk_scroll_milestones([80], [])
    assert m["websdk_scroll_milestones"] == {"25": True, "50": True, "75": True, "100": False}
    assert m["websdk_scroll_milestones_met_count"] == 3
    assert m["websdk_scroll_milestones_all_met"] is False


def test_websdk_milestones_all_from_buckets():
    m = _compute_websdk_scroll_milestones([], [25, 75, 100])
    assert m["websdk_scroll_milestones_all_met"] is True
    assert m["websdk_scroll_milestones_met_count"] == 4


def test_websdk_milestones_bucket_25_covers_first_threshold_only():
    m = _compute_websdk_scroll_milestones([], [25])
    assert m["websdk_scroll_milestones"] == {"25": True, "50": False, "75": False, "100": False}


def test_gtm_scroll_tracking_present_without_depth_is_warn():
    scroll = [{"type": "GA4", "is_scroll_event": True, "percent": None, "percents": []}]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["result"] == "WARN"
    assert r["ga4_scroll_count"] == 1
    assert r["ga4_scroll_milestones_met_count"] == 0


def test_gtm_scroll_fail_when_no_scroll_hits():
    scroll = [{"type": "GA4", "is_scroll_event": False, "percent": None, "percents": []}]
    r = _build_analysis_result([], scroll, audit_mode="gtm")
    assert r["result"] == "FAIL"
    assert r["ga4_scroll_count"] == 0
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


_AA = "Adobe Analytics"


def test_adobe_launch_pass_requires_pev2_scroll_on_b_ss():
    scroll = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 75",
            "is_aa_scroll_beacon": True,
        }
    ]
    r = _build_analysis_result([], scroll, audit_mode="adobe_launch")
    assert r["result"] == "WARN"
    assert r["adobe_analytics_scroll_pev2_count"] == 1
    assert r["adobe_aa_scroll_milestones_all_met"] is False


def test_adobe_launch_pass_when_all_pev2_milestones_present():
    scroll = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 25",
            "is_aa_scroll_beacon": True,
        },
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 50",
            "is_aa_scroll_beacon": True,
        },
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 75",
            "is_aa_scroll_beacon": True,
        },
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 100",
            "is_aa_scroll_beacon": True,
        },
    ]
    r = _build_analysis_result([], scroll, audit_mode="adobe_launch")
    assert r["result"] == "PASS"
    assert r["adobe_aa_scroll_milestones_all_met"] is True


def test_adobe_launch_fail_when_b_ss_without_scroll_pev2():
    scroll = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "page view",
            "is_aa_scroll_beacon": False,
        }
    ]
    r = _build_analysis_result([], scroll, audit_mode="adobe_launch")
    assert r["result"] == "FAIL"
    assert r["adobe_analytics_scroll_count"] == 1
    assert r["adobe_analytics_scroll_pev2_count"] == 0


def test_adobe_launch_no_adobe_beacon_is_not_present_info():
    """Launch mode with only GA4 (or empty) evidence → INFO, not FAIL."""
    ga4_only = [
        {
            "type": "GA4",
            "url": "https://www.google-analytics.com/g/collect?v=2&en=scroll",
            "event_name": "Scroll Depth",
            "is_scroll_event": True,
            "percent": 50,
        }
    ]
    r = _build_analysis_result([], ga4_only, audit_mode="adobe_launch")
    assert r["result"] == "INFO"
    assert r["adobe_analytics_scroll_count"] == 0
    assert r["adobe_analytics_scroll_pev2_count"] == 0

    empty = _build_analysis_result([], [], audit_mode="adobe_launch")
    assert empty["result"] == "INFO"


def test_adobe_mode_still_passes_any_b_ss_without_pev2_check():
    scroll = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "page view",
            "is_aa_scroll_beacon": False,
        }
    ]
    r = _build_analysis_result([], scroll, audit_mode="adobe")
    assert r["result"] == "PASS"
    assert r["adobe_analytics_scroll_pev2_count"] == 0


def test_aep_mode_requires_websdk_ee_or_interact_not_classic_aa():
    """AEP Accurate requires /ee or /interact during scroll — classic /b/ss/ alone is Dark."""
    aa_only = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 75",
            "is_aa_scroll_beacon": True,
        }
    ]
    r = _build_analysis_result([], aa_only, audit_mode="aep_websdk")
    assert r["result"] == "FAIL"
    assert r["websdk_scroll_count"] == 0

    # Page-view Edge during scroll is NOT enough — need scroll-shaped XDM.
    pageview_edge = [
        {
            "type": "WebSDK",
            "url": "https://edge.adobedc.net/ee/v1/interact?configId=x",
            "post_data": '{"events":[{"xdm":{"eventType":"web.webpagedetails.pageViews"}}]}',
            "is_scroll_event": False,
        }
    ]
    r_pv = _build_analysis_result([], pageview_edge, audit_mode="aep_websdk")
    assert r_pv["result"] == "FAIL"

    websdk = [
        {
            "type": "WebSDK",
            "url": "https://edge.adobedc.net/ee/v1/interact?configId=x",
            "scroll_percent": 50,
            "scroll_bucket": 50,
            "is_scroll_event": True,
            "post_data": '{"events":[{"xdm":{"eventType":"web.webinteraction.scroll"}}]}',
        }
    ]
    r2 = _build_analysis_result([], websdk, audit_mode="aep_websdk")
    assert r2["result"] == "PASS"
    assert r2["websdk_scroll_count"] == 1


def test_aep_mode_empty_scroll_is_fail():
    r = _build_analysis_result([], [], audit_mode="aep_websdk")
    assert r["result"] == "FAIL"
    assert r["websdk_scroll_count"] == 0


def test_aa_beacon_pev2_reads_query_string():
    u = "https://x.sc.omtrdc.net/b/ss/rsid/1?ns=1&pev2=scroll%2075&pe=lnk_o"
    assert _aa_beacon_pev2(u, None) == "scroll 75"


def test_adobe_aa_pev2_milestones_summary_matches_scroll_depths():
    scroll = [
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 25",
            "is_aa_scroll_beacon": True,
        },
        {
            "type": _AA,
            "url": "https://metrics.example.com/b/ss/rsid/1",
            "aa_pev2": "scroll 100",
            "is_aa_scroll_beacon": True,
        },
    ]
    r = _build_analysis_result([], scroll, audit_mode="adobe_launch")
    s = r["adobe_aa_scroll_milestones_summary"]
    assert "25%=yes" in s and "50%=yes" in s and "75%=yes" in s and "100%=yes" in s


def test_parse_datalayer_scroll_percent_from_scroll_object():
    push = {"event": "scrollInteraction", "scroll": {"percent": 75, "subtype": "Vertical scroll"}}
    assert _parse_datalayer_scroll_percent(push) == 75


def test_compute_datalayer_scroll_milestones_partial():
    pushes = [
        {"event": "scrollInteraction", "scroll": {"percent": 25}},
        {"event": "scrollInteraction", "scroll": {"percent": 50}},
    ]
    meta = compute_datalayer_scroll_milestones(pushes)
    assert meta["datalayer_scroll_milestones_all_met"] is False
    assert meta["datalayer_scroll_milestones_met_count"] == 2


def test_merge_scroll_datalayer_milestones_attaches_to_results():
    base = {"result": "FAIL", "adobe_analytics_scroll_pev2_count": 0}
    merged = merge_scroll_datalayer_milestones(
        base,
        [{"event": "scrollInteraction", "scroll": {"percent": 100}}],
    )
    assert merged["datalayer_scroll_milestones_all_met"] is True


def test_websdk_extract_scroll_percent_from_web_interaction_name():
    """Healed AEP scroll rules stamp milestones on web.webInteraction.name (25%/50%/…)."""
    from core.interaction.scroll_engine import _extract_websdk_scroll_percent_from_request

    post = json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webinteraction.scroll",
                "web": {"webInteraction": {"name": "75%", "type": "other"}},
            }
        }]
    })
    out = _extract_websdk_scroll_percent_from_request(
        "https://edge.adobedc.net/ee/v1/interact", post
    )
    assert out["scroll_percent"] == 75
    assert out["scroll_bucket"] == 75
