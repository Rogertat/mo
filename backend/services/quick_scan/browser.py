"""Playwright browser launch, resource blocking, and cleanup."""

from __future__ import annotations

import asyncio
import logging
import platform
import sys
from typing import Any, Dict, Optional

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from services.quick_scan.config import BLOCKED_RESOURCE_TYPES
from services.web_proxy_settings import choose_random_proxy_from_settings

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


async def launch_browser() -> tuple[Playwright, Browser, BrowserContext, Page]:
    """Launch headless Chromium with optional proxy and resource blocking."""
    ensure_windows_proactor_policy()

    playwright = await async_playwright().start()
    proxy = load_proxy_from_settings()

    launch_kwargs: Dict[str, Any] = {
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

    try:
        browser = await playwright.chromium.launch(**launch_kwargs)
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
        logger.debug("Resource blocking enabled for: %s", BLOCKED_RESOURCE_TYPES)

    return playwright, browser, context, page


async def cleanup_browser(
    page: Optional[Page],
    context: Optional[BrowserContext],
    browser: Optional[Browser],
    playwright: Optional[Playwright],
) -> None:
    """Close page, context, browser, and stop Playwright."""
    cleanup_errors: list[str] = []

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
