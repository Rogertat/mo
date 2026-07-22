"""Pluggable cookie-consent provider strategies."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, List, Protocol

from core.quick_scan.config import (
    COOKIE_BANNER_POLL_INTERVAL_MS,
    COOKIE_BANNER_WAIT_TIMEOUT_MS,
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
                # Visibility checks are deliberately immediate. handle_cookies()
                # owns the deadline, so one absent selector cannot consume it.
                if await button.is_visible(timeout=0):
                    await button.click(timeout=timeout_ms)
                    logger.debug(
                        "Cookie consent accepted via %s (%s)",
                        selector,
                        self.name,
                    )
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


async def handle_cookies(page: Page) -> bool:
    """Poll briefly for a late-rendered consent control and accept it.

    Returns True only when a control was clicked. Callers use that result
    to wait for analytics libraries that load asynchronously after consent.
    """
    logger.debug("Handling cookie consent...")
    loop = asyncio.get_running_loop()
    deadline = loop.time() + (COOKIE_BANNER_WAIT_TIMEOUT_MS / 1000)

    while True:
        checked = 0
        for provider in CONSENT_PROVIDERS:
            if checked >= MAX_COOKIE_SELECTORS:
                break
            budget = min(
                len(provider.selectors),
                MAX_COOKIE_SELECTORS - checked,
            )
            if budget <= 0:
                break
            subset = SelectorConsentProvider(
                provider.name,
                provider.selectors[:budget],
            )
            if await subset.try_accept(page, COOKIE_SELECTOR_TIMEOUT_MS):
                logger.info(
                    "Quick scan accepted cookie consent via %s",
                    provider.name,
                )
                return True
            checked += budget

        remaining_s = deadline - loop.time()
        if remaining_s <= 0:
            break
        await asyncio.sleep(
            min(COOKIE_BANNER_POLL_INTERVAL_MS / 1000, remaining_s)
        )

    logger.debug("No cookie consent popup found")
    return False
