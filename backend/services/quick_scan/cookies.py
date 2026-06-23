"""Pluggable cookie-consent provider strategies."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, List, Protocol

from services.quick_scan.config import (
    COOKIE_SELECTOR_TIMEOUT_MS,
    COOKIE_SELECTORS,
    MAX_COOKIE_SELECTORS,
)

if TYPE_CHECKING:
    from playwright.async_api import Page

logger = logging.getLogger(__name__)


class ConsentProvider(Protocol):
    name: str
    selectors: List[str]

    async def try_accept(self, page: Page, timeout_ms: int) -> bool: ...


@dataclass
class SelectorConsentProvider:
    """Consent CMP identified by CSS selectors."""

    name: str
    selectors: List[str] = field(default_factory=list)

    async def try_accept(self, page: Page, timeout_ms: int) -> bool:
        for selector in self.selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=timeout_ms):
                    await button.click()
                    logger.debug("Cookie consent accepted via %s (%s)", selector, self.name)
                    await asyncio.sleep(1)
                    return True
            except Exception:
                continue
        return False


# Registry — add new CMPs here without changing handle_cookies()
CONSENT_PROVIDERS: List[SelectorConsentProvider] = [
    SelectorConsentProvider(
        name="onetrust",
        selectors=[
            "#onetrust-accept-btn-handler",
            "button#accept-recommended-btn-handler",
            ".onetrust-close-btn-handler",
        ],
    ),
    SelectorConsentProvider(
        name="cookiebot",
        selectors=[
            "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
            "a#CybotCookiebotDialogBodyButtonAccept",
        ],
    ),
    SelectorConsentProvider(
        name="trustarc",
        selectors=["#truste-consent-button", "#consent-accept-button"],
    ),
    SelectorConsentProvider(
        name="generic",
        selectors=COOKIE_SELECTORS,
    ),
]


async def handle_cookies(page: Page) -> None:
    """Try registered consent providers in order, capped by MAX_COOKIE_SELECTORS."""
    logger.debug("Handling cookie consent...")
    attempts = 0
    for provider in CONSENT_PROVIDERS:
        if attempts >= MAX_COOKIE_SELECTORS:
            break
        budget = min(len(provider.selectors), MAX_COOKIE_SELECTORS - attempts)
        if budget <= 0:
            break
        subset = SelectorConsentProvider(provider.name, provider.selectors[:budget])
        if await subset.try_accept(page, COOKIE_SELECTOR_TIMEOUT_MS):
            return
        attempts += budget

    logger.debug("No cookie consent popup found")
