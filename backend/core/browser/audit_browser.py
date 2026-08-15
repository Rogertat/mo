"""
Shared Playwright launch options, stealth evasions, and CTA timing for analytics audits.
Tuned for headless server runs where GA4 collect may be slower than local dev.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

_MINIMAL_STEALTH_INIT = """
(() => {
  try {
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined, configurable: true });
  } catch (e) {}
  try {
    if (!window.chrome) window.chrome = { runtime: {} };
  } catch (e) {}
})();
"""

_stealth_singleton: Any = None
_stealth_import_attempted = False


def is_playwright_stealth_enabled() -> bool:
    return os.getenv("AUDIT_PLAYWRIGHT_STEALTH", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def get_chromium_launch_args() -> List[str]:
    args = [
        "--ignore-certificate-errors",
        "--ignore-certificate-errors-spki-list",
        "--disable-web-security",
        "--disable-features=IsolateOrigins,site-per-process",
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-dev-shm-usage",
    ]
    extra = os.getenv("AUDIT_PLAYWRIGHT_CHROMIUM_ARGS", "").strip()
    if extra:
        args.extend(part for part in extra.split() if part)
    return args


def get_browser_context_options() -> Dict[str, Any]:
    locale = os.getenv("AUDIT_PLAYWRIGHT_LOCALE", "en-US").strip() or "en-US"
    timezone = os.getenv("AUDIT_PLAYWRIGHT_TIMEZONE", "America/New_York").strip() or "America/New_York"
    return {
        "ignore_https_errors": True,
        "user_agent": os.getenv("AUDIT_PLAYWRIGHT_USER_AGENT", DEFAULT_USER_AGENT).strip()
        or DEFAULT_USER_AGENT,
        "viewport": {"width": 1920, "height": 1080},
        "locale": locale,
        "timezone_id": timezone,
        "extra_http_headers": {
            "Accept-Language": os.getenv("AUDIT_PLAYWRIGHT_ACCEPT_LANGUAGE", "en-US,en;q=0.9"),
        },
    }


def _get_stealth_instance() -> Optional[Any]:
    global _stealth_singleton, _stealth_import_attempted
    if _stealth_import_attempted:
        return _stealth_singleton
    _stealth_import_attempted = True
    try:
        from playwright_stealth import Stealth

        _stealth_singleton = Stealth()
    except ImportError:
        logger.warning(
            "playwright-stealth not installed; using minimal in-page stealth init only. "
            "pip install playwright-stealth for full evasions."
        )
        _stealth_singleton = None
    return _stealth_singleton


@dataclass(frozen=True)
class CtaAuditTiming:
    ga4_expect_timeout_ms: int
    ga4_expect_retry_ms: int
    post_click_max_wait_ms: int
    post_click_step_ms: int


def get_cta_audit_timing() -> CtaAuditTiming:
    return CtaAuditTiming(
        ga4_expect_timeout_ms=int(os.getenv("AUDIT_CTA_GA4_EXPECT_TIMEOUT_MS", "4000")),
        ga4_expect_retry_ms=int(os.getenv("AUDIT_CTA_GA4_EXPECT_RETRY_MS", "2000")),
        post_click_max_wait_ms=int(os.getenv("AUDIT_CTA_POST_CLICK_MAX_WAIT_MS", "18000")),
        post_click_step_ms=int(os.getenv("AUDIT_CTA_POST_CLICK_STEP_MS", "200")),
    )



async def apply_playwright_stealth_to_context(context: Any, audit_logger: Any = None) -> bool:
    if not is_playwright_stealth_enabled():
        return False

    stealth = _get_stealth_instance()
    if stealth is not None:
        try:
            await stealth.apply_stealth_async(context)
            if audit_logger:
                audit_logger.info("Applied playwright-stealth evasions to audit browser context")
            return True
        except Exception as e:
            logger.warning("playwright-stealth apply failed: %s", e)

    try:
        await context.add_init_script(_MINIMAL_STEALTH_INIT)
        if audit_logger:
            audit_logger.info("Applied minimal Playwright stealth init script (fallback)")
    except Exception as e:
        logger.debug("Minimal stealth init failed: %s", e)
    return False


async def new_audit_browser_context(browser: Any, audit_logger: Any = None) -> Any:
    context = await browser.new_context(**get_browser_context_options())
    await apply_playwright_stealth_to_context(context, audit_logger=audit_logger)
    try:
        from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT

        await context.add_init_script(AUDIT_DATA_LAYER_HOOK_SCRIPT)
        if audit_logger:
            audit_logger.info("Installed Data Layer capture hook for audit browser context")
    except Exception as exc:
        logger.debug("Data Layer audit hook init failed: %s", exc)
    try:
        from core.audit.sendbeacon_hook import (
            FETCH_KEEPALIVE_CAPTURE_HOOK_SCRIPT,
            SENDBEACON_CAPTURE_HOOK_SCRIPT,
        )

        # Must be installed before page scripts load: alloy binds navigator.sendBeacon at load time,
        # so a post-load patch is too late. Recovers AEP /ee/.../collect link-click payloads that
        # Chromium hides from Playwright (Blob sendBeacon body).
        await context.add_init_script(SENDBEACON_CAPTURE_HOOK_SCRIPT)
        # Same recovery for NAVIGATING clicks, which alloy sends via fetch keepalive instead
        # (post_data invisible to Playwright — Phase-2 ground truth 2026-07-12).
        await context.add_init_script(FETCH_KEEPALIVE_CAPTURE_HOOK_SCRIPT)
        if audit_logger:
            audit_logger.info(
                "Installed sendBeacon + fetch-keepalive capture hooks for audit browser context"
            )
    except Exception as exc:
        logger.debug("sendBeacon audit hook init failed: %s", exc)
    try:
        from env_defaults import env_audit_alloy_hook_enabled

        if env_audit_alloy_hook_enabled():
            from core.audit.alloy_hook import ALLOY_HOOK_SCRIPT

            # Call-site capture for AEP window.alloy / __alloyNS (Tracking Collector Phase 1).
            # Network Collector remains authoritative for Edge delivery.
            await context.add_init_script(ALLOY_HOOK_SCRIPT)
            if audit_logger:
                audit_logger.info("Installed alloy call-site capture hook for audit browser context")
    except Exception as exc:
        logger.debug("alloy audit hook init failed: %s", exc)
    try:
        from env_defaults import env_audit_event_collector_enabled

        if env_audit_event_collector_enabled():
            from core.audit.event_hook import EVENT_COLLECTOR_HOOK_SCRIPT

            await context.add_init_script(EVENT_COLLECTOR_HOOK_SCRIPT)
            if audit_logger:
                audit_logger.info(
                    "Installed Event Collector DOM hook for audit browser context"
                )
    except Exception as exc:
        logger.debug("Event Collector audit hook init failed: %s", exc)
    return context
