from __future__ import annotations

import pytest

from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
from core.browser.cdp_config import CdpConfig
from core.browser.cdp_health import browser_health_snapshot


class _FakeLease:
    def __init__(self, lease_id=7):
        self.lease_id = lease_id
        self.browser = object()


class _FakeClient:
    def __init__(self):
        self.closed = None
        self.tabs = []
        self._next = 1

    async def open_browser(self):
        lease = _FakeLease(self._next)
        self._next += 1
        return lease

    async def close_browser(self, lease):
        self.closed = lease

    async def new_tab(self, lease, url="about:blank"):
        self.tabs.append((lease.lease_id, url))
        return object()


@pytest.mark.asyncio
async def test_cdp_browser_supervisor_checkout_and_checkin():
    client = _FakeClient()
    sup = CdpBrowserSupervisor(client=client)
    lease = await sup.checkout()
    assert lease.lease_id == 1
    await sup.checkin(lease)
    assert client.closed is lease
    assert sup.metrics.checkouts == 1
    assert sup.metrics.checkins == 1


@pytest.mark.asyncio
async def test_supervisor_recycle_on_page_threshold():
    cfg = CdpConfig(
        enabled=True,
        shadow_mode=False,
        browser_slots=2,
        browser_max_pages=2,
        browser_max_rss_mb=4096,
        page_timeout_seconds=30,
    )
    client = _FakeClient()
    sup = CdpBrowserSupervisor(config=cfg, client=client, rss_provider=lambda: 10.0)
    lease = await sup.checkout()
    await sup.open_tab(lease, "about:blank")
    assert not sup.should_recycle(lease)
    tab = await sup.open_tab(lease, "https://example.com/a")
    assert tab is not None
    assert not sup.should_recycle(lease)
    await sup.open_tab(lease, "https://example.com/b")
    assert sup.should_recycle(lease)
    recycled = await sup.recycle_if_needed(lease)
    assert recycled.lease_id != lease.lease_id
    assert sup.metrics.recycles == 1


@pytest.mark.asyncio
async def test_supervisor_crash_recovery():
    client = _FakeClient()
    sup = CdpBrowserSupervisor(client=client)
    lease = await sup.checkout()
    recovered = await sup.recover_from_crash(lease, RuntimeError("browser died"))
    assert recovered.lease_id != lease.lease_id
    assert sup.metrics.crashes == 1
    health = sup.health()
    assert "metrics" in health
    assert health["metrics"]["crashes"] == 1


def test_browser_health_snapshot():
    snap = browser_health_snapshot(active_leases=2, max_slots=2)
    assert snap["saturated"] is True
