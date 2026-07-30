from __future__ import annotations

import pytest

from core.browser import cdp_waits


@pytest.mark.asyncio
async def test_wait_for_qualifying_beacon_delegates(monkeypatch):
    async def _fake(bucket, platform_id, timeout_s, since=0):
        assert platform_id == "launch"
        assert since == 2
        return True

    monkeypatch.setattr(cdp_waits.cdp_runtime, "wait_for_platform_beacon", _fake)
    assert await cdp_waits.wait_for_qualifying_beacon([], "launch", 1.0, since=2) is True


@pytest.mark.asyncio
async def test_wait_for_network_quiet_after_evidence():
    bucket = [{"platform": "launch", "url": "https://x/b/ss/1"}]
    assert (
        await cdp_waits.wait_for_network_quiet(
            bucket,
            quiet_window_s=0.05,
            timeout_s=1.0,
            since=0,
        )
        is True
    )


@pytest.mark.asyncio
async def test_wait_for_network_quiet_times_out_without_evidence():
    assert (
        await cdp_waits.wait_for_network_quiet(
            [],
            quiet_window_s=0.2,
            timeout_s=0.15,
            since=0,
        )
        is False
    )
