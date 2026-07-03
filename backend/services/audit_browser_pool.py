"""Shared Chromium pool for comprehensive analytics audits.

Playwright async browsers are bound to the event loop that created them.
Multi-platform audits run each platform in its own thread + event loop, so the
pool keeps one Chromium instance per loop (not one global instance for the process).
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from dataclasses import dataclass
from typing import Dict, Optional

from playwright.async_api import Browser, Playwright, async_playwright

from services.playwright_audit_browser import get_chromium_launch_args

logger = logging.getLogger(__name__)


def _keep_warm() -> bool:
    return os.getenv("AUDIT_BROWSER_POOL_KEEP_WARM", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


@dataclass
class AuditBrowserLease:
    """Handle returned by checkout(); must be passed to checkin()."""

    browser: Browser
    playwright: Playwright
    loop_id: int


@dataclass
class _LoopPoolEntry:
    playwright: Optional[Playwright] = None
    browser: Optional[Browser] = None
    ref_count: int = 0
    async_lock: Optional[asyncio.Lock] = None


class AuditBrowserPool:
    """Lazy Playwright + Chromium per event loop with ref counting."""

    _instance: Optional["AuditBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._thread_lock = threading.Lock()
        self._entries: Dict[int, _LoopPoolEntry] = {}

    @classmethod
    def get(cls) -> "AuditBrowserPool":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @staticmethod
    def _loop_id() -> int:
        return id(asyncio.get_running_loop())

    def _get_entry(self, loop_id: int) -> Optional[_LoopPoolEntry]:
        with self._thread_lock:
            return self._entries.get(loop_id)

    def _get_or_create_entry(self, loop_id: int) -> _LoopPoolEntry:
        with self._thread_lock:
            entry = self._entries.get(loop_id)
            if entry is None:
                entry = _LoopPoolEntry(async_lock=asyncio.Lock())
                self._entries[loop_id] = entry
            return entry

    def _remove_entry(self, loop_id: int) -> Optional[_LoopPoolEntry]:
        with self._thread_lock:
            return self._entries.pop(loop_id, None)

    async def _teardown_entry(self, entry: _LoopPoolEntry) -> None:
        if entry.browser:
            try:
                await entry.browser.close()
            except Exception:
                pass
            entry.browser = None
        if entry.playwright:
            try:
                await entry.playwright.stop()
            except Exception:
                pass
            entry.playwright = None
        entry.ref_count = 0
        try:
            await asyncio.sleep(0.05)
        except Exception:
            pass

    async def _ensure_browser(self, entry: _LoopPoolEntry) -> Browser:
        if entry.browser and entry.browser.is_connected():
            return entry.browser

        await self._teardown_entry(entry)
        entry.playwright = await async_playwright().start()
        entry.browser = await entry.playwright.chromium.launch(
            headless=True,
            args=get_chromium_launch_args(),
        )
        logger.info("Audit browser pool: launched shared Chromium")
        return entry.browser

    async def checkout(self) -> AuditBrowserLease:
        """Acquire a shared browser lease for the current event loop."""
        loop_id = self._loop_id()
        entry = self._get_or_create_entry(loop_id)
        assert entry.async_lock is not None
        async with entry.async_lock:
            browser = await self._ensure_browser(entry)
            entry.ref_count += 1
            assert entry.playwright is not None
            return AuditBrowserLease(
                browser=browser,
                playwright=entry.playwright,
                loop_id=loop_id,
            )

    async def checkin(self, lease: Optional[AuditBrowserLease]) -> None:
        """Release a lease; optionally tear down when idle on this loop."""
        if lease is None:
            return

        entry = self._get_entry(lease.loop_id)
        if entry is None or entry.async_lock is None:
            return

        async with entry.async_lock:
            entry.ref_count = max(0, entry.ref_count - 1)
            if entry.ref_count == 0 and not _keep_warm():
                await self._teardown_entry(entry)
                self._remove_entry(lease.loop_id)
                logger.info("Audit browser pool: idle shutdown complete")

    async def shutdown(self) -> None:
        """Force teardown for the current event loop only (per-audit thread cleanup)."""
        loop_id = self._loop_id()
        entry = self._remove_entry(loop_id)
        if entry is None or entry.async_lock is None:
            return
        async with entry.async_lock:
            await self._teardown_entry(entry)
            logger.info("Audit browser pool: forced shutdown complete")


audit_browser_pool = AuditBrowserPool.get()
