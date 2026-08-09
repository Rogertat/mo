"""Phase 1 — Launch/GTM/AEP beacon classification (URL + POST body)."""

from __future__ import annotations

from core.audit.cdp_slice.beacon import (
    classify_platform,
    extract_beacon_params,
    extract_payload_summary,
    is_click_beacon,
    is_page_view_beacon,
    is_scroll_beacon,
)
from core.platform.ids import PLATFORM_GTM, PLATFORM_LAUNCH
from tests.support.detection_fixtures import load_beacon


def _parts(name: str):
    data = load_beacon(name)
    return data["platform"], data["url"], data.get("body") or ""


def test_launch_post_click_is_click_not_pageview():
    platform, url, body = _parts("launch_post_click")
    assert is_click_beacon(platform, url, body) is True
    assert is_page_view_beacon(platform, url, body) is False


def test_launch_post_pageview_detected():
    platform, url, body = _parts("launch_post_pageview")
    assert is_page_view_beacon(platform, url, body) is True
    assert is_click_beacon(platform, url, body) is False


def test_launch_get_click_unchanged():
    platform, url, body = _parts("launch_get_click")
    assert is_click_beacon(platform, url, body) is True
    assert is_page_view_beacon(platform, url, body) is False


def test_launch_get_pageview_unchanged():
    platform, url, body = _parts("launch_get_pageview")
    assert is_page_view_beacon(platform, url, body) is True
    assert is_click_beacon(platform, url, body) is False


def test_launch_empty_pe_and_no_pagename_is_not_pageview():
    """Unknown Launch hit (no pe, no pageName/g) must not default to page view."""
    url = "https://example.com/b/ss/examplersid/1/JS-2.22.0"
    body = "AQB=1&ndh=1&AQE=1"
    assert is_page_view_beacon(PLATFORM_LAUNCH, url, body) is False
    assert is_click_beacon(PLATFORM_LAUNCH, url, body) is False


def test_ga4_first_party_collect_detected():
    platform, url, body = _parts("gtm_first_party_collect")
    assert classify_platform(url) == PLATFORM_GTM
    assert platform == PLATFORM_GTM
    assert is_click_beacon(PLATFORM_GTM, url, body) is True
    assert is_page_view_beacon(PLATFORM_GTM, url, body) is False


def test_ga4_first_party_mp_collect_path_detected():
    """Path /mp/collect + tid/en shape must classify as GTM regardless of host."""
    url = "https://metrics.brand.example/mp/collect?v=2&tid=G-ABC123&en=page_view&cid=1.2"
    assert classify_platform(url) == PLATFORM_GTM
    assert is_page_view_beacon(PLATFORM_GTM, url, "") is True


def test_extract_payload_summary_reads_post_body():
    platform, url, body = _parts("launch_post_click")
    summary = extract_payload_summary(platform, url, body)
    assert summary.get("pe") == "lnk_o"
    assert summary.get("link_name") == "ClickAction"
    assert "event12" in str(summary.get("events") or "")
    assert summary.get("page_name") == "home:index"


def test_extract_beacon_params_body_wins_on_conflict():
    url = "https://example.com/b/ss/rsid/1?pe=lnk_o&pageName=from_query"
    body = "pe=lnk_o&pageName=from_body&events=event99"
    params = extract_beacon_params(PLATFORM_LAUNCH, url, body)
    assert (params.get("pageName") or [""])[0] == "from_body"
    assert (params.get("events") or [""])[0] == "event99"


def test_gtm_collect_fixtures_unchanged():
    p, url, body = _parts("gtm_collect_page_view")
    assert is_page_view_beacon(p, url, body) is True
    p, url, body = _parts("gtm_collect_click")
    assert is_click_beacon(p, url, body) is True


def test_launch_post_scroll_reads_body_events():
    url = "https://example.com/b/ss/rsid/1/JS-2.22.0"
    body = "events=event1%2Cscroll&pev2=ScrollDepth&pageName=home"
    assert is_scroll_beacon(PLATFORM_LAUNCH, url, body) is True
