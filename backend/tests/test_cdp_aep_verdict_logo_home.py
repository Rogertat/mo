"""CDP AEP verdict: Logo/Home must not PASS on destination page-view after redirect."""

import json

from core.audit.cdp_slice.beacon import aep_verdict_for_window
from core.platform.ids import PLATFORM_AEP_WEBSDK

EDGE = "https://edge.adobedc.net/ee/va6/v1/interact?configId=test"


def _pageview_item():
    body = json.dumps(
        {
            "events": [
                {
                    "xdm": {
                        "eventType": "web.webPageDetails.pageView",
                        "web": {
                            "webPageDetails": {
                                "pageViews": {"value": 1},
                                "name": "Home",
                            }
                        },
                    }
                }
            ]
        }
    )
    return {"platform": PLATFORM_AEP_WEBSDK, "url": EDGE, "body": body}


def _link_click_item(name: str = "Xera Bank — Home"):
    body = json.dumps(
        {
            "events": [
                {
                    "xdm": {
                        "eventType": "web.webinteraction.linkClicks",
                        "web": {
                            "webInteraction": {
                                "name": name,
                                "type": "other",
                                "linkClicks": {"value": 1},
                            }
                        },
                    }
                }
            ]
        }
    )
    return {"platform": PLATFORM_AEP_WEBSDK, "url": EDGE, "body": body}


def test_logo_home_pageview_only_is_dark_data():
    status, detail, _ = aep_verdict_for_window(
        "logo_home",
        [_pageview_item()],
        control_label="Xera Bank — Home",
    )
    assert status == "FAIL"
    assert "page view alone is not proof" in detail.lower() or "expected" in detail.lower()


def test_logo_home_link_click_is_accurate():
    status, detail, _ = aep_verdict_for_window(
        "logo_home",
        [_link_click_item()],
        control_label="Xera Bank — Home",
    )
    assert status == "PASS"


def test_logo_home_pageview_plus_unrelated_scroll_is_dark():
    scroll_body = json.dumps(
        {
            "events": [
                {
                    "xdm": {
                        "eventType": "web.webinteraction.scroll",
                        "web": {"webInteraction": {"name": "Scroll Depth 50"}},
                    }
                }
            ]
        }
    )
    status, _, _ = aep_verdict_for_window(
        "logo_home",
        [
            _pageview_item(),
            {"platform": PLATFORM_AEP_WEBSDK, "url": EDGE, "body": scroll_body},
        ],
        control_label="Xera Bank — Home",
    )
    assert status == "FAIL"
