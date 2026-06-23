"""Singleton Chromium pool — one browser, isolated context per scan."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Optional, Tuple

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from services.quick_scan.browser import block_non_essential_route, load_proxy_from_settings
from services.quick_scan.config import BLOCKED_RESOURCE_TYPES

logger = logging.getLogger(__name__)

_ContextPage = Tuple[BrowserContext, Page]


class QuickScanBrowserPool:
    """Thread-safe lazy singleton Playwright + Chromium process."""

    _instance: Optional["QuickScanBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._async_lock = asyncio.Lock()
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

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

    async def _ensure_browser(self) -> Browser:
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
        launch_kwargs = {
            "headless": True,
            "args": [
                "--ignore-certificate-errors",
                "--ignore-certificate-errors-spki-list",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
            ],
        }
        if proxy:
            launch_kwargs["proxy"] = proxy

        self._browser = await self._playwright.chromium.launch(**launch_kwargs)
        logger.info("Quick scan browser pool: launched shared Chromium")
        return self._browser

    async def acquire(self) -> _ContextPage:
        """Create an isolated context + page from the shared browser."""
        async with self._async_lock:
            browser = await self._ensure_browser()
            context = await browser.new_context(
                ignore_https_errors=True,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1920, "height": 1080},
            )
            page = await context.new_page()
            if BLOCKED_RESOURCE_TYPES:
                await page.route("**/*", block_non_essential_route)
            return context, page

    async def release(self, context: Optional[BrowserContext], page: Optional[Page]) -> None:
        """Close per-scan context/page; keep shared browser alive."""
        for resource in (page, context):
            if resource:
                try:
                    await resource.close()
                except Exception as exc:
                    logger.debug("Browser pool release warning: %s", exc)

    async def shutdown(self) -> None:
        """Full teardown (app shutdown)."""
        async with self._async_lock:
            await self._shutdown_unlocked()
            logger.info("Quick scan browser pool: shutdown complete")


browser_pool = QuickScanBrowserPool.get()
