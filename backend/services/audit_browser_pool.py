"""Shared Chromium pool for comprehensive analytics audits."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from dataclasses import dataclass
from typing import Optional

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


class AuditBrowserPool:
    """Lazy singleton Playwright + Chromium per event loop with ref counting."""

    _instance: Optional["AuditBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._async_lock: Optional[asyncio.Lock] = None
        self._lock_loop: Optional[asyncio.AbstractEventLoop] = None
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._ref_count: int = 0

    def _ensure_lock(self) -> asyncio.Lock:
        current_loop = asyncio.get_running_loop()
        if self._async_lock is None or self._lock_loop is not current_loop:
            self._async_lock = asyncio.Lock()
            self._lock_loop = current_loop
        return self._async_lock

    @classmethod
    def get(cls) -> "AuditBrowserPool":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    async def _shutdown_unlocked(self) -> None:
        if self._browser:
            try:
                await self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
        self._loop = None
        self._ref_count = 0
        self._async_lock = None
        self._lock_loop = None
        try:
            await asyncio.sleep(0.05)
        except Exception:
            pass

    async def _ensure_browser_unlocked(self) -> Browser:
        current_loop = asyncio.get_running_loop()
        if (
            self._browser
            and self._browser.is_connected()
            and self._loop is current_loop
        ):
            return self._browser

        await self._shutdown_unlocked()
        self._playwright = await async_playwright().start()
        self._loop = current_loop
        self._browser = await self._playwright.chromium.launch(
            headless=True,
            args=get_chromium_launch_args(),
        )
        logger.info("Audit browser pool: launched shared Chromium")
        return self._browser

    async def checkout(self) -> AuditBrowserLease:
        """Acquire a shared browser lease (increments pool reference count)."""
        async with self._ensure_lock():
            browser = await self._ensure_browser_unlocked()
            self._ref_count += 1
            assert self._playwright is not None
            return AuditBrowserLease(browser=browser, playwright=self._playwright)

    async def checkin(self, lease: Optional[AuditBrowserLease]) -> None:
        """Release a lease; optionally tear down when idle."""
        if lease is None:
            return
        async with self._ensure_lock():
            self._ref_count = max(0, self._ref_count - 1)
            if self._ref_count == 0 and not _keep_warm():
                await self._shutdown_unlocked()
                logger.info("Audit browser pool: idle shutdown complete")

    async def shutdown(self) -> None:
        """Force full teardown (app shutdown)."""
        async with self._ensure_lock():
            await self._shutdown_unlocked()
            logger.info("Audit browser pool: forced shutdown complete")


audit_browser_pool = AuditBrowserPool.get()
