"""Phase 1 — CDP vs hook beacon dedupe + POST body fallback flags."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from core.browser.cdp_network_collector import CdpNetworkCollector
from tests.support.detection_fixtures import load_beacon


def test_cdp_and_hook_same_request_recorded_once():
    beacon = load_beacon("launch_post_click")
    collector = CdpNetworkCollector(page_id="p1", interaction_id="i1")

    cdp_entry = collector.record_request(
        url=beacon["url"],
        method="POST",
        post_data=beacon["body"],
        source="cdp",
        request_id="req-1",
    )
    hook_entry = collector.record_request(
        url=beacon["url"],
        method="POST",
        post_data=beacon["body"],
        source="sendBeacon",
        request_id="",
    )

    assert cdp_entry.get("is_duplicate") is not True
    assert hook_entry.get("is_duplicate") is True
    assert hook_entry.get("duplicate_of")
    assert len(collector.requests) == 1
    assert collector.summary()["beacon_count"] == 1


def test_hook_then_cdp_prefers_cdp_record():
    beacon = load_beacon("launch_post_click")
    collector = CdpNetworkCollector(page_id="p1")

    collector.record_request(
        url=beacon["url"],
        method="POST",
        post_data=beacon["body"],
        source="fetch_keepalive",
    )
    cdp_entry = collector.record_request(
        url=beacon["url"],
        method="POST",
        post_data=beacon["body"],
        source="cdp",
        request_id="req-99",
    )

    assert len(collector.requests) == 1
    assert collector.requests[0]["source"] == "cdp"
    assert collector.requests[0]["request_id"] == "req-99"
    assert cdp_entry["request_id"] == "req-99"
    assert collector.summary()["beacon_count"] == 1


def test_distinct_beacons_not_deduped():
    collector = CdpNetworkCollector(page_id="p1")
    click = load_beacon("launch_post_click")
    pageview = load_beacon("launch_post_pageview")

    collector.record_request(
        url=click["url"], method="POST", post_data=click["body"], source="cdp", request_id="a"
    )
    collector.record_request(
        url=pageview["url"], method="POST", post_data=pageview["body"], source="cdp", request_id="b"
    )

    assert len(collector.requests) == 2
    assert collector.summary()["beacon_count"] == 2


def test_cachebuster_query_still_dedupes():
    beacon = load_beacon("launch_get_click")
    collector = CdpNetworkCollector()
    base = beacon["url"]
    collector.record_request(url=base + "&_ts=1", method="GET", source="cdp", request_id="1")
    dup = collector.record_request(url=base + "&_ts=2", method="GET", source="sendBeacon")
    assert dup.get("is_duplicate") is True
    assert len(collector.requests) == 1


def test_aep_body_unavailable_flag():
    """Missing inline post_data + hasPostData must flag body_unavailable (not silent empty)."""
    collector = CdpNetworkCollector()
    entry = collector.record_request(
        url="https://edge.adobedc.net/ee/v1/interact?configId=abc",
        method="POST",
        post_data="",
        source="cdp",
        request_id="rid-empty",
        has_post_data=True,
    )
    assert entry.get("body_unavailable") is True
    assert entry.get("body") == ""


@pytest.mark.asyncio
async def test_resolve_pending_post_data_fills_body():
    collector = CdpNetworkCollector()
    entry = collector.record_request(
        url="https://example.com/b/ss/rsid/1",
        method="POST",
        post_data="",
        source="cdp",
        request_id="rid-1",
        has_post_data=True,
    )
    assert entry.get("body_unavailable") is True

    class _Tab:
        async def send(self, cmd):
            # nodriver passes a command object; ignore and return post data payload
            return MagicMock(post_data="pe=lnk_o&pev2=ClickAction&pageName=home")

    filled = await collector.resolve_pending_post_data(_Tab(), timeout_s=2.0)
    assert filled == 1
    assert entry.get("body_unavailable") is False
    assert "pe=lnk_o" in str(entry.get("body") or "")


@pytest.mark.asyncio
async def test_resolve_pending_post_data_timeout_keeps_flag():
    collector = CdpNetworkCollector()
    entry = collector.record_request(
        url="https://edge.adobedc.net/ee/v1/interact?configId=abc",
        method="POST",
        post_data="",
        source="cdp",
        request_id="rid-slow",
        has_post_data=True,
    )

    class _Tab:
        async def send(self, cmd):
            await asyncio.sleep(3.0)
            return MagicMock(post_data='{"events":[]}')

    filled = await collector.resolve_pending_post_data(_Tab(), timeout_s=0.05)
    assert filled == 0
    assert entry.get("body_unavailable") is True
