"""Phase 4 integration — delayed click after navigation page-view."""

from __future__ import annotations

import asyncio
import time

import pytest

from core.audit.cdp_slice.beacon import (
    is_click_beacon,
    is_page_view_beacon,
    pick_evidence_beacon,
)
from core.audit.cdp_slice.runtime import (
    wait_for_expected_beacon,
    wait_for_platform_beacon,
)
from core.platform.ids import PLATFORM_LAUNCH
from tests.support.detection_fixtures import (
    PAGES_DIR,
    fetch_fixture_page,
    load_beacon,
    start_fixture_server,
)


def _item(fixture: dict) -> dict:
    return {
        "url": fixture["url"],
        "body": fixture.get("body") or "",
        "platform": PLATFORM_LAUNCH,
        "source": "test",
        "t": time.time(),
    }


@pytest.mark.asyncio
async def test_click_navigation_delayed_beacon_wait_and_evidence():
    """Fixture contract: dest page-view first, then lnk_o ~400ms later.

    Kind-aware wait + honest pick must select the click beacon; the legacy
    platform-only wait returns early on the page-view (regression guard).
    """
    pageview = load_beacon("launch_get_pageview")
    click = load_beacon("launch_post_click")
    dest_html = (PAGES_DIR / "page_click_delayed_beacon_dest.html").read_text(
        encoding="utf-8"
    )
    assert "pe=lnk_o" in dest_html
    assert "400" in dest_html

    bucket: list[dict] = []

    async def injector() -> None:
        await asyncio.sleep(0.05)
        bucket.append(_item(pageview))
        await asyncio.sleep(0.4)
        bucket.append(_item(click))

    # Legacy wait exits on first platform beacon (page-view).
    early_bucket: list[dict] = []

    async def early_injector() -> None:
        await asyncio.sleep(0.05)
        early_bucket.append(_item(pageview))
        await asyncio.sleep(0.4)
        early_bucket.append(_item(click))

    early_task = asyncio.create_task(early_injector())
    early_ok = await wait_for_platform_beacon(
        early_bucket, PLATFORM_LAUNCH, 2.0, since=0
    )
    await asyncio.sleep(0.05)
    assert early_ok is True
    assert len(early_bucket) == 1  # returned before delayed click landed
    await early_task

    task = asyncio.create_task(injector())
    matched = await wait_for_expected_beacon(
        bucket,
        PLATFORM_LAUNCH,
        2.0,
        kind="click",
        since=0,
        grace_after_match_s=0.15,
    )
    await task
    assert matched is not None
    assert is_click_beacon(
        PLATFORM_LAUNCH,
        str(matched.get("url") or ""),
        str(matched.get("body") or ""),
    )

    evidence = pick_evidence_beacon(bucket, PLATFORM_LAUNCH, prefer="click")
    assert evidence is not None
    assert "pe=lnk_o" in str(evidence.get("body") or "")
    assert not is_page_view_beacon(
        PLATFORM_LAUNCH,
        str(evidence.get("url") or ""),
        str(evidence.get("body") or ""),
    )


def test_delayed_beacon_fixture_pages_served():
    with start_fixture_server() as base_url:
        src = fetch_fixture_page(base_url, "page_click_delayed_beacon.html")
        dest = fetch_fixture_page(base_url, "page_click_delayed_beacon_dest.html")
    assert "cta-nav" in src
    assert "page_click_delayed_beacon_dest" in src
    assert "pe=lnk_o" in dest
