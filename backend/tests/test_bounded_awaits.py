"""Phase 10 — bounded awaits, pool checkout timeout, teardown kill."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.audit.cdp_slice.waits import (
    BrowserPoolExhausted,
    PageStepTimeout,
    bind_tab_timeouts,
    bounded,
)
from core.browser.nodriver_pool import NodriverBrowserPool


@pytest.mark.unit
@pytest.mark.asyncio
async def test_bounded_raises_typed_timeout():
    async def never():
        await asyncio.sleep(10)

    with pytest.raises(PageStepTimeout) as exc_info:
        await bounded(never(), 0.2, label="test_step")
    assert exc_info.value.label == "test_step"
    assert exc_info.value.timeout_s == pytest.approx(0.2, abs=0.05)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_bounded_returns_value():
    async def ok():
        return 42

    assert await bounded(ok(), 1.0, label="ok") == 42


@pytest.mark.unit
@pytest.mark.asyncio
async def test_bind_tab_timeouts_wraps_get(monkeypatch):
    monkeypatch.setenv("AUDIT_PAGE_NAV_TIMEOUT_S", "1")

    class FakeTab:
        async def get(self, url):
            await asyncio.sleep(10)
            return url

        async def evaluate(self, script):
            return True

    tab = bind_tab_timeouts(FakeTab())
    with pytest.raises(PageStepTimeout) as exc_info:
        await tab.get("https://hang.example")
    assert "tab.get" in exc_info.value.label


@pytest.mark.unit
@pytest.mark.asyncio
async def test_slot_acquire_timeout_raises_pool_exhausted(monkeypatch):
    monkeypatch.setenv("AUDIT_NODRIVER_MAX_BROWSERS", "1")
    monkeypatch.setenv("AUDIT_BROWSER_CHECKOUT_TIMEOUT_S", "1")
    NodriverBrowserPool.reset_for_tests()
    pool = NodriverBrowserPool()

    async def fake_launch():
        return MagicMock(name="browser")

    monkeypatch.setattr(pool, "_launch_browser", fake_launch)
    monkeypatch.setattr(pool, "_teardown_browser", AsyncMock())

    first = await pool.checkout()
    with pytest.raises(BrowserPoolExhausted) as exc_info:
        await pool.checkout()
    assert exc_info.value.timeout_s == pytest.approx(1.0, abs=0.1)
    assert "active_leases" in exc_info.value.diagnostics

    await pool.checkin(first)
    await pool.shutdown_all()
    NodriverBrowserPool.reset_for_tests()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_teardown_timeout_kills_and_releases_slot(monkeypatch):
    monkeypatch.setenv("AUDIT_NODRIVER_MAX_BROWSERS", "1")
    monkeypatch.setenv("AUDIT_BROWSER_TEARDOWN_TIMEOUT_S", "1")
    NodriverBrowserPool.reset_for_tests()
    pool = NodriverBrowserPool()

    process = MagicMock()
    process.returncode = None
    process.pid = 4242
    process.kill = MagicMock()
    process.terminate = MagicMock()

    browser = MagicMock()
    browser._process = process

    async def hang_aclose():
        await asyncio.sleep(30)

    browser.aclose = hang_aclose

    async def fake_launch():
        return browser

    monkeypatch.setattr(pool, "_launch_browser", fake_launch)

    lease = await pool.checkout()
    assert len(pool._active) == 1
    # checkin must return despite wedged aclose, and free the slot.
    await asyncio.wait_for(pool.checkin(lease), timeout=5.0)
    assert len(pool._active) == 0
    process.kill.assert_called()

    # Slot restored — another checkout succeeds quickly.
    browser2 = MagicMock()
    browser2.aclose = AsyncMock()
    browser2._process = MagicMock(returncode=0, pid=1)

    async def launch2():
        return browser2

    monkeypatch.setattr(pool, "_launch_browser", launch2)
    second = await asyncio.wait_for(pool.checkout(), timeout=2.0)
    await pool.checkin(second)
    await pool.shutdown_all()
    NodriverBrowserPool.reset_for_tests()
