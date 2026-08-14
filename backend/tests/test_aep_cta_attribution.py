"""CTA verdict uses link-click fields from the payload, not first-event / label heuristics."""

import json

from core.platform.aep_websdk.xdm_utils import (
    dedupe_aep_hits_by_payload,
    describe_aep_cta_miss_reason,
    enrich_aep_cta_hits_link_click_fields,
    extract_link_click_fields_from_post_data,
)


def _batched_pageview_then_linkclick():
    return json.dumps({
        "events": [
            {
                "xdm": {
                    "eventType": "web.webPageDetails.pageView",
                    "web": {"webPageDetails": {"pageViews": {"value": 1}}},
                }
            },
            {
                "xdm": {
                    "eventType": "web.webinteraction.linkClicks",
                    "web": {
                        "webInteraction": {
                            "name": "internal-analytics-name",
                            "linkClicks": {"value": 1},
                        }
                    },
                }
            },
        ]
    })


def test_extract_link_click_fields_skips_leading_pageview():
    fields = extract_link_click_fields_from_post_data(_batched_pageview_then_linkclick())
    assert fields["event_type"] == "web.webinteraction.linkclicks"
    assert fields["link_clicks_value"] == 1
    assert fields["link_name"] == "internal-analytics-name"


def test_enrich_hit_overwrites_first_event_type_bias():
    raw_hit = {
        "url": "https://smetrics.example.com/ee/va6/v1/interact",
        "post_data": _batched_pageview_then_linkclick(),
        "event_type": "web.webPageDetails.pageView",
        "link_clicks_value": None,
    }
    enriched = enrich_aep_cta_hits_link_click_fields([raw_hit])[0]
    assert enriched["event_type"] == "web.webinteraction.linkclicks"
    assert enriched["link_clicks_value"] == 1


def test_describe_miss_empty_edge_payload():
    msg = describe_aep_cta_miss_reason([
        {"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": ""},
    ])
    assert "no readable XDM" in msg


def test_describe_miss_pageview_only():
    body = json.dumps({
        "events": [{
            "xdm": {
                "eventType": "web.webPageDetails.pageView",
                "web": {"webPageDetails": {"pageViews": {"value": 1}}},
            }
        }]
    })
    msg = describe_aep_cta_miss_reason([
        {"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": body},
    ])
    assert "page-view" in msg.lower()
    assert "linkClicks" in msg


def test_dedupe_aep_hits_drops_sendbeacon_mirror_only():
    body = _batched_pageview_then_linkclick()
    hits = [
        {"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": body},
        {"url": "https://edge.adobedc.net/ee/va6/v1/collect", "post_data": body, "via_sendbeacon": True},
    ]
    assert len(dedupe_aep_hits_by_payload(hits)) == 1
