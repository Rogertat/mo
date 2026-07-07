"""Tests for event-type-aware interaction counting (the navigation page-view false-positive fix).

Background: alloy sends BOTH page-views and link-clicks to the same /ee/v1/interact endpoint, so a
URL-only beacon count marks a navigating click as 'tracked' because the destination page fires a
page-view. interaction_count must exclude AEP page-view-only beacons, while never suppressing Adobe
Analytics (/b/ss/), GA4, or unparseable AEP beacons.
"""
import json

from services.interaction_probes.beacon_capture import (
    CapturedBeacon,
    CaptureResult,
    aep_event_type_is_interaction,
    aep_event_types,
    beacon_is_interaction,
)

EE_URL = "https://adobedc.demdex.net/ee/v1/interact?configId=abc"
BSS_URL = "https://example.com/b/ss/rsid/1/JS-2.0/s12345"
GA4_URL = "https://www.google-analytics.com/g/collect?v=2&en=click"


def _pageview_body():
    return json.dumps({"events": [{"xdm": {
        "eventType": "web.webPageDetails.pageView",
        "web": {"webPageDetails": {"pageViews": {"value": 1}, "name": "Home"}},
    }}]})


def _linkclick_body():
    return json.dumps({"events": [{"xdm": {
        "eventType": "web.webinteraction.linkClicks",
        "web": {"webInteraction": {"linkClicks": {"value": 1}, "name": "CTA"}},
    }}]})


def test_aep_event_types_parses_event_type():
    assert aep_event_types(_pageview_body()) == ["web.webpagedetails.pageview"]
    assert aep_event_types(_linkclick_body()) == ["web.webinteraction.linkclicks"]


def test_aep_event_types_handles_garbage():
    assert aep_event_types("") == []
    assert aep_event_types("not json") == []
    assert aep_event_types(json.dumps({"events": []})) == []
    assert aep_event_types(json.dumps({"foo": "bar"})) == []


def test_pageview_only_ee_beacon_is_not_interaction():
    b = CapturedBeacon(url=EE_URL, post_data=_pageview_body())
    assert beacon_is_interaction(b) is False


def test_linkclick_ee_beacon_is_interaction():
    b = CapturedBeacon(url=EE_URL, post_data=_linkclick_body())
    assert beacon_is_interaction(b) is True


def test_mixed_ee_beacon_counts_as_interaction():
    body = json.dumps({"events": [
        {"xdm": {"eventType": "web.webPageDetails.pageView"}},
        {"xdm": {"eventType": "web.webinteraction.linkClicks"}},
    ]})
    assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data=body)) is True


def test_adobe_analytics_pageview_not_counted():
    # s.t() page view: no pe= / pev2 -> not an interaction.
    assert beacon_is_interaction(CapturedBeacon(url=BSS_URL, post_data="")) is False


def test_adobe_analytics_link_event_counted():
    # s.tl() link/custom event carries pe= -> interaction.
    assert beacon_is_interaction(CapturedBeacon(url=BSS_URL + "?pe=lnk_o&pev2=foo", post_data="")) is True


def test_adobe_analytics_pe_in_post_body_counted():
    # AA POSTs when the request is long — pe in the body still counts.
    assert beacon_is_interaction(CapturedBeacon(url=BSS_URL, post_data="ndh=1&pe=lnk_o&pev2=x")) is True


def test_ga4_event_counted():
    assert beacon_is_interaction(CapturedBeacon(url=GA4_URL, post_data="")) is True  # en=click


def test_ga4_pageview_not_counted():
    pv = "https://www.google-analytics.com/g/collect?v=2&en=page_view"
    assert beacon_is_interaction(CapturedBeacon(url=pv, post_data="")) is False


def test_ga4_event_in_post_body_counted():
    # Batched GA4 POST: event name only in the body.
    url = "https://www.google-analytics.com/g/collect?v=2&tid=G-XXX"
    assert beacon_is_interaction(CapturedBeacon(url=url, post_data="en=select_item&pr1=abc")) is True


def test_ga4_background_ping_not_counted():
    # No readable en anywhere (opaque ping fired during a hover/click window) -> must NOT count,
    # else it false-passes the probe (the demo.extension.jajuma.de bug).
    url = "https://www.google-analytics.com/g/collect?v=2&tid=G-XXX"
    assert beacon_is_interaction(CapturedBeacon(url=url, post_data="")) is False
    pv_body = "https://www.google-analytics.com/g/collect?v=2&tid=G-XXX"
    assert beacon_is_interaction(CapturedBeacon(url=pv_body, post_data="en=page_view&dl=x")) is False


def test_ga4_user_engagement_not_counted():
    # gtag fires en=user_engagement on visibilitychange/pagehide — i.e. when a probed click navigates
    # away. Must NOT count, or the navigation false-pass returns on every GA4 site.
    base = "https://www.google-analytics.com/g/collect?v=2&en=user_engagement"
    assert beacon_is_interaction(CapturedBeacon(url=base, post_data="")) is False
    for ev in ("session_start", "first_visit"):
        u = f"https://www.google-analytics.com/g/collect?v=2&en={ev}"
        assert beacon_is_interaction(CapturedBeacon(url=u, post_data="")) is False


def test_ga4_crlf_batch_pageview_last_not_counted():
    # Real GA4 batched POSTs are CRLF-delimited. A page_view as the last param on a line must still
    # be excluded — the capture group must stop at \r, not swallow it into "page_view\r".
    url = "https://www.google-analytics.com/g/collect?v=2&tid=G-XXX"
    assert beacon_is_interaction(CapturedBeacon(url=url, post_data="dl=x&en=page_view\r\nv=2&en=user_engagement\r\n")) is False
    # but a real click event in a CRLF batch still counts
    assert beacon_is_interaction(CapturedBeacon(url=url, post_data="dl=x&en=select_item\r\n")) is True


def test_aep_decisioning_proposition_not_counted():
    # Target/AJO offers fire decisioning.propositionDisplay/Fetch on page load -> not interactions.
    for et in ("decisioning.propositionDisplay", "decisioning.propositionFetch"):
        body = json.dumps({"events": [{"xdm": {"eventType": et}}]})
        assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data=body)) is False
    # page-view + proposition together (typical page load) -> still not an interaction
    body = json.dumps({"events": [
        {"xdm": {"eventType": "web.webPageDetails.pageView"}},
        {"xdm": {"eventType": "decisioning.propositionDisplay"}},
    ]})
    assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data=body)) is False


def test_adobe_analytics_pev2_only_counted():
    # pev2 (link name) present without pe= still indicates a link/custom event.
    assert beacon_is_interaction(CapturedBeacon(url=BSS_URL + "?pev2=Nav%3AHome", post_data="")) is True


def test_unparseable_or_eventless_ee_beacon_not_counted():
    # AEP requires POSITIVE evidence of a non-page-view event. An /ee call we cannot parse, or one
    # with no events array (identity / consent / collect housekeeping calls), is NOT an interaction
    # — counting it would re-create the navigation false positive seen on Luma.
    assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data="")) is False
    assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data='{"foo":1}')) is False
    assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data='{"events":[]}')) is False


def test_interaction_count_excludes_pageview_but_tracking_count_does_not():
    result = CaptureResult(beacons=[
        CapturedBeacon(url=EE_URL, post_data=_pageview_body()),   # page view -> excluded
        CapturedBeacon(url=EE_URL, post_data=_linkclick_body()),  # link click -> counted
    ])
    assert result.tracking_count == 2
    assert result.interaction_count == 1


def test_interaction_count_zero_when_only_pageviews():
    result = CaptureResult(beacons=[
        CapturedBeacon(url=EE_URL, post_data=_pageview_body()),
        CapturedBeacon(url=EE_URL, post_data=_pageview_body()),
    ])
    assert result.tracking_count == 2
    assert result.interaction_count == 0  # the Luma case: clicks only ever produced page-views


def test_aep_pageview_plural_and_hyphen_not_counted():
    # Adobe's CANONICAL page-view eventType is the PLURAL web.webpagedetails.pageViews (observed live
    # on coca-cola, qualcomm, usbank); some sites send page-view (hyphen, e.g. mlb). Matching only the
    # literal singular silently let these through -> a navigation page-view counted as a click.
    for et in ("web.webPageDetails.pageViews", "web.webpagedetails.pageviews", "page-view",
               "page_view", "pageView", "pageViews"):
        body = json.dumps({"events": [{"xdm": {"eventType": et}}]})
        assert beacon_is_interaction(CapturedBeacon(url=EE_URL, post_data=body)) is False, et


def test_aep_event_type_is_interaction_spellings():
    # page views (any punctuation/plurality) and decisioning offers -> NOT interactions
    for et in ("web.webpagedetails.pageview", "web.webpagedetails.pageviews", "page-view",
               "page_view", "pageviews", "decisioning.propositiondisplay",
               "decisioning.propositionfetch", ""):
        assert aep_event_type_is_interaction(et) is False, et
    # real interactions -> interactions (must NOT be over-excluded by the normaliser)
    for et in ("web.webinteraction.linkclicks", "commerce.productviews", "session_10s_elapsed",
               "web.formfilledout"):
        assert aep_event_type_is_interaction(et) is True, et


def test_plural_pageview_navigation_does_not_false_pass():
    # Real-site reproduction with Adobe's plural spelling: a click navigates and the destination fires
    # only a plural page-view -> interaction_count must be 0 (no false pass), but a genuine link click
    # mixed in still counts.
    plural_pv = json.dumps({"events": [{"xdm": {"eventType": "web.webPageDetails.pageViews"}}]})
    only_pv = CaptureResult(beacons=[
        CapturedBeacon(url=EE_URL, post_data=plural_pv),
        CapturedBeacon(url=EE_URL, post_data=plural_pv),
    ])
    assert only_pv.tracking_count == 2
    assert only_pv.interaction_count == 0
    with_click = CaptureResult(beacons=[
        CapturedBeacon(url=EE_URL, post_data=plural_pv),
        CapturedBeacon(url=EE_URL, post_data=_linkclick_body()),
    ])
    assert with_click.interaction_count == 1
