"""Phase 1 integration — page_post_beacon fixture evaluates as Launch click evidence."""

from __future__ import annotations

from core.audit.cdp_slice.beacon import (
    classify_platform,
    is_click_beacon,
    is_page_view_beacon,
    pick_evidence_beacon,
)
from core.browser.cdp_network_collector import CdpNetworkCollector
from core.platform.ids import PLATFORM_LAUNCH
from tests.support.detection_fixtures import (
    PAGES_DIR,
    fetch_fixture_page,
    load_beacon,
    start_fixture_server,
)


def test_page_post_beacon_html_served_and_matches_click_fixture():
    click = load_beacon("launch_post_click")
    with start_fixture_server() as base_url:
        html = fetch_fixture_page(base_url, "page_post_beacon.html")
    assert click["body"] in html
    assert (PAGES_DIR / "page_post_beacon.html").is_file()


def test_page_scan_post_beacon_click_evidence():
    """Collector + classifiers treat the POST Launch body as click evidence (not page view)."""
    click = load_beacon("launch_post_click")
    pageview = load_beacon("launch_post_pageview")

    collector = CdpNetworkCollector(page_id="fixture-post", interaction_id="cta")
    # Simulate destination page-view arriving first (common race), then POST click body.
    collector.record_request(
        url=pageview["url"],
        method="POST",
        post_data=pageview["body"],
        source="cdp",
        request_id="pv-1",
    )
    collector.record_request(
        url=click["url"],
        method="POST",
        post_data=click["body"],
        source="cdp",
        request_id="clk-1",
    )
    # Hook duplicate of the click must not inflate counts.
    collector.record_request(
        url=click["url"],
        method="POST",
        post_data=click["body"],
        source="sendBeacon",
    )

    beacons = collector.qualifying_beacons()
    assert len(beacons) == 2
    assert all(classify_platform(b["url"]) == PLATFORM_LAUNCH or b.get("platform") == PLATFORM_LAUNCH for b in beacons)

    evidence = pick_evidence_beacon(beacons, PLATFORM_LAUNCH, prefer="click")
    assert evidence is not None
    body = str(evidence.get("body") or evidence.get("post_data") or "")
    url = str(evidence.get("url") or "")
    assert is_click_beacon(PLATFORM_LAUNCH, url, body) is True
    assert is_page_view_beacon(PLATFORM_LAUNCH, url, body) is False
    assert "pe=lnk_o" in body
