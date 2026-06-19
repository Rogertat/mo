from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


def test_ga4_batched_ep_params_do_not_smear_across_events():
    """
    GA4 can batch multiple en=... in one request while only including ep.* params
    for one of those events. We should not copy ep.* values onto other events.
    """
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    query = "v=2&tid=G-TEST&dl=https%3A%2F%2Fwww.example.com%2F&dt=Example"
    body = (
        "en=Banner_Click&en=Scroll&"
        "ep.event_details=Book%20a%20Discovery%20Call&"
        "ep.event_category=Hero%20Banner"
    )
    events = engine._parse_ga4_collect_events(query=query, post_data=body, fallback_url="https://www.example.com/")
    assert len(events) == 2

    banner = events[0]
    scroll = events[1]

    assert banner["eventName"] == "Banner_Click"
    assert scroll["eventName"] == "Scroll"
    assert banner.get("parameters", {}).get("ep.event_details") == "Book a Discovery Call"
    assert "ep.event_details" not in (scroll.get("parameters") or {})


def test_ga4_collect_detection_accepts_google_host_g_collect():
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    assert engine._is_ga4_collect("www.google.com", "/g/collect") is True


def test_ga4_collect_detection_rejects_google_ccm_collect_path():
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    assert engine._is_ga4_collect("www.google.com", "/ccm/collect") is False


def test_ga4_collect_post_body_en_does_not_duplicate_query_en():
    """
    GA4 POST /g/collect often repeats en=page_view in both the query string and body.
    DevTools shows one request; we must not count two
    that as two page_view events.
    """
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    query = "v=2&tid=G-46FG1JQQ8K&dl=https%3A%2F%2Fwww.uob.com.sg%2F&en=page_view"
    body = "en=page_view&_et=1"
    events = engine._parse_ga4_collect_events(query=query, post_data=body, fallback_url="https://www.uob.com.sg/")
    page_views = [e for e in events if e.get("eventName") == "page_view"]
    assert len(page_views) == 1


def test_ga4_collect_ignores_ccm_collect_url_even_with_page_view_en():
    """Google Ads /ccm/collect sends en=page_view but must never be treated as GA4."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    assert engine._is_ga4_collect("www.google.com", "/ccm/collect") is False


def test_duplicate_page_view_not_flagged_for_single_g_collect_request():
    """One /g/collect with page_view in query+body must not produce duplicate evidence."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    query = "v=2&tid=G-TEST&dl=https%3A%2F%2Fwww.uob.com.sg%2F&en=page_view"
    body = "en=page_view&_et=1"
    engine._append_ga4_collect_events(
        request_url="https://analytics.google.com/g/collect?v=2",
        query=query,
        post_data=body,
        fallback_url="https://www.uob.com.sg/",
    )
    events = list(engine.ga4_hits)
    assert len(events) == 1
    assert engine._duplicate_ga4_collect_evidence(events, "https://www.uob.com.sg/") == []


def test_duplicate_page_view_flagged_for_two_g_collect_requests():
    """Two distinct /g/collect page_view calls on the same page should be flagged."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    for _ in range(2):
        engine._append_ga4_collect_events(
            request_url="https://analytics.google.com/g/collect?v=2",
            query="v=2&tid=G-TEST&dl=https%3A%2F%2Fwww.uob.com.sg%2F&en=page_view",
            post_data="",
            fallback_url="https://www.uob.com.sg/",
        )
    events = list(engine.ga4_hits)
    assert len(events) == 2
    dup = engine._duplicate_ga4_collect_evidence(events, "https://www.uob.com.sg/")
    assert len(dup) == 1
    assert "page_view" in dup[0]
    assert "g/collect requests=2" in dup[0]


def test_batched_events_in_one_g_collect_request_are_not_duplicates():
    """page_view + user_engagement in one batched /g/collect is not a duplicate page_view."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    engine._append_ga4_collect_events(
        request_url="https://analytics.google.com/g/collect?v=2",
        query="v=2&tid=G-TEST&dl=https%3A%2F%2Fwww.example.com%2F",
        post_data="en=page_view&en=user_engagement",
        fallback_url="https://www.example.com/",
    )
    page_views = [e for e in engine.ga4_hits if e.get("eventName") == "page_view"]
    assert len(page_views) == 1
    assert engine._duplicate_ga4_collect_evidence(engine.ga4_hits, "https://www.example.com/") == []


def test_ga4_collect_normalizes_cr_lf_separated_event_batches():
    """GA4 sometimes joins batched events with \\r + space instead of '&' in the POST body."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    query = "v=2&tid=G-TEST&dl=https%3A%2F%2Fxerabank.xerago.com%2Fcontact.html"
    body = (
        "en=formLoad&ep.formName=Contact%20Us%20form&ep.formCategory=Load&_et=3\r "
        "en=Scroll%20Depth&ep.category=Scroll%20Depth&_et=23\r "
        "en=formStart&ep.formName=Contact%20Us%20form&ep.formCategory=Start&_et=2159"
    )
    events = engine._parse_ga4_collect_events(query=query, post_data=body, fallback_url="https://x.example/contact.html")
    names = [(e.get("eventName") or "").strip() for e in events]
    assert names == ["formLoad", "Scroll Depth", "formStart"]
    assert events[0].get("parameters", {}).get("ep.formCategory") == "Load"


def test_ga4_collect_parses_formstart_camelcase_in_post_body():
    """GTM/GA4 often sends en=formStart (camelCase) in batched POST payloads (e.g. Xera Bank contact form)."""
    engine = AdvancedAnalyticsAuditEngine(db=None, shared_browser=None, shared_context=None, audit_type="gtm")
    query = "v=2&tid=G-TEST&dl=https%3A%2F%2Fxerabank.xerago.com%2Fcontact.html"
    body = (
        "en=formLoad&ep.formName=Contact%20Us%20form&ep.formCategory=Load&"
        "en=formStart&ep.formName=Contact%20Us%20form&ep.formCategory=Start"
    )
    events = engine._parse_ga4_collect_events(query=query, post_data=body, fallback_url="https://xerabank.xerago.com/contact.html")
    names = [(e.get("eventName") or "").strip() for e in events]
    assert "formLoad" in names
    assert "formStart" in names
    start_ev = next(e for e in events if (e.get("eventName") or "") == "formStart")
    assert start_ev.get("parameters", {}).get("ep.formCategory") == "Start"
    assert "Contact" in (start_ev.get("parameters", {}).get("ep.formName") or "")
