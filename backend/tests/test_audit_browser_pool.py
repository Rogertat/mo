"""Tests for audit browser pool reference counting."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from services.audit_browser_pool import AuditBrowserPool, _keep_warm


@pytest.fixture
def isolated_pool(monkeypatch):
    monkeypatch.setenv("AUDIT_BROWSER_POOL_KEEP_WARM", "false")
    pool = AuditBrowserPool()
    yield pool


def test_checkout_increments_ref_count(isolated_pool, monkeypatch):
    shared_browser = object()

    async def fake_ensure():
        isolated_pool._playwright = object()
        return shared_browser

    monkeypatch.setattr(isolated_pool, "_ensure_browser_unlocked", fake_ensure)

    async def _run():
        lease_a = await isolated_pool.checkout()
        lease_b = await isolated_pool.checkout()
        assert isolated_pool._ref_count == 2
        assert lease_a.browser is lease_b.browser

    asyncio.run(_run())


def test_checkin_decrements_and_shutdown_when_not_keep_warm(isolated_pool, monkeypatch):
    shutdown = AsyncMock()

    shared_browser = object()

    async def fake_ensure():
        isolated_pool._playwright = object()
        return shared_browser

    monkeypatch.setattr(isolated_pool, "_shutdown_unlocked", shutdown)
    monkeypatch.setattr(isolated_pool, "_ensure_browser_unlocked", fake_ensure)

    async def _run():
        lease = await isolated_pool.checkout()
        await isolated_pool.checkin(lease)
        assert isolated_pool._ref_count == 0

    asyncio.run(_run())
    shutdown.assert_awaited_once()


def test_keep_warm_env_default_true(monkeypatch):
    monkeypatch.delenv("AUDIT_BROWSER_POOL_KEEP_WARM", raising=False)
    assert _keep_warm() is True
