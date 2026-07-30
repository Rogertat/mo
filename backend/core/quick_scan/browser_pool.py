"""Singleton Chromium pool — Playwright shared browser, or nodriver lease per scan."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Optional, Tuple

from core.browser.nodriver_pool import nodriver_enabled
from core.quick_scan.browser import create_scan_context, get_launch_kwargs, load_proxy_from_settings

logger = logging.getLogger(__name__)

_ContextPage = Tuple[Any, Any]


class QuickScanBrowserPool:
    """Thread-safe lazy singleton Playwright + Chromium process (or CDP leases)."""

    _instance: Optional["QuickScanBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._async_lock: Optional[asyncio.Lock] = None
        self._lock_loop: Optional[asyncio.AbstractEventLoop] = None
        self._playwright: Any = None
        self._browser: Any = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _ensure_lock(self) -> asyncio.Lock:
        """Bind the pool lock to the current event loop (each scan thread has its own)."""
        current_loop = asyncio.get_running_loop()
        if self._async_lock is None or self._lock_loop is not current_loop:
            self._async_lock = asyncio.Lock()
            self._lock_loop = current_loop
        return self._async_lock

    @classmethod
    def get(cls) -> "QuickScanBrowserPool":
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
        self._async_lock = None
        self._lock_loop = None

    async def _ensure_browser(self) -> Any:
        from playwright.async_api import async_playwright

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
        proxy = load_proxy_from_settings()
        self._browser = await self._playwright.chromium.launch(**get_launch_kwargs(proxy))
        logger.info("Quick scan browser pool: launched shared Chromium (Playwright)")
        return self._browser

    async def acquire(self) -> _ContextPage:
        """Create an isolated context + page (Playwright) or CDP page lease (nodriver)."""
        if nodriver_enabled():
            from core.browser.cdp_page_adapter import acquire_cdp_quick_scan_page

            page = await acquire_cdp_quick_scan_page()
            logger.info("Quick scan browser pool: acquired CDP/nodriver page")
            return None, page

        async with self._ensure_lock():
            browser = await self._ensure_browser()
            return await create_scan_context(browser)

    async def release(self, context: Optional[Any], page: Optional[Any]) -> None:
        """Close per-scan context/page; keep shared Playwright browser alive when used."""
        if nodriver_enabled() or getattr(page, "tab", None) is not None:
            if page is not None:
                try:
                    await page.close()
                except Exception as exc:
                    logger.debug("CDP quick-scan release warning: %s", exc)
            return

        for resource in (page, context):
            if resource:
                try:
                    await resource.close()
                except Exception as exc:
                    logger.debug("Browser pool release warning: %s", exc)

    async def shutdown(self) -> None:
        """Full teardown (app shutdown)."""
        async with self._ensure_lock():
            await self._shutdown_unlocked()
            logger.info("Quick scan browser pool: shutdown complete")


browser_pool = QuickScanBrowserPool.get()
