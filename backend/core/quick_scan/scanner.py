"""QuickAnalyticsScanService — phase orchestration."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from models.base import utc_now
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from core.quick_scan.browser import cleanup_browser, launch_browser
from core.quick_scan.browser_pool import browser_pool
from core.quick_scan.config import (
    FINAL_SIGNAL_TIMEOUT_S,
    GOTO_TIMEOUT_MS,
    JS_WAIT_TIMEOUT_MS,
    POST_COOKIE_SIGNAL_TIMEOUT_S,
    POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS,
    POST_LOAD_SIGNAL_TIMEOUT_S,
    QUICK_SCAN_BROWSER_POOL,
    QUICK_SCAN_EVENT_WAITS,
    QUICK_SCAN_LEGACY_MODE,
    QUICK_SCAN_PERF_LOGGING,
    SKIP_COOKIES_IF_DETECTED,
    SKIP_FINAL_WAIT_IF_DETECTED,
    WEBSDK_PROBE_TIMEOUT_MS,
)
from core.quick_scan.cookies import handle_cookies
from core.quick_scan.detection import (
    AnalyticsDetectionState,
    DOM_SCRIPT_SOURCES_EVAL,
    GOOGLE_TAG_PRESENT_JS,
    JS_OBJECTS_EVAL,
    JS_WAIT_FUNCTION,
    WEBSDK_PRESENT_JS,
    compile_results,
    empty_failure_result,
)
from core.quick_scan.status_manager import scan_status_manager
from core.quick_scan.url_utils import format_duration, normalize_url

logger = logging.getLogger(__name__)


class QuickScanCancelled(Exception):
    """Raised when the user cancels an in-flight quick scan."""


def _ensure_not_cancelled(scan_session_id: Optional[str]) -> None:
    if scan_session_id and scan_status_manager.is_scan_cancelled(scan_session_id):
        raise QuickScanCancelled("Scan cancelled by user")


def _log_perf(url: str, results: Dict[str, Any]) -> None:
    """Structured production PERF line for ops dashboards."""
    if not QUICK_SCAN_PERF_LOGGING:
        return
    timing = results.get("timing_breakdown") or {}
    logger.info(
        "QUICK_SCAN_PERF url=%s duration_s=%s browser_init_ms=%s navigation_ms=%s "
        "signal_waits_ms=%s cookies_ms=%s js_check_ms=%s cleanup_ms=%s "
        "launch=%s gtm=%s ga=%s websdk=%s from_cache=%s",
        url,
        results.get("scan_duration_seconds"),
        timing.get("browser_init_ms"),
        timing.get("navigation_ms"),
        timing.get("signal_waits_ms"),
        timing.get("cookies_ms"),
        timing.get("js_check_ms"),
        timing.get("cleanup_ms"),
        results.get("launch_container_detected"),
        results.get("gtm_detected"),
        results.get("ga_detected"),
        results.get("websdk_detected"),
        results.get("from_cache", False),
    )


class QuickAnalyticsScanService:
    """Lightweight analytics presence scanner."""

    def __init__(self) -> None:
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self._timing: Dict[str, float] = {}
        self._from_pool = False

    def _mark(self, key: str, start: float) -> None:
        self._timing[key] = round((time.time() - start) * 1000, 1)

    async def scan(self, url: str, scan_session_id: Optional[str] = None) -> Dict[str, Any]:
        start_time = time.time()
        start_datetime = utc_now()
        self._timing = {}

        logger.info("Starting quick analytics scan for URL: %s", url)

        try:
            _ensure_not_cancelled(scan_session_id)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 5, "initializing", "Initializing browser..."
                )

            original_url = url
            url = normalize_url(url)
            if url != original_url:
                logger.info("Normalized URL: %s → %s", original_url, url)

            _ensure_not_cancelled(scan_session_id)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 10, "initializing", "Starting browser..."
                )

            t0 = time.time()
            from core.browser.nodriver_pool import nodriver_enabled

            if nodriver_enabled():
                logger.info("Quick scan using AUDIT_BROWSER_ENGINE=nodriver (CDP)")
            if QUICK_SCAN_BROWSER_POOL:
                self.context, self.page = await browser_pool.acquire()
                self._from_pool = True
            else:
                self.playwright, self.browser, self.context, self.page = await launch_browser()
                self._from_pool = False
            self._mark("browser_init_ms", t0)

            _ensure_not_cancelled(scan_session_id)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 15, "loading", "Browser ready, loading page..."
                )

            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 20, "loading", "Loading page and detecting analytics..."
                )

            t1 = time.time()
            results = await self._detect_analytics(url, scan_session_id)
            self._mark("detection_ms", t1)

            _ensure_not_cancelled(scan_session_id)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 80, "analyzing", "Phase 3 complete: JavaScript analysis finished"
                )

            duration_seconds = time.time() - start_time
            results["scan_duration_seconds"] = round(duration_seconds, 2)
            results["scan_duration_formatted"] = format_duration(duration_seconds)
            results["scan_start_time"] = start_datetime.isoformat()
            results["scan_end_time"] = utc_now().isoformat()
            results["timing_breakdown"] = dict(self._timing)

            _ensure_not_cancelled(scan_session_id)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 90, "finalizing", "Finalizing results..."
                )

            logger.info(
                "Quick scan completed successfully in %s",
                results["scan_duration_formatted"],
            )
            _log_perf(url, results)
            return results

        except QuickScanCancelled:
            duration_seconds = time.time() - start_time
            logger.info(
                "Quick scan cancelled for session %s after %.1fs",
                scan_session_id,
                duration_seconds,
            )
            return {
                "success": False,
                "cancelled": True,
                "error": "Scan cancelled by user",
                "url": url,
                "scan_duration_seconds": round(duration_seconds, 2),
                "scan_duration_formatted": format_duration(duration_seconds),
                "scan_start_time": start_datetime.isoformat(),
                "scan_end_time": utc_now().isoformat(),
                "timing_breakdown": dict(self._timing),
                **empty_failure_result(url),
            }

        except Exception as exc:
            duration_seconds = time.time() - start_time
            duration_formatted = format_duration(duration_seconds)
            error_str = str(exc)

            is_dns_error = (
                "name not resolved" in error_str.lower()
                or "ERR_NAME_NOT_RESOLVED" in error_str
                or ("domain" in error_str.lower() and "could not be found" in error_str.lower())
                or (isinstance(exc, ValueError) and "domain" in error_str.lower())
            )
            is_timeout_error = (
                isinstance(exc, TimeoutError)
                or "timeout" in error_str.lower()
                or "Page.wait_for_function" in error_str
                or "wait_for_function" in error_str
            )

            if is_dns_error:
                logger.warning("Quick scan DNS error: %s", error_str)
            elif is_timeout_error:
                logger.debug("Quick scan timeout (expected): %s", error_str)
            else:
                logger.error("Quick scan failed: %s", error_str)

            partial = {
                "success": False,
                "error": error_str,
                "url": url,
                "scan_duration_seconds": round(duration_seconds, 2),
                "scan_duration_formatted": duration_formatted,
                "scan_start_time": start_datetime.isoformat(),
                "scan_end_time": utc_now().isoformat(),
                "timing_breakdown": dict(self._timing),
                **empty_failure_result(url),
            }

            if scan_session_id and not is_timeout_error and not is_dns_error:
                scan_status_manager.fail_scan(scan_session_id, error_str, partial)

            return partial

        finally:
            t_cleanup = time.time()
            if self._from_pool:
                await browser_pool.release(self.context, self.page)
            else:
                await cleanup_browser(self.page, self.context, self.browser, self.playwright)
            self._mark("cleanup_ms", t_cleanup)
            self.page = self.context = self.browser = self.playwright = None
            self._from_pool = False

            if scan_session_id and not scan_status_manager.is_scan_cancelled(scan_session_id):
                scan_status_manager.update_progress(
                    scan_session_id, 100, "completed", "Scan complete"
                )

    async def _detect_analytics(
        self, url: str, scan_session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        state = AnalyticsDetectionState()
        self.page.on("request", state.make_request_handler())

        _ensure_not_cancelled(scan_session_id)
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 30, "loading", "Page loaded, waiting for network..."
            )

        logger.debug("Loading page: %s", url)
        t_nav = time.time()
        nav_response = None
        try:
            nav_response = await self.page.goto(
                url, wait_until="domcontentloaded", timeout=GOTO_TIMEOUT_MS
            )
            logger.debug("Page loaded")
        except Exception as goto_error:
            error_str = str(goto_error)
            is_dns_error = (
                "ERR_NAME_NOT_RESOLVED" in error_str
                or "net::ERR_NAME_NOT_RESOLVED" in error_str
                or "name not resolved" in error_str.lower()
                or ("dns" in error_str.lower() and "error" in error_str.lower())
            )
            if is_dns_error:
                try:
                    parsed = urlparse(url)
                    domain = parsed.netloc or parsed.path.split("/")[0]
                except Exception:
                    domain = url
                error_msg = (
                    f"Domain '{domain}' could not be found. "
                    "Please check that the domain name is correct and exists."
                )
                logger.warning("DNS resolution failed for %s: %s", url, error_msg)
                raise ValueError(error_msg) from goto_error
            raise
        self._mark("navigation_ms", t_nav)

        _ensure_not_cancelled(scan_session_id)
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 40, "loading", "Network idle, handling cookies..."
            )

        t_signals = time.time()
        if QUICK_SCAN_LEGACY_MODE:
            try:
                await self.page.wait_for_load_state("networkidle", timeout=5000)
            except Exception as exc:
                if "timeout" in str(exc).lower():
                    logger.debug("Network idle timeout (expected for busy sites)")
            await asyncio.sleep(2)
        elif QUICK_SCAN_EVENT_WAITS:
            await state.wait_for_signal(POST_LOAD_SIGNAL_TIMEOUT_S)
        else:
            await asyncio.sleep(POST_LOAD_SIGNAL_TIMEOUT_S)

        _ensure_not_cancelled(scan_session_id)
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 50, "loading", "Cookie consent handled, waiting for analytics..."
            )

        t_cookies = time.time()
        skip_cookies = (
            SKIP_COOKIES_IF_DETECTED
            and state.has_presence_signal()
            and not QUICK_SCAN_LEGACY_MODE
        )
        cookies_attempted = not skip_cookies
        consent_accepted = False
        if cookies_attempted:
            consent_accepted = await handle_cookies(self.page)
        else:
            logger.info(
                "Quick scan skipped cookie consent for %s (analytics signal already present)",
                url,
            )
        self._mark("cookies_ms", t_cookies)

        # Some CMPs release Google tags asynchronously several seconds after the
        # consent click. Wait specifically for the GTM/gtag global, but only when
        # Quick Scan clicked consent; all other sites pay no probe cost.
        if consent_accepted and POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS > 0:
            try:
                await self.page.wait_for_function(
                    GOOGLE_TAG_PRESENT_JS,
                    timeout=POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS,
                )
                logger.info("Google tag global appeared after cookie consent")
            except Exception as exc:
                if (
                    "timeout" in str(exc).lower()
                    or "wait_for_function" in str(exc)
                ):
                    logger.debug(
                        "No Google tag global appeared within %sms after consent",
                        POST_CONSENT_GOOGLE_TAG_TIMEOUT_MS,
                    )
                else:
                    logger.debug("Post-consent Google tag probe failed: %s", exc)

        if QUICK_SCAN_LEGACY_MODE:
            await asyncio.sleep(3)
        elif QUICK_SCAN_EVENT_WAITS:
            await state.wait_for_signal(POST_COOKIE_SIGNAL_TIMEOUT_S)
        else:
            await asyncio.sleep(POST_COOKIE_SIGNAL_TIMEOUT_S)

        try:
            dom_script_sources = await self.page.evaluate(DOM_SCRIPT_SOURCES_EVAL)
            if not isinstance(dom_script_sources, list):
                dom_script_sources = []
            for src in dom_script_sources:
                state.process_dom_script_src(src)
        except Exception as dom_scan_error:
            logger.debug("DOM script fallback check failed: %s", dom_scan_error)

        _ensure_not_cancelled(scan_session_id)
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 60, "loading", "Checking for analytics scripts..."
            )

        js_check_early: Dict[str, Any] = {}
        try:
            raw_early = await self.page.evaluate(JS_OBJECTS_EVAL)
            js_check_early = raw_early if isinstance(raw_early, dict) else {}
        except Exception:
            pass

        analytics_already_detected = state.analytics_already_detected(js_check_early)

        if not analytics_already_detected:
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 62, "loading", "Waiting for analytics scripts to load..."
                )
            logger.debug("No analytics detected yet, waiting for scripts to load...")
            try:
                await self.page.wait_for_function(
                    JS_WAIT_FUNCTION, timeout=JS_WAIT_TIMEOUT_MS
                )
                logger.debug("Analytics scripts detected after wait")
                if scan_session_id:
                    scan_status_manager.update_progress(
                        scan_session_id, 65, "loading", "Analytics scripts detected"
                    )
            except Exception as exc:
                if "timeout" in str(exc).lower() or "Page.wait_for_function" in str(exc):
                    logger.debug("Analytics scripts not found (site may not have analytics)")
        else:
            logger.debug("Analytics already detected via beacons/scripts, skipping wait")
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 65, "loading", "Analytics already detected"
                )

        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 67, "loading", "Simulating user interactions..."
            )

        await self._simulate_interactions()

        if QUICK_SCAN_LEGACY_MODE:
            await asyncio.sleep(5)
        elif state.has_beacon() and SKIP_FINAL_WAIT_IF_DETECTED:
            pass
        elif QUICK_SCAN_EVENT_WAITS:
            await state.wait_for_signal(FINAL_SIGNAL_TIMEOUT_S)
        else:
            await asyncio.sleep(FINAL_SIGNAL_TIMEOUT_S)

        self._mark("signal_waits_ms", t_signals)

        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 69, "loading", "Finalizing beacon detection..."
            )

        state.second_pass_all_requests()

        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 70, "loading", "Phase 2 complete: Analytics detection finished"
            )

        # AEP Web SDK global (alloy / __alloyNS) often attaches a beat after the generic
        # analytics-signal waits return (especially on Launch sites), which made hasAlloy a flaky
        # false-negative. Give it a bounded chance to appear before the JS snapshot. No-op when already
        # present; only non-Web-SDK sites pay the (tunable) timeout.
        if WEBSDK_PROBE_TIMEOUT_MS > 0:
            try:
                await self.page.wait_for_function(
                    WEBSDK_PRESENT_JS, timeout=WEBSDK_PROBE_TIMEOUT_MS
                )
            except Exception:
                pass

        t_js = time.time()
        js_check = await self._check_javascript_objects(scan_session_id)
        self._mark("js_check_ms", t_js)

        # Distinguish "site has no analytics" from "a bot/security wall blocked us".
        # A block page loads successfully but is not the real site, so detection would
        # otherwise silently report zero tools. Surface it instead.
        block_info = {
            "page_blocked": False,
            "block_reason": None,
            "block_vendor": None,
            "block_status": None,
        }
        try:
            from core.interaction.block_detection import detect_block_from_page

            block = await detect_block_from_page(self.page, nav_response)
            block_info = block.to_dict()
            if block.blocked:
                logger.warning(
                    "QUICK_SCAN_BLOCKED url=%s status=%s vendor=%s reason=%s",
                    url,
                    block.status,
                    block.vendor,
                    block.reason,
                )
        except Exception as block_err:
            logger.debug("Block detection failed for %s: %s", url, block_err)

        try:
            final_url = self.page.url
            dom_script_count = len(await self.page.evaluate(DOM_SCRIPT_SOURCES_EVAL))
        except Exception:
            final_url = url
            dom_script_count = -1
        logger.info(
            "Quick scan detection context url=%s final_url=%s dom_script_count=%s "
            "cookies_attempted=%s consent_accepted=%s network_requests=%s",
            url,
            final_url,
            dom_script_count,
            cookies_attempted,
            consent_accepted,
            len(state.all_requests),
        )

        results = compile_results(state, url, js_check)
        results.update(block_info)
        return results

    async def _simulate_interactions(self) -> None:
        """Light scroll + mouse move to trigger delayed tags."""
        if QUICK_SCAN_LEGACY_MODE:
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(1)
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)
        else:
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(0.3)
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(0.3)

        try:
            await self.page.mouse.move(100, 100)
            await self.page.mouse.move(500, 500)
        except Exception:
            pass

    async def _check_javascript_objects(
        self, scan_session_id: Optional[str] = None
    ) -> Dict[str, Any]:
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 72, "analyzing", "Starting JavaScript object analysis..."
            )

        logger.debug("Phase 3: Checking JavaScript objects for analytics...")
        js_check = await self.page.evaluate(JS_OBJECTS_EVAL)
        if not isinstance(js_check, dict):
            try:
                from core.browser.cdp_page_adapter import coerce_evaluate_object

                coerced = coerce_evaluate_object(js_check)
            except Exception:
                coerced = {}
            if coerced:
                logger.warning(
                    "Quick scan JS object check returned %r; coerced to dict with %s keys",
                    type(js_check).__name__,
                    len(coerced),
                )
                js_check = coerced
            else:
                logger.warning(
                    "Quick scan JS object check returned %r; treating as empty dict",
                    type(js_check).__name__,
                )
                js_check = {}

        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 78, "analyzing", "JavaScript objects analyzed, compiling results..."
            )

        logger.debug("JavaScript check results: %s", js_check)
        return js_check


# Architecture §5 / Step 2.8 — preferred name; old class name kept for callers.
QuickScanOrchestrator = QuickAnalyticsScanService
