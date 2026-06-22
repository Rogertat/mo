from datetime import datetime, timedelta

from services.adobe_analytics_beacon import classify_ss_beacon
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine


def test_multiple_server_calls_ignores_link_beacons():
    engine = AdvancedAnalyticsAuditEngine()
    start = datetime.now()
    timestamps = [
        (
            "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
            start + timedelta(seconds=0.5),
            "",
        ),
        (
            "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=Scroll",
            start + timedelta(seconds=1.0),
            "",
        ),
        (
            "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=CTA+Click",
            start + timedelta(seconds=1.5),
            "",
        ),
    ]

    analysis = engine._analyze_multiple_server_calls(timestamps, start)
    assert analysis["has_issue"] is False
    assert analysis["page_view_beacons"] == 1
    assert analysis["link_beacons"] == 2


def test_multiple_server_calls_flags_duplicate_page_views():
    engine = AdvancedAnalyticsAuditEngine()
    start = datetime.now()
    timestamps = [
        (
            "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
            start + timedelta(seconds=0.5),
            "",
        ),
        (
            "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
            start + timedelta(seconds=1.0),
            "",
        ),
        (
            "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
            start + timedelta(seconds=1.5),
            "",
        ),
    ]

    analysis = engine._analyze_multiple_server_calls(timestamps, start)
    assert analysis["has_issue"] is True
    assert analysis["severity"] == "CRITICAL"
    assert analysis["page_view_beacons"] == 3
    assert "s.t()" in analysis["root_cause"]


def test_classify_mixed_beacon_kinds():
    page = classify_ss_beacon("https://metrics.example.com/b/ss/rsid/1?pageName=Home")
    link = classify_ss_beacon(
        "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=Add+To+Cart"
    )
    assert page["method"] == "s.t"
    assert link["method"] == "s.tl"
