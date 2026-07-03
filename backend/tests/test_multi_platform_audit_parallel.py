"""Integration test: parallel multi-platform audit threads must not cross-kill browsers."""

from __future__ import annotations

import asyncio
import sys
import threading
import time
from contextlib import contextmanager
from typing import Any, Dict
from unittest.mock import MagicMock

import pytest

from schemas import AnalyticsPresenceAuditRequest
from services.audit_browser_pool import AuditBrowserPool


@pytest.fixture
def isolated_audit_pool(monkeypatch):
    """Fresh per-loop browser pool for each test."""
    pool = AuditBrowserPool()
    monkeypatch.setattr("services.audit_browser_pool.audit_browser_pool", pool, raising=False)
    AuditBrowserPool._instance = pool
    return pool


@contextmanager
def _noop_db_session():
    yield MagicMock()


async def _simulate_platform_audit(
    *,
    audit_type: str,
    audit_session_id: str,
    launch_finished: threading.Event,
    outcomes: Dict[str, str],
    errors: Dict[str, BaseException],
) -> Dict[str, Any]:
    """Mirror create_comprehensive_audit browser checkout/use/checkin lifecycle."""
    from services.audit_browser_pool import audit_browser_pool
    from services.playwright_audit_browser import new_audit_browser_context

    lease = await audit_browser_pool.checkout()
    context = None
    page = None
    try:
        context = await new_audit_browser_context(lease.browser)
        page = await context.new_page()

        if audit_type == "launch":
            await asyncio.sleep(0.08)
            launch_finished.set()
        else:
            # GTM starts slightly after Launch; Launch should finish + shutdown first.
            await asyncio.sleep(0.02)
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                if not lease.browser.is_connected():
                    raise RuntimeError(
                        "GTM browser was disconnected while Launch audit shut down"
                    )
                await page.evaluate("() => document.title")
                await asyncio.sleep(0.06)
                if launch_finished.is_set():
                    break

            if not launch_finished.is_set():
                raise RuntimeError("Launch audit did not finish before GTM probe ended")

            await page.goto("about:blank", wait_until="domcontentloaded", timeout=5000)
            if not lease.browser.is_connected():
                raise RuntimeError("GTM browser disconnected after Launch completed")

        outcomes[audit_session_id] = audit_type
        return {"audit_session_id": audit_session_id, "audit_type": audit_type}
    except BaseException as exc:
        errors[audit_session_id] = exc
        raise
    finally:
        if page is not None:
            await page.close()
        if context is not None:
            await context.close()
        await audit_browser_pool.checkin(lease)


def _make_request(audit_type: str) -> AnalyticsPresenceAuditRequest:
    return AnalyticsPresenceAuditRequest(
        project_id=1,
        url="https://example.com/",
        audit_depth="single",
        audit_type=audit_type,
    )


def test_parallel_launch_and_gtm_threads_both_complete(isolated_audit_pool, monkeypatch):
    """
    Reproduce multi-platform scheduling: Launch finishes first while GTM is still
    running; GTM must still complete (regression for global pool forced shutdown).
    """
    from routers import base_routes

    outcomes: Dict[str, str] = {}
    errors: Dict[str, BaseException] = {}
    launch_finished = threading.Event()

    async def mock_create_comprehensive_audit(
        self,
        *,
        project_id: int,
        url: str,
        audit_session_id: str,
        audit_type: str = "launch",
        **kwargs: Any,
    ) -> Dict[str, Any]:
        return await _simulate_platform_audit(
            audit_type=audit_type,
            audit_session_id=audit_session_id,
            launch_finished=launch_finished,
            outcomes=outcomes,
            errors=errors,
        )

    monkeypatch.setattr(
        "services.comprehensive_audit_service.ComprehensiveAuditService.is_audit_cancelled",
        lambda _session_id: False,
    )
    monkeypatch.setattr(
        "services.comprehensive_audit_service.ComprehensiveAuditService.create_comprehensive_audit",
        mock_create_comprehensive_audit,
    )
    monkeypatch.setattr("database.get_db_session", _noop_db_session)
    monkeypatch.setattr("services.activity_log_service.log_activity_for_actor", lambda *a, **k: None)

    launch_session = "audit_launch_parallel_test"
    gtm_session = "audit_gtm_parallel_test"

    launch_thread = threading.Thread(
        target=base_routes._run_audit_in_thread,
        args=(
            _make_request("launch"),
            launch_session,
            101,
        ),
        name="launch-audit-thread",
    )
    gtm_thread = threading.Thread(
        target=base_routes._run_audit_in_thread,
        args=(
            _make_request("gtm"),
            gtm_session,
            102,
        ),
        name="gtm-audit-thread",
    )

    launch_thread.start()
    gtm_thread.start()
    launch_thread.join(timeout=30)
    gtm_thread.join(timeout=30)

    assert not launch_thread.is_alive(), "Launch audit thread did not finish"
    assert not gtm_thread.is_alive(), "GTM audit thread did not finish"
    assert errors == {}, f"Unexpected audit errors: {errors}"
    assert outcomes.get(launch_session) == "launch"
    assert outcomes.get(gtm_session) == "gtm"
    assert launch_finished.is_set()


def test_old_global_shutdown_would_break_sibling_thread(isolated_audit_pool, monkeypatch):
    """
    Document the pre-fix failure mode: global shutdown on one loop kills another
    loop's checked-out browser (skipped when using fixed per-loop shutdown).
    """
    from services.audit_browser_pool import audit_browser_pool
    from services.comprehensive_audit_service import shutdown_audit_playwright_resources

    sibling_error: Dict[str, BaseException] = {}

    async def sibling_work():
        lease = await audit_browser_pool.checkout()
        try:
            await asyncio.sleep(0.3)
            if not lease.browser.is_connected():
                raise RuntimeError("browser disconnected during sibling work")
        except BaseException as exc:
            sibling_error["exc"] = exc
            raise
        finally:
            await audit_browser_pool.checkin(lease)

    async def killer_work():
        lease = await audit_browser_pool.checkout()
        try:
            await asyncio.sleep(0.05)
        finally:
            await audit_browser_pool.checkin(lease)
        await shutdown_audit_playwright_resources()

    def run_in_new_loop(coro):
        if sys.platform == "win32" and sys.version_info >= (3, 8):
            loop = asyncio.WindowsProactorEventLoopPolicy().new_event_loop()
        else:
            loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(coro())
        finally:
            loop.close()

    killer = threading.Thread(target=run_in_new_loop, args=(killer_work,))
    sibling = threading.Thread(target=run_in_new_loop, args=(sibling_work,))
    killer.start()
    sibling.start()
    killer.join(timeout=15)
    sibling.join(timeout=15)

    assert not killer.is_alive()
    assert not sibling.is_alive()
    assert sibling_error == {}, (
        "Per-loop shutdown should not disconnect sibling audit browsers; "
        f"got: {sibling_error}"
    )
