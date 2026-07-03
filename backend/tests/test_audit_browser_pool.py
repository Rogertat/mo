"""Tests for audit browser pool reference counting."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from services.audit_browser_pool import AuditBrowserPool, AuditBrowserLease, _keep_warm


@pytest.fixture
def isolated_pool(monkeypatch):
    monkeypatch.setenv("AUDIT_BROWSER_POOL_KEEP_WARM", "false")
    pool = AuditBrowserPool()
    yield pool


def _entry_ref_count(pool: AuditBrowserPool) -> int:
    loop_id = id(asyncio.get_running_loop())
    entry = pool._get_entry(loop_id)
    return entry.ref_count if entry else 0


def test_checkout_increments_ref_count(isolated_pool, monkeypatch):
    shared_browser = object()

    async def fake_ensure(entry):
        entry.playwright = object()
        entry.browser = shared_browser
        return shared_browser

    monkeypatch.setattr(isolated_pool, "_ensure_browser", fake_ensure)

    async def _run():
        lease_a = await isolated_pool.checkout()
        lease_b = await isolated_pool.checkout()
        assert _entry_ref_count(isolated_pool) == 2
        assert lease_a.browser is lease_b.browser
        assert lease_a.loop_id == lease_b.loop_id

    asyncio.run(_run())


def test_checkin_decrements_and_shutdown_when_not_keep_warm(isolated_pool, monkeypatch):
    teardown = AsyncMock()
    shared_browser = object()

    async def fake_ensure(entry):
        entry.playwright = object()
        entry.browser = shared_browser
        return shared_browser

    monkeypatch.setattr(isolated_pool, "_teardown_entry", teardown)
    monkeypatch.setattr(isolated_pool, "_ensure_browser", fake_ensure)

    async def _run():
        lease = await isolated_pool.checkout()
        await isolated_pool.checkin(lease)
        assert _entry_ref_count(isolated_pool) == 0

    asyncio.run(_run())
    teardown.assert_awaited_once()


def test_shutdown_only_affects_current_event_loop(isolated_pool, monkeypatch):
    import threading

    browsers_by_loop: dict[int, object] = {}
    teardown_calls: list[object] = []
    results: dict[str, AuditBrowserLease] = {}

    async def fake_ensure(entry):
        entry.playwright = object()
        loop_id = id(asyncio.get_running_loop())
        browser = browsers_by_loop.setdefault(loop_id, object())
        entry.browser = browser
        return browser

    async def tracking_teardown(entry):
        if entry.browser is not None:
            teardown_calls.append(entry.browser)
        entry.browser = None
        entry.playwright = None
        entry.ref_count = 0

    monkeypatch.setattr(isolated_pool, "_ensure_browser", fake_ensure)
    monkeypatch.setattr(isolated_pool, "_teardown_entry", tracking_teardown)

    def run_in_new_loop(name: str, coro_factory):
        loop = asyncio.new_event_loop()
        try:
            results[name] = loop.run_until_complete(coro_factory())
        finally:
            loop.close()

    async def loop_a_work():
        lease = await isolated_pool.checkout()
        await isolated_pool.shutdown()
        return lease

    async def loop_b_work():
        return await isolated_pool.checkout()

    thread_a = threading.Thread(target=run_in_new_loop, args=("a", loop_a_work))
    thread_b = threading.Thread(target=run_in_new_loop, args=("b", loop_b_work))
    thread_a.start()
    thread_b.start()
    thread_a.join()
    thread_b.join()

    loop_a_id = results["a"].loop_id
    loop_b_id = results["b"].loop_id
    assert loop_a_id != loop_b_id
    assert results["a"].browser is browsers_by_loop[loop_a_id]
    assert results["b"].browser is browsers_by_loop[loop_b_id]
    assert teardown_calls == [browsers_by_loop[loop_a_id]]


def test_keep_warm_env_default_true(monkeypatch):
    monkeypatch.delenv("AUDIT_BROWSER_POOL_KEEP_WARM", raising=False)
    assert _keep_warm() is True
