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
