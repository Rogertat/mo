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


@pytest.mark.asyncio
async def test_supervisor_logs_cdp_engine_and_version(caplog):
    import logging

    from core.browser import cdp_browser_supervisor as mod

    mod._BROWSER_VERSION_LOGGED = False

    class _VersionedLease(_FakeLease):
        def __init__(self):
            super().__init__(lease_id=1)
            self.browser = type("B", (), {"browser_version": "Chromium/120.0.0.0"})()

    class _Client(_FakeClient):
        async def open_browser(self):
            return _VersionedLease()

    caplog.set_level(logging.INFO)
    sup = CdpBrowserSupervisor(client=_Client())
    lease = await sup.checkout()
    assert lease.lease_id == 1
    assert any("CDP browser engine" in r.message for r in caplog.records)
    assert any("120.0.0.0" in r.message for r in caplog.records)


def test_extract_browser_version():
    from core.browser.cdp_browser_supervisor import extract_browser_version

    browser = type("B", (), {"browser_version": "HeadlessChrome/119"})()
    assert "119" in extract_browser_version(browser)
    assert extract_browser_version(None) == ""

