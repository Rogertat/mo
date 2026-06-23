"""Cookie-consent handling — generic + provider-specific selectors."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, List

from services.quick_scan.config import (
    COOKIE_SELECTOR_TIMEOUT_MS,
    COOKIE_SELECTORS,
    MAX_COOKIE_SELECTORS,
)

if TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)

# Provider-specific selectors tried before generic fallbacks (Phase 3)
CONSENT_PROVIDER_SELECTORS: List[str] = [
    # OneTrust
    "#onetrust-accept-btn-handler",
    "button#accept-recommended-btn-handler",
    ".onetrust-close-btn-handler",
    # Cookiebot
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
    "a#CybotCookiebotDialogBodyButtonAccept",
    # TrustArc / common CMP ids
    "#truste-consent-button",
    "#consent-accept-button",
]


async def _try_selectors(page: Page, selectors: List[str], timeout_ms: int) -> bool:
    for selector in selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=timeout_ms):
                await button.click()
                logger.debug("Cookie consent accepted via %s", selector)
                await asyncio.sleep(1)
                return True
        except Exception:
            continue
    return False


async def handle_cookies(page: Page) -> None:
    """Click consent buttons — provider-specific first, then generic."""
    logger.debug("Handling cookie consent...")

    provider_budget = min(3, MAX_COOKIE_SELECTORS)
    generic_budget = max(0, MAX_COOKIE_SELECTORS - provider_budget)

    if await _try_selectors(
        page, CONSENT_PROVIDER_SELECTORS[:provider_budget], COOKIE_SELECTOR_TIMEOUT_MS
    ):
        return

    if generic_budget > 0:
        if await _try_selectors(
            page, COOKIE_SELECTORS[:generic_budget], COOKIE_SELECTOR_TIMEOUT_MS
        ):
            return

    logger.debug("No cookie consent popup found")
