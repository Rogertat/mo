"""Unit tests for Launch CTA miss-reason taxonomy."""

from core.platform.launch.analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
)
from core.platform.launch.miss_reason import (
    REASON_CLICK_FAILED,
    REASON_NAVIGATED_BEFORE_CAPTURE,
    REASON_NO_TRACKING_REQUEST,
    REASON_POPUP_BLOCKED,
    REASON_TRACKING_NOT_INTERACTION,
    describe_launch_cta_miss_reason,
    launch_window_has_qualifying_link,
)


def test_miss_empty_window():
    code, msg = describe_launch_cta_miss_reason([])
    assert code == REASON_NO_TRACKING_REQUEST
    assert "`/b/ss/`" in msg


def test_miss_navigated_empty_window():
    code, msg = describe_launch_cta_miss_reason([], navigated=True)
    assert code == REASON_NAVIGATED_BEFORE_CAPTURE
    assert "Navigation" in msg


def test_miss_click_error():
    code, msg = describe_launch_cta_miss_reason(
        [],
        click_error="Timeout 4000ms exceeded.",
        timed_out=True,
    )
    assert code == REASON_CLICK_FAILED
    assert "Timeout" in msg


def test_miss_popup_blocked():
    code, msg = describe_launch_cta_miss_reason([], popup_blocked=True)
    assert code == REASON_POPUP_BLOCKED


def test_miss_page_view_only():
    calls = [
        {
            "url": "https://example.com/b/ss/rsid/1/H.26.2/",
            "post_data": "pageName=home",
            "classification": {"kind": BEACON_KIND_PAGE_VIEW, "pe": ""},
        }
    ]
    code, msg = describe_launch_cta_miss_reason(calls)
    assert code == REASON_TRACKING_NOT_INTERACTION
    assert "page-view" in msg.lower() or "s.tl()" in msg


def test_launch_window_has_qualifying_link_true():
    calls = [
        {
            "url": "https://example.com/b/ss/rsid/1/H.26.2/?pe=lnk_o&pev2=Buy",
            "post_data": "",
            "classification": {"kind": BEACON_KIND_INTERACTION, "pe": "lnk_o"},
        }
    ]
    assert launch_window_has_qualifying_link(calls) is True


def test_launch_window_has_qualifying_link_false_for_page_view():
    calls = [
        {
            "url": "https://example.com/b/ss/rsid/1/H.26.2/",
            "post_data": "pageName=home",
            "classification": {"kind": BEACON_KIND_PAGE_VIEW, "pe": ""},
        }
    ]
    assert launch_window_has_qualifying_link(calls) is False
