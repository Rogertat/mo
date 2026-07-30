"""Browser launch, resource blocking, stealth, and cleanup (Playwright or CDP/nodriver)."""

from __future__ import annotations

import asyncio
import logging
import platform
import sys
from typing import Any, Dict, Optional, Tuple

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from core.browser.audit_browser import (
    apply_playwright_stealth_to_context,
    get_browser_context_options,
    get_chromium_launch_args,
)
from core.quick_scan.config import BLOCKED_RESOURCE_TYPES, QUICK_SCAN_STEALTH
from core.browser.web_proxy_settings import choose_random_proxy_from_settings

logger = logging.getLogger(__name__)


def load_proxy_from_settings() -> Optional[Dict[str, str]]:
    """Load Playwright proxy dict from saved Web Proxy settings."""
    chosen = choose_random_proxy_from_settings()
    if not chosen:
        return None
    logger.info(
        "Quick analytics scan using saved Web Proxy with host %s.",
        chosen.get("server", ""),
    )
    return chosen


def ensure_windows_proactor_policy() -> None:
    """Ensure ProactorEventLoop on Windows for Playwright subprocess."""
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        try:
            policy = asyncio.get_event_loop_policy()
            if type(policy).__name__ != "WindowsProactorEventLoopPolicy":
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                logger.debug("Set WindowsProactorEventLoopPolicy for Playwright subprocess")
        except Exception as exc:
            logger.warning("Could not set Windows event loop policy: %s", exc)


async def block_non_essential_route(route) -> None:
    """Abort image/font/media requests when resource blocking is enabled."""
    if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
        await route.abort()
    else:
        await route.continue_()


async def create_scan_context(browser: Browser) -> Tuple[BrowserContext, Page]:
    """New isolated context + page with optional stealth and resource blocking."""
    context = await browser.new_context(**get_browser_context_options())
    if QUICK_SCAN_STEALTH:
        await apply_playwright_stealth_to_context(context)
    page = await context.new_page()
    if BLOCKED_RESOURCE_TYPES:
        await page.route("**/*", block_non_essential_route)
    return context, page


def get_launch_kwargs(proxy: Optional[Dict[str, str]]) -> Dict[str, Any]:
    launch_kwargs: Dict[str, Any] = {
        "headless": True,
        "args": get_chromium_launch_args(),
    }
    if proxy:
        launch_kwargs["proxy"] = proxy
    return launch_kwargs


async def launch_browser() -> tuple[Any, Any, Any, Any]:
    """Launch headless Chromium (nodriver when enabled, else Playwright)."""
    from core.browser.nodriver_pool import nodriver_enabled

    if nodriver_enabled():
        from core.browser.cdp_page_adapter import acquire_cdp_quick_scan_page

        page = await acquire_cdp_quick_scan_page()
        logger.info("Quick scan launch_browser: using CDP/nodriver")
        return None, None, None, page

    ensure_windows_proactor_policy()

    playwright = await async_playwright().start()
    proxy = load_proxy_from_settings()

    try:
        browser = await playwright.chromium.launch(**get_launch_kwargs(proxy))
    except Exception as exc:
        error_msg = str(exc)
        await playwright.stop()
        if "Executable doesn't exist" in error_msg or "playwright install" in error_msg.lower():
            raise Exception(
                "Playwright browsers are not installed. "
                "Please run 'playwright install chromium' in your backend directory. "
                f"Original error: {error_msg}"
            ) from exc
        raise

    context, page = await create_scan_context(browser)
    return playwright, browser, context, page


async def cleanup_browser(
    page: Optional[Any],
    context: Optional[Any],
    browser: Optional[Any],
    playwright: Optional[Any],
) -> None:
    """Close page/context/browser; stop Playwright or check in CDP lease."""
    cleanup_errors: list[str] = []

    if page is not None and getattr(page, "tab", None) is not None:
        try:
            await page.close()
        except Exception as exc:
            cleanup_errors.append(f"CDP page close error: {exc}")
        if cleanup_errors:
            logger.warning("Cleanup warnings: %s", "; ".join(cleanup_errors))
        return

    for label, resource, method in (
        ("Page", page, "close"),
        ("Context", context, "close"),
        ("Browser", browser, "close"),
    ):
        if resource:
            try:
                await getattr(resource, method)()
            except Exception as exc:
                cleanup_errors.append(f"{label} close error: {exc}")

    if playwright:
        try:
            await playwright.stop()
        except Exception as exc:
            cleanup_errors.append(f"Playwright stop error: {exc}")

    if cleanup_errors:
        logger.warning("Cleanup warnings: %s", "; ".join(cleanup_errors))
