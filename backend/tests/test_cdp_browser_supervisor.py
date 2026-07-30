from __future__ import annotations

import pytest

from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
from core.browser.cdp_health import browser_health_snapshot


class _FakeLease:
    def __init__(self):
        self.lease_id = 7


class _FakeClient:
    async def open_browser(self):
        return _FakeLease()

    async def close_browser(self, lease):
        self.closed = lease


@pytest.mark.asyncio
async def test_cdp_browser_supervisor_checkout_and_checkin():
    sup = CdpBrowserSupervisor()
    sup.client = _FakeClient()
    lease = await sup.checkout()
    assert lease.lease_id == 7
    await sup.checkin(lease)
    assert sup.client.closed is lease


def test_browser_health_snapshot():
    snap = browser_health_snapshot(active_leases=2, max_slots=2)
    assert snap["saturated"] is True
