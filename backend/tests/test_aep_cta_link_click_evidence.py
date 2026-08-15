"""AEP CTA probe must require positive link-click XDM, not page-view-only beacons."""

import json

from core.platform.aep_websdk.xdm_utils import aep_post_data_is_link_click_evidence


def _pageview_only():
    return json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webPageDetails.pageView",
                "web": {"webPageDetails": {"pageViews": {"value": 1}, "name": "Home"}},
            }
        }]
    })


def _pageview_no_event_type():
    return json.dumps({
        "events": [{
            "xdm": {
                "web": {"webPageDetails": {"pageViews": {"value": 1}, "name": "Home"}},
            }
        }]
    })


def _linkclick():
    return json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webinteraction.linkClicks",
                "web": {
                    "webInteraction": {
                        "name": "Shop Now",
                        "linkClicks": {"value": 1},
                    }
                },
            }
        }]
    })


def test_pageview_only_is_not_link_click_evidence():
    assert aep_post_data_is_link_click_evidence(_pageview_only()) is False


def test_pageview_without_event_type_is_not_link_click_evidence():
    assert aep_post_data_is_link_click_evidence(_pageview_no_event_type()) is False


def test_linkclick_is_link_click_evidence():
    assert aep_post_data_is_link_click_evidence(_linkclick()) is True


def test_pageview_with_stray_webinteraction_not_link_click_evidence():
    """pageView eventType must not count even if webInteraction is present without linkClicks."""
    body = json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webPageDetails.pageView",
                "web": {
                    "webPageDetails": {"pageViews": {"value": 1}},
                    "webInteraction": {"name": "WHAT'S NEW", "URL": "https://example.com/new"},
                },
            }
        }]
    })
    assert aep_post_data_is_link_click_evidence(body) is False


def test_plural_pageview_event_type_not_link_click_evidence():
    body = json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webPageDetails.pageViews",
                "web": {
                    "webPageDetails": {
                        "pageViews": {"value": 1},
                        "URL": "https://luma.enablementadobe.com/cart",
                    }
                },
            }
        }]
    })
    assert aep_post_data_is_link_click_evidence(body) is False
