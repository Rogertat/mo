"""Phase 4 — kind-aware beacon waits ignore wrong-kind platform traffic."""

from __future__ import annotations

import asyncio
import time

import pytest

from core.audit.cdp_slice.beacon import is_click_beacon
from core.audit.cdp_slice.runtime import wait_for_expected_beacon
from core.platform.ids import PLATFORM_LAUNCH
from tests.support.detection_fixtures import load_beacon


def _bucket_item(fixture: dict, *, platform: str = PLATFORM_LAUNCH) -> dict:
    return {
        "url": fixture["url"],
        "body": fixture.get("body") or "",
        "platform": platform,
        "source": "test",
        "t": time.time(),
    }


@pytest.mark.asyncio
async def test_wait_ignores_wrong_kind_platform_beacon():
    """Page-view first must not satisfy a click wait; delayed click is returned."""
    bucket: list[dict] = []
    pageview = load_beacon("launch_get_pageview")
    click = load_beacon("launch_post_click")

    async def injector() -> None:
        await asyncio.sleep(0.05)
        bucket.append(_bucket_item(pageview))
        await asyncio.sleep(0.4)
        bucket.append(_bucket_item(click))

    task = asyncio.create_task(injector())
    matched = await wait_for_expected_beacon(
        bucket,
        PLATFORM_LAUNCH,
        2.0,
        kind="click",
        since=0,
        grace_after_match_s=0.1,
    )
    await task
    assert matched is not None
    assert is_click_beacon(
        PLATFORM_LAUNCH,
        str(matched.get("url") or ""),
        str(matched.get("body") or ""),
    )
    assert "pe=lnk_o" in str(matched.get("body") or "")


@pytest.mark.asyncio
async def test_wait_timeout_returns_none_with_wrong_kind_present():
    bucket = [_bucket_item(load_beacon("launch_get_pageview"))]
    matched = await wait_for_expected_beacon(
        bucket,
        PLATFORM_LAUNCH,
        0.35,
        kind="click",
        since=0,
        grace_after_match_s=0.0,
    )
    assert matched is None
    assert len(bucket) == 1


@pytest.mark.asyncio
async def test_miss_timeout_exits_early_when_no_platform_traffic():
    """Dead probes should not burn the full wait when miss_timeout_s is set."""
    bucket: list[dict] = []
    started = time.monotonic()
    matched = await wait_for_expected_beacon(
        bucket,
        PLATFORM_LAUNCH,
        2.0,
        kind="click",
        since=0,
        grace_after_match_s=0.0,
        miss_timeout_s=0.25,
    )
    elapsed = time.monotonic() - started
    assert matched is None
    assert elapsed < 1.0, f"expected early miss exit, took {elapsed:.2f}s"


@pytest.mark.asyncio
async def test_grace_window_captures_companion_beacon():
    """After the expected kind arrives, grace keeps collecting companions."""
    bucket: list[dict] = []
    click = load_beacon("launch_post_click")
    companion = load_beacon("launch_get_pageview")

    async def injector() -> None:
        await asyncio.sleep(0.05)
        bucket.append(_bucket_item(click))
        await asyncio.sleep(0.2)
        bucket.append(_bucket_item(companion))

    task = asyncio.create_task(injector())
    matched = await wait_for_expected_beacon(
        bucket,
        PLATFORM_LAUNCH,
        2.0,
        kind="click",
        since=0,
        grace_after_match_s=0.5,
    )
    await task
    assert matched is not None
    assert is_click_beacon(
        PLATFORM_LAUNCH,
        str(matched.get("url") or ""),
        str(matched.get("body") or ""),
    )
    assert len(bucket) >= 2
    assert any(
        "pageName=" in str(item.get("url") or "") for item in bucket
    ), "companion page-view should land during grace"
