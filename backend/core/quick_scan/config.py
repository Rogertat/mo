"""Central tunables for Quick Analytics Scan."""

from __future__ import annotations

import os

# Signal wait timeouts (seconds)
POST_LOAD_SIGNAL_TIMEOUT_S = float(os.getenv("POST_LOAD_SIGNAL_TIMEOUT_S", "3"))
POST_COOKIE_SIGNAL_TIMEOUT_S = float(os.getenv("POST_COOKIE_SIGNAL_TIMEOUT_S", "2"))
FINAL_SIGNAL_TIMEOUT_S = float(os.getenv("FINAL_SIGNAL_TIMEOUT_S", "2"))
JS_WAIT_TIMEOUT_MS = int(os.getenv("JS_WAIT_TIMEOUT_MS", "3000"))
# AEP Web SDK readiness probe (ms): alloy / window.__alloyNS can attach a beat after the generic
# analytics-signal wait returns (especially on Launch sites), which made the hasAlloy snapshot a flaky
# false-negative. Give the Web SDK global a bounded chance to appear before the final JS check. No-op if
# already present; bounded extra latency only on non-Web-SDK sites. Set 0 to disable.
WEBSDK_PROBE_TIMEOUT_MS = int(os.getenv("WEBSDK_PROBE_TIMEOUT_MS", "4000"))
# Consent-gated Google tags can attach several seconds after the user accepts the banner.
# This probe runs only when Quick Scan actually clicked a consent control.
POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS = int(
    os.getenv("POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS", "12000")
)

# Feature flags
QUICK_SCAN_EVENT_WAITS = os.getenv("QUICK_SCAN_EVENT_WAITS", "true").lower() in ("true", "1", "yes")
QUICK_SCAN_LEGACY_MODE = os.getenv("QUICK_SCAN_LEGACY_MODE", "false").lower() in ("true", "1", "yes")
# An early Adobe signal does not prove that consent-gated Google tags are absent.
# Default to checking consent even after another platform has been detected.
SKIP_COOKIES_IF_DETECTED = os.getenv("SKIP_COOKIES_IF_DETECTED", "false").lower() in (
    "true",
    "1",
    "yes",
)
SKIP_FINAL_WAIT_IF_DETECTED = os.getenv("SKIP_FINAL_WAIT_IF_DETECTED", "true").lower() in ("true", "1", "yes")

# Resource blocking — empty env disables blocking
_block_resources_env = os.getenv("QUICK_SCAN_BLOCK_RESOURCES", "image,font,media")
BLOCKED_RESOURCE_TYPES: set[str] = (
    {t.strip() for t in _block_resources_env.split(",") if t.strip()}
    if _block_resources_env
    else set()
)

# Cookie consent
COOKIE_SELECTOR_TIMEOUT_MS = int(os.getenv("COOKIE_SELECTOR_TIMEOUT_MS", "500"))
COOKIE_BANNER_WAIT_TIMEOUT_MS = int(
    os.getenv("COOKIE_BANNER_WAIT_TIMEOUT_MS", "5000")
)
COOKIE_BANNER_POLL_INTERVAL_MS = int(
    os.getenv("COOKIE_BANNER_POLL_INTERVAL_MS", "250")
)
# The registry currently has 12 vendor-specific and generic selectors. Checking visibility
# is non-blocking during each poll, so including all of them does not multiply the wait budget.
MAX_COOKIE_SELECTORS = int(os.getenv("MAX_COOKIE_SELECTORS", "12"))
COOKIE_SELECTORS = [
    'button:has-text("Accept")',
    'button:has-text("Agree")',
    'button:has-text("Allow all")',
    '[id*="accept"]',
    '[class*="cookie"] button',
]

# Navigation
GOTO_TIMEOUT_MS = int(os.getenv("QUICK_SCAN_GOTO_TIMEOUT_MS", "60000"))

# Browser pool (Phase 2) — reuse Chromium across scans
QUICK_SCAN_BROWSER_POOL = os.getenv("QUICK_SCAN_BROWSER_POOL", "true").lower() in ("true", "1", "yes")

# Domain result cache (Phase 2) — avoid duplicate onboarding scans
QUICK_SCAN_CACHE_ENABLED = os.getenv("QUICK_SCAN_CACHE_ENABLED", "true").lower() in ("true", "1", "yes")
QUICK_SCAN_CACHE_TTL_S = int(os.getenv("QUICK_SCAN_CACHE_TTL_S", "600"))

# Stealth evasions (Phase 2) — reuse audit browser stealth helpers
QUICK_SCAN_STEALTH = os.getenv("QUICK_SCAN_STEALTH", "true").lower() in ("true", "1", "yes")

# Concurrency limit (Phase 2) — cap parallel Playwright scans
QUICK_SCAN_MAX_CONCURRENT = max(1, int(os.getenv("QUICK_SCAN_MAX_CONCURRENT", "3")))

# Structured PERF logging (Phase 2)
QUICK_SCAN_PERF_LOGGING = os.getenv("QUICK_SCAN_PERF_LOGGING", "true").lower() in ("true", "1", "yes")

# AEP Web SDK Edge calls are matched by services.aep_xdm_utils.is_aep_tracking_url (strict
# /ee/…/v{N}/(interact|collect) path regex). The former AEP_WEBSDK_PATHS substring list
# ("/interact", "/ee/", "/ee") was removed 2026-07-02 — it false-matched Google Ads
# /pagead/interaction/, CloudFront /ee… chunks, and Adobe housekeeping. Do not reintroduce it.
