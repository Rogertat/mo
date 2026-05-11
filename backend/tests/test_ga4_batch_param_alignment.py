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
