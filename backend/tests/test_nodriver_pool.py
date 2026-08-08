"""Tests for dedicated nodriver browser leases (no shared CDP WebSocket)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from core.browser.nodriver_pool import NodriverBrowserLease, NodriverBrowserPool


@pytest.fixture
def isolated_pool(monkeypatch):
    monkeypatch.setenv("AUDIT_NODRIVER_MAX_BROWSERS", "3")
    NodriverBrowserPool.reset_for_tests()
    pool = NodriverBrowserPool()
    yield pool
    asyncio.run(pool.shutdown_all())
    NodriverBrowserPool.reset_for_tests()


def test_checkout_returns_dedicated_browsers(isolated_pool, monkeypatch):
    browsers = []

    async def fake_launch():
        browser = MagicMock(name=f"browser_{len(browsers)}")
        browsers.append(browser)
        return browser

    monkeypatch.setattr(isolated_pool, "_launch_browser", fake_launch)
    monkeypatch.setattr(isolated_pool, "_teardown_browser", AsyncMock())

    async def _run():
        lease_a = await isolated_pool.checkout()
        lease_b = await isolated_pool.checkout()
        assert lease_a.browser is not lease_b.browser
        assert lease_a.lease_id != lease_b.lease_id
        assert len(isolated_pool._active) == 2
        await isolated_pool.checkin(lease_a)
        await isolated_pool.checkin(lease_b)
        assert len(isolated_pool._active) == 0

    asyncio.run(_run())
    assert len(browsers) == 2


def test_checkin_tears_down_browser(isolated_pool, monkeypatch):
    teardown = AsyncMock()
    browser = MagicMock()

    async def fake_launch():
        return browser

    monkeypatch.setattr(isolated_pool, "_launch_browser", fake_launch)
    monkeypatch.setattr(isolated_pool, "_teardown_browser", teardown)

    async def _run():
        lease = await isolated_pool.checkout()
        await isolated_pool.checkin(lease)

    asyncio.run(_run())
    teardown.assert_awaited_once_with(browser)


def test_max_browsers_blocks_until_slot_free(isolated_pool, monkeypatch):
    monkeypatch.setenv("AUDIT_NODRIVER_MAX_BROWSERS", "1")
    NodriverBrowserPool.reset_for_tests()
    pool = NodriverBrowserPool()
    launched = 0

    async def fake_launch():
        nonlocal launched
        launched += 1
        return MagicMock(name=f"b{launched}")

    monkeypatch.setattr(pool, "_launch_browser", fake_launch)
    monkeypatch.setattr(pool, "_teardown_browser", AsyncMock())

    async def _run():
        first = await pool.checkout()
        second_task = asyncio.create_task(pool.checkout())
        await asyncio.sleep(0.05)
        assert not second_task.done()
        await pool.checkin(first)
        second = await asyncio.wait_for(second_task, timeout=2.0)
        assert isinstance(second, NodriverBrowserLease)
        await pool.checkin(second)

    asyncio.run(_run())
    asyncio.run(pool.shutdown_all())
    NodriverBrowserPool.reset_for_tests()
    assert launched == 2


def test_checkout_failure_releases_slot(isolated_pool, monkeypatch):
    async def boom():
        raise RuntimeError("launch failed")

    monkeypatch.setattr(isolated_pool, "_launch_browser", boom)

    async def _run():
        with pytest.raises(RuntimeError, match="launch failed"):
            await isolated_pool.checkout()
        # Slot must be free again for a successful checkout.
        browser = MagicMock()

        async def ok():
            return browser

        monkeypatch.setattr(isolated_pool, "_launch_browser", ok)
        monkeypatch.setattr(isolated_pool, "_teardown_browser", AsyncMock())
        lease = await isolated_pool.checkout()
        await isolated_pool.checkin(lease)

    asyncio.run(_run())


def test_launch_browser_wraps_empty_oserror(isolated_pool, monkeypatch):
    class _FakeUc:
        @staticmethod
        async def start(**kwargs):
            raise OSError()

    monkeypatch.setitem(__import__("sys").modules, "nodriver", _FakeUc)

    async def _run():
        with pytest.raises(RuntimeError, match="nodriver Chromium start failed") as exc_info:
            await isolated_pool._launch_browser()
        assert "OSError" in str(exc_info.value)

    asyncio.run(_run())
