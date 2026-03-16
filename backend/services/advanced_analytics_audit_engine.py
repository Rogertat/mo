#!/usr/bin/env python3
"""
Advanced Analytics Audit Engine
Adobe Analytics presence detection and validation using Playwright
"""

import asyncio
import json
import logging
import re
import random
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple
from urllib.parse import parse_qs, urlparse
from sqlalchemy.orm import Session
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)

# GA4 / GTM detection constants
# GA4 hits can go to regional hosts like region1.google-analytics.com and can use /g/collect or /mp/collect
GA4_HOSTS_EXACT = {"www.google-analytics.com", "analytics.google.com"}
GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net")
GA4_PATHS = {"/g/collect", "/mp/collect"}
BUSINESS_EVENTS = {"purchase", "add_to_cart", "form_submit"}

def _has_running_event_loop() -> bool:
    """Check if there is a running event loop in the current context"""
    try:
        loop = asyncio.get_running_loop()
        return loop.is_running() if loop else False
    except RuntimeError:
        # No event loop running in this thread
        return False

class AdvancedAnalyticsAuditEngine:
    """Advanced analytics audit engine for Adobe Analytics detection"""
    
    def __init__(self, db: Session, shared_browser=None, shared_context=None, audit_type: str = "launch"):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser  # Use shared browser if provided
        self.context = shared_context  # Use shared context if provided
        self.page = None
        self.owns_browser = shared_browser is None  # Flag to track if we need to close browser
        # GA4 hit storage per page
        self.ga4_hits: List[Dict[str, Any]] = []
        # GTM / GA4 console issues (errors & warnings)
        self.gtm_console_issues: List[Dict[str, Any]] = []
        self.audit_type = (audit_type or "launch").strip().lower()

    def _is_ga4_collect(self, host: str, path: str) -> bool:
        """Return True if the request host/path looks like a GA4 collect endpoint."""
        h = (host or "").lower()
        p = path or ""
        if p not in GA4_PATHS:
            return False
        if h in GA4_HOSTS_EXACT:
            return True
        return any(h.endswith(suf) for suf in GA4_HOST_SUFFIXES)
    
    async def run_comprehensive_audit(self, url: str, audit_logger: AuditLogger, audit_session_id: str = None, base_url: str = None) -> Dict[str, Any]:
        """
        Run comprehensive Adobe Analytics audit on a website
        
        Args:
            url: Website URL to audit
            audit_logger: Logger instance
            audit_session_id: Optional audit session ID for cancellation checks
            base_url: Optional base URL to identify if this is the base URL (for 404 tracking)
            
        Returns:
            Dict containing audit results
        """
        self.audit_logger = audit_logger
        self.audit_session_id = audit_session_id  # Store for use in helper methods
        audit_logger.info(f"Starting Adobe Analytics audit for {url}")
        
        try:
            # Check for cancellation before starting
            audit_logger.info(f"Checking cancellation status for session: {audit_session_id}")
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled before browser initialization")
                return self._create_cancelled_result(url)
            
            # Initialize browser
            await self._initialize_browser()
            
            # Check for cancellation after browser initialization
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after browser initialization")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # GTM audit mode: GA4-only capture + GTM/GA4 interaction + GTM configuration scenarios
            if self.audit_type == "gtm":
                # Reset GA4 and console state for this run
                self.ga4_hits = []
                self.gtm_console_issues = []
                await self._collect_ga4_hits_only(url)

                # Core GA4 behavior scenarios (page_view, business events, duplicates, etc.)
                ga4_core_scenarios = self._generate_ga4_scenarios(self.ga4_hits, url)
                # GTM interaction scenarios (CTA & forms)
                cta_scenarios = await self._run_gtm_cta_checks(url)
                form_scenarios = await self._run_gtm_form_checks(url)
                # GTM config scenarios (snippet presence, library validation)
                tag_presence_scenarios = await self._run_gtm_tag_presence_audit(url)
                library_validation_scenarios = await self._run_gtm_library_validation(url)
                # Error detection based on console output
                error_scenarios = self._generate_gtm_error_detection_scenarios(url)

                scenario_results = (
                    ga4_core_scenarios
                    + cta_scenarios
                    + form_scenarios
                    + tag_presence_scenarios
                    + library_validation_scenarios
                    + error_scenarios
                )
                total_scenarios = len(scenario_results)
                passed_scenarios = len([s for s in scenario_results if s['status'] == 'PASS'])
                failed_scenarios = len([s for s in scenario_results if s['status'] == 'FAIL'])
                warning_scenarios = len([s for s in scenario_results if s['status'] == 'WARN'])

                weighted_score_result = self._calculate_weighted_score(scenario_results)
                health_score = weighted_score_result['health_score']
                category_scores = weighted_score_result['category_scores']

                overall_status = "COMPLETED" if health_score >= 60 else "FAIL"
                evidence_summary = {
                    "total_pages_scanned": 1,
                    "total_scenarios": total_scenarios,
                    "passed_scenarios": passed_scenarios,
                    "failed_scenarios": failed_scenarios,
                    "warning_scenarios": warning_scenarios,
                }
                technical_details = {
                    "category_breakdown": category_scores,
                    "audit_type": "gtm",
                }
                recommendations = []
                for s in scenario_results:
                    if s.get("status") in ("FAIL", "WARN") and s.get("recommendation"):
                        recommendations.append(s["recommendation"])

                return {
                    "audit_session_id": audit_logger.audit_session_id,
                    "url": url,
                    "overall_status": overall_status,
                    "health_score": health_score,
                    "total_scenarios": total_scenarios,
                    "passed_scenarios": passed_scenarios,
                    "failed_scenarios": failed_scenarios,
                    "warning_scenarios": warning_scenarios,
                    "evidence_summary": evidence_summary,
                    "recommendations": recommendations,
                    "technical_details": technical_details,
                    "scenario_results": scenario_results,
                }

            # Run Adobe Analytics detection
            detection_results = await self._detect_adobe_analytics(url)

            # Check for cancellation after Adobe Analytics detection
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after Adobe Analytics detection")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # Run CTA tracking analysis
            cta_results = await self._run_cta_tracking_analysis(url)
            
            # Check for cancellation after CTA analysis
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after CTA tracking analysis")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # Run form tracking analysis
            form_results = await self._run_form_tracking_analysis(url)
            
            # Check for cancellation after form analysis
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after form tracking analysis")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # Run scroll depth analysis
            scroll_results = await self._run_scroll_depth_analysis(url)
            
            # Check for cancellation after scroll depth analysis
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after scroll depth analysis")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # Run 404 tracking analysis ONLY for base URL
            # Normalize both URLs for comparison to handle trailing slashes, protocol differences, etc.
            page404_results = None
            if base_url:
                # Normalize both URLs for comparison
                normalized_current = url.replace('https://', '').replace('http://', '').rstrip('/')
                normalized_base = base_url.replace('https://', '').replace('http://', '').rstrip('/')
                
                if normalized_current == normalized_base:
                    audit_logger.info("Running 404 error page tagging analysis (base URL only)...")
                    page404_results = await self._run_404_tracking_analysis(base_url)
                
                # Check for cancellation after 404 tracking analysis
                if audit_session_id and self._is_audit_cancelled(audit_session_id):
                    audit_logger.info("Audit cancelled after 404 tracking analysis")
                    await self._cleanup_browser()
                    return self._create_cancelled_result(url)
            
            # Generate scenario results based on detection and CTA results
            scenario_results = self._generate_scenario_results(detection_results, cta_results, scroll_results)

            # ------------------------------------------------------------------
            # GA4 / GTM scenarios (based on captured GA4 hits)
            # ------------------------------------------------------------------
            if self.ga4_hits:
                ga4_scenarios = self._generate_ga4_scenarios(self.ga4_hits, url)
                scenario_results.extend(ga4_scenarios)
            
            if cta_results:
                # Filter out PASS scenarios and CSV-only scenarios for UI display
                ui_cta_scenarios = [
                    scenario for scenario in cta_results['cta_scenarios'] 
                    if scenario['status'] in ['FAIL', 'WARN'] and not scenario.get('csv_only', False)
                ]
                scenario_results.extend(ui_cta_scenarios)
            
            # Add form tracking scenarios
            if form_results:
                # Include all form tracking scenarios
                scenario_results.extend(form_results.get('form_scenarios', []))
            else:
                # Do not mark as FAIL when the analysis couldn't be performed (timeouts/selectors/CMP/bot protections)
                scenario_results.append({
                    "scenario_id": "form_tracking_analysis",
                    "scenario_title": "Form Tracking Analysis",
                    "status": "WARN",
                    "evidence": ["Form tracking analysis returned no results (engine did not run or failed silently)"],
                    "details": "Form tracking analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                    "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate form beacons manually for this page."
                })
            
            # Add 404 tracking scenario (only for base URL)
            if page404_results:
                scenario_results.append(page404_results)
            
            # Calculate overall results (for backward compatibility)
            total_scenarios = len(scenario_results)
            passed_scenarios = len([s for s in scenario_results if s['status'] == 'PASS'])
            failed_scenarios = len([s for s in scenario_results if s['status'] == 'FAIL'])
            warning_scenarios = len([s for s in scenario_results if s['status'] == 'WARN'])
            
            # Calculate weighted health score using PRD-based scoring
            weighted_score_result = self._calculate_weighted_score(scenario_results)
            health_score = weighted_score_result['health_score']
            category_scores = weighted_score_result['category_scores']
            
            # Determine overall status based on PRD score ranges
            if health_score >= 90:
                overall_status = "COMPLETED"  # EXCELLENT
            elif health_score >= 75:
                overall_status = "COMPLETED"  # GOOD
            elif health_score >= 60:
                overall_status = "WARN"  # FAIR
            elif health_score >= 40:
                overall_status = "WARN"  # POOR
            else:
                overall_status = "FAIL"  # CRITICAL
            
            # Generate evidence summary
            evidence_summary = self._generate_evidence_summary(detection_results, url)
            
            # Add CTA tracking data to evidence summary
            if cta_results:
                evidence_summary.update({
                    "cta_total_interactions": cta_results['total_interactions'],
                    "cta_successful_interactions": cta_results['successful_interactions'],
                    "cta_failed_interactions": cta_results['failed_interactions'],
                    "cta_tracking_calls_with_link_params": cta_results['tracking_calls_with_link_params'],
                    "cta_navigation_events": cta_results['navigation_events'],
                    "cta_popup_events": cta_results['popup_events'],
                    "cta_timeout_events": cta_results['timeout_events']
                })
            
            # Add form tracking data to evidence summary
            if form_results:
                evidence_summary.update({
                    "form_total_scenarios": form_results['total_scenarios'],
                    "form_passed_scenarios": form_results['passed_scenarios'],
                    "form_failed_scenarios": form_results['failed_scenarios'],
                    "forms_found": form_results['forms_found'],
                    "tracking_beacons_captured": form_results['tracking_beacons_captured']
                })
            
            # Generate recommendations
            recommendations = self._generate_recommendations(detection_results, health_score)
            
            # Add CTA tracking recommendations
            if cta_results:
                cta_recommendations = self._generate_cta_recommendations(cta_results)
                recommendations.extend(cta_recommendations)
            
            # Generate technical details
            technical_details = self._generate_technical_details(detection_results)
            
            # Add PRD-based category breakdown to technical details
            technical_details['category_breakdown'] = category_scores
            technical_details['score_interpretation'] = {
                'status': 'EXCELLENT' if health_score >= 90 else 
                         'GOOD' if health_score >= 75 else 
                         'FAIR' if health_score >= 60 else 
                         'POOR' if health_score >= 40 else 'CRITICAL',
                'label': 'Excellent' if health_score >= 90 else 
                        'Good' if health_score >= 75 else 
                        'Fair' if health_score >= 60 else 
                        'Poor' if health_score >= 40 else 'Critical',
                'description': 'All core analytics components implemented successfully' if health_score >= 90 else 
                              'Minor gaps or isolated missing elements' if health_score >= 75 else 
                              'Key areas incomplete or partially configured' if health_score >= 60 else 
                              'Several components missing or misfiring' if health_score >= 40 else 
                              'Major tracking failure; analytics unreliable',
                'score': health_score
            }
            
            # Add CTA tracking technical details
            if cta_results:
                technical_details["cta_tracking_analysis"] = {
                    "total_interactions": cta_results['total_interactions'],
                    "successful_interactions": cta_results['successful_interactions'],
                    "failed_interactions": cta_results['failed_interactions'],
                    "tracking_calls_with_link_params": cta_results['tracking_calls_with_link_params'],
                    "navigation_events": cta_results['navigation_events'],
                    "popup_events": cta_results['popup_events'],
                    "timeout_events": cta_results['timeout_events'],
                    "success_rate": (cta_results['successful_interactions'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0,
                    "link_tracking_rate": (cta_results['tracking_calls_with_link_params'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0,
                    "all_scenarios": cta_results['cta_scenarios']  # Include all scenarios for CSV export
                }
            
            # Add form tracking technical details
            if form_results:
                technical_details["form_tracking_analysis"] = {
                    "total_scenarios": form_results['total_scenarios'],
                    "passed_scenarios": form_results['passed_scenarios'],
                    "failed_scenarios": form_results['failed_scenarios'],
                    "forms_found": form_results['forms_found'],
                    "tracking_beacons_captured": form_results['tracking_beacons_captured'],
                    "success_rate": (form_results['passed_scenarios'] / form_results['total_scenarios'] * 100) if form_results['total_scenarios'] > 0 else 0,
                    "all_scenarios": form_results['form_scenarios']  # Include all scenarios for CSV export
                }
            
            # Add scroll depth technical details
            if scroll_results:
                technical_details["scroll_depth_analysis"] = {
                    "result": scroll_results.get('result'),
                    "scroll_events_count": scroll_results.get('scroll_events_count', 0),
                    "adobe_analytics_scroll_count": scroll_results.get('adobe_analytics_scroll_count', 0),
                    "websdk_scroll_count": scroll_results.get('websdk_scroll_count', 0),
                }
            
            audit_logger.info(f"Adobe Analytics audit completed: {health_score}% health score, {overall_status} status")
            
            return {
                "audit_session_id": audit_logger.audit_session_id,
                "url": url,
                "overall_status": overall_status,
                "health_score": health_score,
                "total_scenarios": total_scenarios,
                "passed_scenarios": passed_scenarios,
                "failed_scenarios": failed_scenarios,
                "warning_scenarios": warning_scenarios,
                "evidence_summary": evidence_summary,
                "recommendations": recommendations,
                "technical_details": technical_details,
                "scenario_results": scenario_results
            }
            
        except Exception as e:
            audit_logger.error(f"Adobe Analytics audit failed: {str(e)}")
            raise
        finally:
            await self._cleanup()
    
    async def _initialize_browser(self):
        """Initialize Playwright browser or reuse shared browser"""
        if self.browser and self.context:
            # Using shared browser - just create a new page
            self.audit_logger.info("Using shared browser instance")
            self.page = await self.context.new_page()
        else:
            # Launch our own browser
            self.audit_logger.info("Initializing browser...")
            
            playwright = await async_playwright().start()
            self.browser = await playwright.chromium.launch(
                headless=True,  # Headless mode enabled for production
                args=[
                    '--ignore-certificate-errors',
                    '--ignore-certificate-errors-spki-list',
                    '--disable-web-security',
                    '--disable-features=IsolateOrigins,site-per-process',
                ]
            )
            
            self.context = await self.browser.new_context(
                ignore_https_errors=True,
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080}
            )
            
            self.page = await self.context.new_page()

    async def _collect_ga4_hits_only(self, url: str) -> None:
        """Navigate and capture GA4 /g/collect hits (GTM audit mode)."""
        if not self.page:
            await self._initialize_browser()

        # Ensure console issues list is reset
        if not hasattr(self, "gtm_console_issues"):
            self.gtm_console_issues = []

        def handle_request(request):
            try:
                url_str = request.url
                parsed = urlparse(url_str)
                if self._is_ga4_collect(parsed.hostname or "", parsed.path):
                    qs = parse_qs(parsed.query)

                    # Measurement Protocol (/mp/collect) can use POST body
                    try:
                        if parsed.path == "/mp/collect" and request.method and request.method.upper() == "POST":
                            post_data = request.post_data or ""
                            if post_data:
                                qs_post = parse_qs(post_data)
                                qs.update(qs_post)
                    except Exception:
                        pass

                    def _first(key: str, default: str = "") -> str:
                        return qs.get(key, [default])[0]

                    event_name = _first("en", "unknown_event")
                    measurement_id = _first("tid", "unknown")
                    page_url = _first("dl", url)
                    protocol_version = _first("v", "")

                    params: Dict[str, str] = {}
                    for k, v in qs.items():
                        if k.startswith("ep.") and v:
                            params[k] = v[0]

                    self.ga4_hits.append({
                        "eventName": event_name,
                        "measurementId": measurement_id,
                        "pageUrl": page_url,
                        "parameters": params,
                        "timestamp": datetime.utcnow().isoformat().replace("+00:00", "Z"),
                        "v": protocol_version,
                        "count": 1,
                    })
            except Exception:
                pass

        def handle_console(msg):
            """Capture GTM/GA4-related console errors & warnings for Error Detection."""
            try:
                msg_type = (msg.type or "").lower()
                text = msg.text or ""
                if msg_type not in ("error", "warning"):
                    return
                # Heuristic: only keep messages that look related to GTM / GA / dataLayer
                lower = text.lower()
                if any(
                    key in lower
                    for key in (
                        "googletagmanager.com",
                        "gtm.js",
                        "gtm-",
                        "google analytics",
                        "ga4",
                        "gtag(",
                        "datalayer.push",
                        "dataLayer is not defined",
                    )
                ):
                    self.gtm_console_issues.append(
                        {
                            "type": msg_type,
                            "text": text,
                        }
                    )
            except Exception:
                # Console capture is best-effort only
                pass

        # Attach listener (safe if attached multiple times — play only for this run)
        self.page.on("request", handle_request)
        self.page.on("console", handle_console)

        await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            await self.page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass

        # Basic interaction to trigger potential GA4 events (best-effort)
        try:
            await self.page.mouse.wheel(0, 800)
        except Exception:
            pass

    async def _run_gtm_tag_presence_audit(self, url: str) -> List[Dict[str, Any]]:
        """
        Inspect the DOM for GTM script/noscript snippet presence.
        This is intentionally tolerant of modern CMP / lazy-load setups:
          - PASS: script + noscript iframe present
          - WARN: script present, noscript missing
          - FAIL: no GTM snippet found
        """
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        try:
            result = await page.evaluate(
                """
                () => {
                    const head = document.head || document.querySelector('head');
                    const body = document.body || document.querySelector('body');
                    const scriptSelector = 'script[src*="googletagmanager.com/gtm.js"]';
                    const nsSelector = 'noscript iframe[src*="googletagmanager.com/ns.html"]';

                    const scriptInHead = !!(head && head.querySelector(scriptSelector));
                    const scriptInBody = !!(body && body.querySelector(scriptSelector));
                    const anyScript = scriptInHead || scriptInBody;
                    const noscriptIframe = !!document.querySelector(nsSelector);

                    return {
                        scriptInHead,
                        scriptInBody,
                        anyScript,
                        noscriptIframe,
                    };
                }
                """
            )
        except Exception:
            # If we cannot inspect DOM, return neutral (no scenario)
            return scenarios

        script_in_head = bool(result.get("scriptInHead"))
        any_script = bool(result.get("anyScript"))
        noscript_iframe = bool(result.get("noscriptIframe"))

        if any_script and noscript_iframe:
            status = "PASS"
            details = "GTM script and noscript iframe snippet are both present."
        elif any_script and not noscript_iframe:
            status = "WARN"
            details = (
                "GTM script is present but noscript iframe is missing. "
                "This is often acceptable for modern CMP / lazy-load setups, "
                "but may reduce coverage for users without JavaScript."
            )
        else:
            status = "FAIL"
            details = "No GTM script or noscript snippet was detected in the DOM."

        evidence: List[str] = []
        if script_in_head:
            evidence.append("GTM script found in <head>.")
        elif any_script:
            evidence.append("GTM script found outside <head> (e.g., in <body>).")
        else:
            evidence.append("No <script src=\"https://www.googletagmanager.com/gtm.js?id=GTM-XXXX\"> found.")

        if noscript_iframe:
            evidence.append("GTM <noscript><iframe src=\"https://www.googletagmanager.com/ns.html?id=GTM-XXXX\"></iframe></noscript> found.")
        else:
            evidence.append("No GTM noscript iframe found.")

        scenarios.append(
            {
                "scenario_id": "gtm_tag_presence",
                "scenario_title": "GTM Tag Presence Audit",
                "status": status,
                "evidence": evidence,
                "details": details,
                "recommendation": (
                    "Keep GTM script in <head> with a matching noscript iframe for optimal coverage."
                    if status == "PASS"
                    else "Ensure the GTM script is present in <head> and consider adding the noscript iframe for non‑JS users."
                    if status == "WARN"
                    else "Implement the standard GTM container snippet (script + noscript) on this page."
                ),
            }
        )

        return scenarios

    async def _run_gtm_library_validation(self, url: str) -> List[Dict[str, Any]]:
        """
        Validate GTM runtime objects on window:
          - window.dataLayer exists and is an Array
          - window.google_tag_manager exists (container loaded)
          - dataLayer has at least one base config/pageload push
        """
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        try:
            result = await page.evaluate(
                """
                () => {
                    const hasDataLayer = typeof window.dataLayer !== 'undefined';
                    const dataLayerIsArray = hasDataLayer && Array.isArray(window.dataLayer);
                    const dataLayerLength = hasDataLayer && dataLayerIsArray ? window.dataLayer.length : 0;
                    const hasGoogleTagManager = typeof window.google_tag_manager !== 'undefined';
                    const gtmContainerIds = hasGoogleTagManager
                        ? Object.keys(window.google_tag_manager || {}).filter(k => k.startsWith('GTM-'))
                        : [];

                    return {
                        hasDataLayer,
                        dataLayerIsArray,
                        dataLayerLength,
                        hasGoogleTagManager,
                        gtmContainerIds,
                    };
                }
                """
            )
        except Exception:
            # If JS evaluation fails, treat as no GTM library detected
            result = {
                "hasDataLayer": False,
                "dataLayerIsArray": False,
                "dataLayerLength": 0,
                "hasGoogleTagManager": False,
                "gtmContainerIds": [],
            }

        has_dl = bool(result.get("hasDataLayer"))
        dl_is_array = bool(result.get("dataLayerIsArray"))
        dl_len = int(result.get("dataLayerLength") or 0)
        has_gtm = bool(result.get("hasGoogleTagManager"))
        containers = result.get("gtmContainerIds") or []

        # Decide status
        if has_dl and dl_is_array and dl_len > 0 and has_gtm:
            status = "PASS"
            details = "dataLayer is initialized as an Array with at least one entry and GTM container is loaded."
        elif has_dl and dl_is_array and has_gtm:
            status = "WARN"
            details = (
                "dataLayer exists and GTM is loaded, but no pushes were observed during the audit window. "
                "Minimal implementations may only push a small number of events; verify base config/pageload pushes."
            )
        else:
            status = "FAIL"
            details = (
                "dataLayer and/or GTM runtime objects are not in a healthy state. "
                "This usually indicates GTM is not properly initialized on this page."
            )

        evidence: List[str] = [
            f"hasDataLayer={has_dl}",
            f"dataLayerIsArray={dl_is_array}",
            f"dataLayerLength={dl_len}",
            f"hasGoogleTagManager={has_gtm}",
            f"gtmContainerIds={containers}",
        ]

        scenarios.append(
            {
                "scenario_id": "gtm_library_validation",
                "scenario_title": "GTM Library Validation",
                "status": status,
                "evidence": evidence,
                "details": details,
                "recommendation": (
                    "GTM library and dataLayer look healthy; keep monitoring for regressions."
                    if status == "PASS"
                    else "Review GTM initialization and ensure a base dataLayer declaration (window.dataLayer = window.dataLayer || []) "
                    "and initial pushes are in place before key interactions."
                    if status == "WARN"
                    else "Implement or fix the GTM container snippet so that window.dataLayer is an Array and window.google_tag_manager is available."
                ),
            }
        )

        return scenarios

    def _generate_gtm_error_detection_scenarios(self, url: str) -> List[Dict[str, Any]]:
        """
        Build Error Detection scenarios from GTM/GA4-related console output captured during GA4-only run.
        PASS  -> no tracking-related console errors/warnings
        WARN  -> only warnings (no hard failures)
        FAIL  -> at least one error from GTM/GA/GA4 runtime
        """
        scenarios: List[Dict[str, Any]] = []

        issues = getattr(self, "gtm_console_issues", []) or []
        if not issues:
            scenarios.append(
                {
                    "scenario_id": "gtm_error_detection",
                    "scenario_title": "GTM / GA4 Error Detection",
                    "status": "PASS",
                    "evidence": ["No GTM/GA4-related console errors or warnings detected during the audit window."],
                    "details": "Console is clean of GTM/GA4-related errors and warnings.",
                    "recommendation": "Keep monitoring browser console for GTM/GA4 errors during deployments.",
                }
            )
            return scenarios

        # Partition issues by severity
        errors = [i for i in issues if i.get("type") == "error"]
        warnings = [i for i in issues if i.get("type") == "warning"]

        if errors:
            status = "FAIL"
            details = "One or more GTM/GA4-related console errors were detected; these may break tracking."
        else:
            status = "WARN"
            details = "Only GTM/GA4-related console warnings were detected; tracking may still function but should be reviewed."

        evidence_lines: List[str] = []
        for item in issues[:20]:
            evidence_lines.append(f"[{item.get('type','?').upper()}] {item.get('text','')}")
        if len(issues) > 20:
            evidence_lines.append(f"... and {len(issues) - 20} more console messages.")

        scenarios.append(
            {
                "scenario_id": "gtm_error_detection",
                "scenario_title": "GTM / GA4 Error Detection",
                "status": status,
                "evidence": evidence_lines,
                "details": details,
                "recommendation": (
                    "Investigate and fix the reported GTM/GA4 console errors before relying on analytics data."
                    if status == "FAIL"
                    else "Review GTM/GA4 console warnings and clean up non-critical issues to improve tracking robustness."
                ),
            }
        )

        return scenarios

    async def _run_gtm_cta_checks(self, url: str) -> List[Dict[str, Any]]:
        """Click ALL CTAs and verify GA4 events fire via GTM."""
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        # Expanded CTA selectors to include common button-like elements
        locator = page.locator(
            "button, input[type='button'], input[type='submit'], a[role='button'], "
            "[role='button'], a.btn, div.btn, [data-cta]"
        )
        total = await locator.count()

        # Iterate over all detected CTA-like elements
        for i in range(total):
            button = locator.nth(i)
            if not await button.is_visible():
                continue

            text = (await button.inner_text()).strip() or "<no text>"
            before_len = len(self.ga4_hits)

            try:
                await button.click(timeout=5000, force=True)
                # Increased wait after click; best-effort network idle to capture delayed GA4 hits
                await page.wait_for_timeout(3000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=3000)
                except Exception:
                    pass
            except Exception:
                # If a specific CTA cannot be clicked, skip it and continue
                continue

            new_events = self.ga4_hits[before_len:]
            if not new_events:
                scenarios.append({
                    "scenario_id": "gtm_cta_tracking_missing",
                    "scenario_title": "GTM CTA tracking not configured",
                    "status": "FAIL",
                    "evidence": [f'CTA "{text}" on {url} produced no GA4 event'],
                    "details": f'CTA "{text}" was clicked but no GA4 collect hit was detected',
                    "recommendation": "Configure a GTM tag to send a GA4 event with CTA context when this button is clicked.",
                })
                continue

            first = new_events[0]
            event_name = first.get("eventName") or "unknown_event"
            params = first.get("parameters", {})

            has_label = any(k in params for k in ("ep.link_text", "ep.section", "ep.position"))

            # Relaxed PASS criteria: any GA4 event counts as PASS; missing context params becomes WARN
            status = "PASS" if new_events else "FAIL"
            if status == "PASS" and not has_label:
                status = "WARN"
            scenarios.append({
                "scenario_id": "gtm_cta_tracking",
                "scenario_title": "GTM CTA tracking via GA4",
                "status": status,
                "evidence": [
                    f'CTA "{text}" on {url} triggered GA4 event "{event_name}" with params {params}'
                ],
                "details": f'CTA "{text}" click produced GA4 event "{event_name}"',
                "recommendation": (
                    "Add descriptive ep.* parameters (ep.link_text, ep.section, ep.position) to this CTA event for better reporting."
                    if status == "WARN"
                    else "CTA click is correctly tracked via GA4; verify reporting in GA4."
                ),
            })

        return scenarios

    async def _run_gtm_form_checks(self, url: str) -> List[Dict[str, Any]]:
        """Submit ALL visible forms and verify GA4 events fire with form context."""
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        # Broaden form detection for modals / dynamic UIs (some flows use role-based or data attributes)
        forms = page.locator("form, [role='form'], [data-form], [data-testid*='form']")
        count = await forms.count()
        if count == 0:
            return scenarios

        # Iterate over all visible forms
        for fi in range(count):
            form = forms.nth(fi)
            if not await form.is_visible():
                continue

            # Fill ALL required fields within this form/container (best-effort)
            required_fields = form.locator(
                "input[required], textarea[required], select[required], "
                "input[aria-required='true'], textarea[aria-required='true'], select[aria-required='true']"
            )
            req_count = await required_fields.count()
            for ri in range(req_count):
                field = required_fields.nth(ri)
                try:
                    if not await field.is_visible():
                        continue
                    if await field.is_disabled():
                        continue
                except Exception:
                    continue

                try:
                    tag = (await field.evaluate("el => el.tagName")) or ""
                except Exception:
                    tag = ""
                tag = tag.lower()

                ftype = ""
                try:
                    ftype = ((await field.get_attribute("type")) or "").lower()
                except Exception:
                    ftype = ""

                # Avoid filling hidden tokens / non-user inputs
                if ftype in {"hidden", "file"}:
                    continue

                try:
                    if tag == "select":
                        # Choose first non-empty option
                        try:
                            await field.select_option(index=1)
                        except Exception:
                            # fallback to first option
                            await field.select_option(index=0)
                    elif ftype in {"checkbox", "radio"}:
                        if not await field.is_checked():
                            await field.check()
                    elif ftype == "email":
                        await field.fill("test@example.com")
                    elif ftype == "tel":
                        await field.fill("9999999999")
                    elif ftype == "number":
                        await field.fill("1")
                    elif ftype == "date":
                        await field.fill("2026-01-01")
                    elif tag == "textarea":
                        await field.fill("test")
                    else:
                        await field.fill("test")
                except Exception:
                    # Best-effort only; continue to next required field
                    continue

            before_len = len(self.ga4_hits)

            try:
                # Always click a submit control; do NOT call form.submit() (bypasses GTM triggers)
                submit_btn = form.locator("button[type='submit'], input[type='submit'], [data-submit], [data-testid*='submit']").first
                if await submit_btn.is_visible() and not await submit_btn.is_disabled():
                    await submit_btn.click(timeout=5000, force=True)
                else:
                    # As a fallback, try clicking a button-like element inside the container
                    fallback_btn = form.locator("[role='button'], button").first
                    if await fallback_btn.is_visible() and not await fallback_btn.is_disabled():
                        await fallback_btn.click(timeout=5000, force=True)
                    else:
                        # If we cannot find a clickable submit, skip this form
                        continue

                # Increased wait after submit; best-effort network idle to capture delayed GA4 hits
                await page.wait_for_timeout(4000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=4000)
                except Exception:
                    pass
            except Exception:
                # If this form cannot be submitted safely, skip to the next one
                continue

            new_events = self.ga4_hits[before_len:]
            if not new_events:
                scenarios.append({
                    "scenario_id": "gtm_form_submit_missing",
                    "scenario_title": "GTM form submission not tracked in GA4",
                    "status": "FAIL",
                    "evidence": [f"Form #{fi + 1} on {url} submitted but no GA4 event detected"],
                    "details": "Form submission did not trigger any GA4 collect hit in the observed window.",
                    "recommendation": "Configure a GTM tag to send a GA4 event on form submission with form context.",
                })
                continue

            first = new_events[0]
            event_name = first.get("eventName") or "unknown_event"
            params = first.get("parameters", {})
            has_form_context = any(k in params for k in ("ep.form_id", "ep.form_name", "ep.step", "ep.result"))

            # PASS = any GA4 event; WARN if missing context params
            status = "PASS"
            if not has_form_context:
                status = "WARN"
            scenarios.append({
                "scenario_id": "gtm_form_tracking",
                "scenario_title": "GTM form tracking via GA4",
                "status": status,
                "evidence": [f'Form #{fi + 1} submit on {url} triggered GA4 event "{event_name}" with params {params}'],
                "details": f'Form submit produced GA4 event "{event_name}"',
                "recommendation": (
                    "Add ep.form_id, ep.form_name, ep.step and ep.result to form submit events for richer reporting."
                    if status == "WARN"
                    else "Form submission is correctly tracked via GA4; verify mapping in GA4."
                ),
            })

        return scenarios
    
    async def _detect_adobe_analytics(self, url: str) -> Dict[str, Any]:
        """Detect Adobe Analytics implementation using the analytics_code.py logic"""
        self.audit_logger.info(f"Starting Adobe Analytics detection for {url}")
        
        # Ensure URL has protocol
        if not url.startswith(('http://', 'https://')):
            url = f"https://{url}"
            self.audit_logger.info(f"Added protocol to URL: {url}")
        
        # Track page load start time
        page_load_start = datetime.now()
        
        # Lists to store detection results
        ss_calls = []
        ss_call_timestamps = []
        websdk_calls: List[str] = []
        launch_scripts = []
        dtm_scripts = []
        all_requests = []
        rsids_found = set()
        pagenames_found = []
        beacon_seen_event: asyncio.Event = asyncio.Event()

        async def _wait_for_beacon(*, timeout_seconds: float, phase: str) -> bool:
            """Wait until an Adobe beacon/WebSDK call is observed."""
            if beacon_seen_event.is_set():
                return True
            try:
                await asyncio.wait_for(beacon_seen_event.wait(), timeout=timeout_seconds)
                self.audit_logger.info(f"Beacon detected during phase '{phase}'")
                return True
            except asyncio.TimeoutError:
                self.audit_logger.info(
                    f"No beacon detected within {timeout_seconds:.1f}s during phase '{phase}'"
                )
                return False
        
        # Capture ALL network requests and responses
        async def handle_request(request):
            url_str = request.url
            resource_type = request.resource_type
            all_requests.append({'url': url_str, 'type': resource_type})

            def _extract_pagename_from_querystring(payload: str) -> List[str]:
                """Best-effort parse for PageName-like fields from querystring payloads."""
                if not payload or not isinstance(payload, str):
                    return []
                try:
                    parsed = parse_qs(payload, keep_blank_values=False)
                except Exception:
                    return []

                candidates: List[str] = []
                for key in ("pageName", "gn"):
                    values = parsed.get(key, [])
                    for v in values:
                        if isinstance(v, str) and v.strip():
                            candidates.append(v.strip())
                return candidates

            def _extract_pagename_from_websdk_json(payload: str) -> List[str]:
                """Best-effort parse for WebSDK xdm.web.webPageDetails.name."""
                if not payload or not isinstance(payload, str):
                    return []
                payload_str = payload.strip()
                if not payload_str:
                    return []
                # Avoid expensive parsing for clearly non-JSON payloads
                if not (payload_str.startswith("{") or payload_str.startswith("[")):
                    return []
                try:
                    data = json.loads(payload_str)
                except Exception:
                    return []

                def _get_nested_name(obj: Any) -> Optional[str]:
                    if not isinstance(obj, dict):
                        return None
                    xdm = obj.get("xdm")
                    if not isinstance(xdm, dict):
                        return None
                    web = xdm.get("web")
                    if not isinstance(web, dict):
                        return None
                    details = web.get("webPageDetails")
                    if not isinstance(details, dict):
                        return None
                    name = details.get("name")
                    if isinstance(name, str) and name.strip():
                        return name.strip()
                    return None

                found: List[str] = []
                if isinstance(data, dict):
                    name = _get_nested_name(data)
                    if name:
                        found.append(name)
                elif isinstance(data, list):
                    for item in data:
                        name = _get_nested_name(item)
                        if name:
                            found.append(name)
                return found
            
            # Log Adobe Analytics related requests
            if '/b/ss/' in url_str:
                self.audit_logger.info(f"Adobe Analytics beacon detected: {url_str[:100]}...")
            elif 'launch-' in url_str and '.js' in url_str:
                self.audit_logger.info(f"Adobe Launch script detected: {url_str}")
            elif 'satelliteLib-' in url_str and '.js' in url_str:
                self.audit_logger.info(f"Adobe DTM script detected: {url_str}")
            
            # Check for /b/ss/ API calls (Adobe Analytics beacon ONLY)
            if '/b/ss/' in url_str:
                timestamp = datetime.now()
                ss_calls.append(url_str)
                ss_call_timestamps.append((url_str, timestamp))
                beacon_seen_event.set()
                
                # Extract RSID from URL path
                try:
                    match = re.search(r'/b/ss/([^/]+)/', url_str)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
                except Exception as e:
                    # Silently continue if regex extraction fails
                    pass
                
                # Extract pageName from query parameters
                try:
                    if 'pageName=' in url_str:
                        pagename_match = re.search(r'pageName=([^&]+)', url_str)
                        if pagename_match:
                            pagename = pagename_match.group(1)
                            pagenames_found.append(pagename)
                    elif 'gn=' in url_str:
                        gn_match = re.search(r'gn=([^&]+)', url_str)
                        if gn_match:
                            pagename = gn_match.group(1)
                            pagenames_found.append(pagename)

                    # Also attempt to extract from POST body (common when requests are POST-only)
                    if request.method and request.method.upper() == "POST":
                        post_data = request.post_data
                        if post_data:
                            pagenames_found.extend(_extract_pagename_from_querystring(post_data))
                except Exception as e:
                    # Silently continue if regex extraction fails
                    pass

            # WebSDK / Edge Network calls (common for Adobe Experience Platform Web SDK)
            # Examples: edge.adobedc.net/ee/, /collect, /interact
            is_websdk_call = (
                ("edge.adobedc.net" in url_str)
                or ("/ee/" in url_str)
                or ("/collect" in url_str)
                or ("/interact" in url_str)
            )
            if is_websdk_call:
                websdk_calls.append(url_str)
                beacon_seen_event.set()
                try:
                    if request.method and request.method.upper() == "POST":
                        post_data = request.post_data
                        if post_data:
                            pagenames_found.extend(_extract_pagename_from_websdk_json(post_data))
                except Exception:
                    pass
            
            # Check for Adobe Launch Container
            if re.search(r'launch-[a-zA-Z0-9]+\.min\.js', url_str):
                launch_scripts.append(url_str)
            
            # Check for DTM (Dynamic Tag Management)
            if re.search(r'satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js', url_str):
                dtm_scripts.append(url_str)

            # GA4 via GTM - capture all GA4 collect hits (regional hosts, /g/collect and /mp/collect)
            try:
                parsed = urlparse(url_str)
                if self._is_ga4_collect(parsed.hostname or "", parsed.path):
                    qs = parse_qs(parsed.query)

                    # Measurement Protocol (/mp/collect) often sends params in POST body
                    try:
                        if parsed.path == "/mp/collect" and request.method and request.method.upper() == "POST":
                            post_data = request.post_data or ""
                            if post_data:
                                # Merge POST body params (x-www-form-urlencoded) over query params
                                qs_post = parse_qs(post_data)
                                qs.update(qs_post)
                    except Exception:
                        pass

                    def _first(key: str, default: str = "") -> str:
                        return qs.get(key, [default])[0]

                    event_name = _first("en", "unknown_event")
                    measurement_id = _first("tid", "unknown")
                    page_url = _first("dl", url)
                    protocol_version = _first("v", "")

                    params: Dict[str, str] = {}
                    for k, v in qs.items():
                        if k.startswith("ep.") and v:
                            params[k] = v[0]

                    self.ga4_hits.append({
                        "eventName": event_name,
                        "measurementId": measurement_id,
                        "pageUrl": page_url,
                        "parameters": params,
                        "timestamp": datetime.utcnow().isoformat().replace("+00:00", "Z"),
                        "v": protocol_version,
                        "count": 1,
                    })
            except Exception:
                # GA4 parsing is best-effort; ignore failures
                pass
        
        async def handle_response(response):
            """
            Handle response events from the page.
            
            TODO: Implement response handling logic if needed for future enhancements.
            Currently a placeholder for potential response monitoring functionality.
            """
            pass
        
        self.page.on("request", handle_request)
        self.page.on("response", handle_response)
        
        try:
            # Check for cancellation before navigation
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled before page navigation")
                return self._create_cancelled_result(url)
            
            # Navigate to the page
            self.audit_logger.info(f"Navigating to page: {url}")
            await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            self.audit_logger.info("Page navigation completed successfully")
            
            # Check for cancellation after navigation
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after page navigation")
                return self._create_cancelled_result(url)
            
            # Wait for network to settle
            try:
                await self.page.wait_for_load_state("networkidle", timeout=15000)
            except Exception as e:
                # Network may not settle within timeout, continue anyway
                self.audit_logger.debug(f"Network did not settle within timeout: {e}")
                pass

            # Wait a bit for early beacons (some sites fire on initial load)
            await _wait_for_beacon(timeout_seconds=8.0, phase="post-navigation")
            
            # Check for cancellation after network settles
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after network settled")
                return self._create_cancelled_result(url)
            
            # Small delay for late-loading tags/CMP rendering
            await asyncio.sleep(2)
            
            # Check for cancellation after sleep
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after sleep")
                return self._create_cancelled_result(url)
            
            # Try to accept cookies silently
            self.audit_logger.info("Handling cookie consent...")
            try:
                cookie_selectors = [
                    'button:has-text("Accept")',
                    'button:has-text("accept")',
                    'button:has-text("Agree")',
                    'button:has-text("I agree")',
                    'button:has-text("Allow")',
                    '[id*="accept"]',
                    '[class*="accept"]',
                    '.cookie-accept',
                    '#cookie-accept'
                ]
                
                for selector in cookie_selectors:
                    try:
                        button = self.page.locator(selector).first
                        if await button.is_visible(timeout=1000):
                            await button.click()
                            await asyncio.sleep(2)
                            break
                    except Exception as e:
                        # Continue trying other selectors if this one fails
                        continue
            except Exception as e:
                # Silently continue if cookie consent handling fails
                self.audit_logger.debug(f"Error handling cookie consent: {e}")
                pass
            
            # Simulate user interactions
            self.audit_logger.info("Simulating user interactions...")
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 3)")
            await asyncio.sleep(2)
            
            # Check for cancellation after first scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(2)
            
            # Check for cancellation after second scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(2)
            
            # Check for cancellation after third scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            try:
                await self.page.mouse.move(100, 100)
                await self.page.mouse.move(500, 500)
            except Exception as e:
                # Mouse movement is optional, continue if it fails
                self.audit_logger.debug(f"Error moving mouse: {e}")
                pass
            
            # Wait for beacons after interactions (click/scroll-triggered beacons)
            await _wait_for_beacon(timeout_seconds=12.0, phase="post-interactions")
            
            # Check JavaScript window object for Adobe Analytics
            self.audit_logger.info("Checking JavaScript objects...")
            js_check = await self.page.evaluate("""
                () => {
                    return {
                        hasS: typeof window.s !== 'undefined',
                        hasSatellite: typeof window._satellite !== 'undefined',
                        hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                        sVersion: window.s && window.s.version ? window.s.version : null,
                        satelliteVersion: window._satellite && window._satellite.buildInfo ? window._satellite.buildInfo.buildDate : null
                    }
                }
            """)
            
            # Search through all requests for beacon patterns
            for req in all_requests:
                req_url = req['url']
                if '/b/ss/' in req_url and req_url not in ss_calls:
                    ss_calls.append(req_url)
            
            # Determine results
            has_adobe = (
                len(ss_calls) > 0
                or len(websdk_calls) > 0
                or js_check['hasS']
                or js_check['hasAppMeasurement']
            )
            has_container = len(launch_scripts) > 0 or js_check['hasSatellite']
            has_dtm = len(dtm_scripts) > 0
            
            # Analyze multiple server calls
            server_call_analysis = self._analyze_multiple_server_calls(ss_call_timestamps, page_load_start)
            
            self.audit_logger.info("Detection Results:")
            self.audit_logger.info(f"  - Adobe Analytics beacons (/b/ss/): {len(ss_calls)} found")
            self.audit_logger.info(f"  - Adobe WebSDK calls (Edge): {len(websdk_calls)} found")
            self.audit_logger.info(f"  - Adobe Analytics JS objects: s={js_check['hasS']}, AppMeasurement={js_check['hasAppMeasurement']}")
            self.audit_logger.info(f"  - Adobe Launch scripts: {len(launch_scripts)} found")
            self.audit_logger.info(f"  - Adobe DTM scripts: {len(dtm_scripts)} found")
            self.audit_logger.info(f"  - RSIDs found: {len(rsids_found)} - {list(rsids_found)}")
            # Deduplicate pagenames for logging (after all beacons collected)
            unique_pagenames_log = list(dict.fromkeys(pagenames_found))  # Preserves order, removes duplicates
            if len(unique_pagenames_log) < len(pagenames_found):
                self.audit_logger.info(f"  - PageNames found: {len(unique_pagenames_log)} unique (from {len(pagenames_found)} total beacons) - {unique_pagenames_log}")
            else:
                self.audit_logger.info(f"  - PageNames found: {len(pagenames_found)} - {pagenames_found}")
            self.audit_logger.info(f"  - Total network requests: {len(all_requests)}")
            
            # Log sample of network requests for debugging
            if all_requests:
                self.audit_logger.info("Sample network requests:")
                for i, req in enumerate(all_requests[:10]):  # Show first 10 requests
                    self.audit_logger.info(f"  {i+1}. {req['type']}: {req['url'][:80]}...")
                if len(all_requests) > 10:
                    self.audit_logger.info(f"  ... and {len(all_requests) - 10} more requests")
            
            return {
                "adobe_analytics_beacons": (len(ss_calls) > 0) or (len(websdk_calls) > 0),
                "adobe_analytics_js": js_check['hasS'] or js_check['hasAppMeasurement'],
                "adobe_launch": has_container,
                "adobe_dtm": has_dtm,
                "beacon_urls": ss_calls + websdk_calls,
                "ss_beacon_urls": ss_calls,
                "websdk_urls": websdk_calls,
                "js_objects": js_check,
                "launch_scripts": launch_scripts,
                "dtm_scripts": dtm_scripts,
                "rsids_found": list(rsids_found),
                "pagenames_found": pagenames_found,
                "multiple_server_call_analysis": server_call_analysis,
                "total_requests": len(all_requests)
            }
            
        except Exception as e:
            self.audit_logger.error(f"Error during Adobe Analytics detection: {str(e)}")
            return {
                "adobe_analytics_beacons": False,
                "adobe_analytics_js": False,
                "adobe_launch": False,
                "adobe_dtm": False,
                "beacon_urls": [],
                "ss_beacon_urls": [],
                "websdk_urls": [],
                "js_objects": {},
                "launch_scripts": [],
                "dtm_scripts": [],
                "rsids_found": [],
                "pagenames_found": [],
                "multiple_server_call_analysis": None,
                "total_requests": 0
            }
    
    def _analyze_multiple_server_calls(self, ss_call_timestamps: List[Tuple[str, datetime]], page_load_start: datetime) -> Dict[str, Any]:
        """Analyze multiple server call patterns to detect misconfiguration"""
        if len(ss_call_timestamps) <= 1:
            return {
                'has_issue': False,
                'severity': 'NONE',
                'message': 'Single beacon detected - optimal configuration'
            }
        
        analysis = {
            'has_issue': True,
            'total_beacons': len(ss_call_timestamps),
            'beacon_details': [],
            'severity': 'WARNING',
            'recommendations': []
        }
        
        # Calculate time differences
        for i, (url, timestamp) in enumerate(ss_call_timestamps):
            time_since_load = (timestamp - page_load_start).total_seconds()
            
            if i > 0:
                prev_timestamp = ss_call_timestamps[i-1][1]
                time_since_prev = (timestamp - prev_timestamp).total_seconds()
            else:
                time_since_prev = 0
            
            analysis['beacon_details'].append({
                'beacon_number': i + 1,
                'time_since_load': round(time_since_load, 2),
                'time_since_previous': round(time_since_prev, 2) if i > 0 else 0,
                'url_snippet': url[:100] + '...' if len(url) > 100 else url
            })
        
        # Determine severity and root cause
        early_beacons = [b for b in analysis['beacon_details'] if b['time_since_load'] <= 3.0]
        
        if len(early_beacons) > 1:
            analysis['severity'] = 'CRITICAL'
            analysis['root_cause'] = 'Multiple s.t() calls on page load'
            analysis['recommendations'] = [
                'CRITICAL ISSUE: Multiple page view beacons firing on initial load',
                'Root Cause: s.t() is being called multiple times in your implementation',
                'Check for:',
                '  1. Duplicate Adobe Launch rules (multiple "Page Load" rules)',
                '  2. s.t() called in both custom code AND Launch rule',
                '  3. Multiple script tags loading AppMeasurement',
                '  4. SPA (Single Page App) not properly handling route changes',
                'Action: Review Adobe Launch rules and remove duplicate s.t() calls'
            ]
        else:
            # Some beacons are from interactions
            interaction_beacons = len(analysis['beacon_details']) - len(early_beacons)
            analysis['severity'] = 'WARNING'
            analysis['root_cause'] = 'Mix of page load and interaction tracking'
            analysis['recommendations'] = [
                f'Found {len(early_beacons)} page load beacon(s) and {interaction_beacons} interaction beacon(s)',
                'This may be normal if tracking user interactions (clicks, scrolls, etc.)',
                'Verify that additional beacons are intentional:',
                '  1. Link tracking (s.tl()) should be used for clicks, not s.t()',
                '  2. Event tracking should use s.tl() with link type',
                '  3. Confirm each beacon serves a specific tracking purpose',
                'If unexpected, review event handlers and interaction tracking rules'
            ]
        
        return analysis
    
    def _map_scenario_to_prd_category(self, scenario_id: str, scenario_title: str) -> str:
        """
        Map scenario to PRD category for weighted scoring
        
        Categories:
        - Tag Presence Audit (1.5×): Core library presence checks
        - Library Validation (1.4×): Version and configuration validation
        - Interaction Tracking Audit (1.2×): Button/CTA click tracking
        - Form & Engagement Tracking Audit (1.2×): Form and scroll tracking
        - Error Detection (1.3×): 404 and error page tracking
        - Tracking Stability Audit (1.1×): JS errors and beacon failures (empty for now)
        - Tag Firing Behavior (1.3×): Duplicate events and multiple report suites
        """
        id_lower = scenario_id.lower()
        title_lower = scenario_title.lower()
        
        # Tag Presence Audit (1.5×)
        if id_lower in ['adobe_analytics_beacons', 'adobe_analytics_js', 'adobe_launch', 'gtm_tag_presence']:
            return 'Tag Presence Audit'

        # GTM / GA4 mappings
        if id_lower == 'ga4_page_view_coverage' or id_lower == 'gtm_library_validation':
            return 'Library Validation'
        if id_lower == 'ga4_duplicate_events':
            return 'Tag Firing Behavior'
        if id_lower == 'ga4_business_events_presence':
            return 'Interaction Tracking Audit'
        if id_lower == 'ga4_events_without_parameters':
            return 'Tracking Stability Audit'
        if id_lower == 'ga4_multiple_properties':
            return 'Library Validation'
        if id_lower == 'gtm_error_detection':
            return 'Error Detection'
        if id_lower.startswith('gtm_cta_') or id_lower == 'gtm_cta_tracking':
            return 'Interaction Tracking Audit'
        if id_lower.startswith('gtm_form_') or id_lower == 'gtm_form_tracking':
            return 'Form & Engagement Tracking Audit'
        
        # Library Validation (1.4×)
        if id_lower in ['adobe_dtm', 'rsid_detection', 'pagename_detection']:
            return 'Library Validation'
        
        # Interaction Tracking Audit (1.2×)
        if id_lower == 'button_click_tracking':
            return 'Interaction Tracking Audit'
        
        # Form & Engagement Tracking Audit (1.2×)
        if id_lower.startswith('form_tracking_') or id_lower == 'scroll_depth_tracking':
            return 'Form & Engagement Tracking Audit'
        
        # Error Detection (1.3×)
        if id_lower == '404_tracking' or id_lower == 'page404_error_tagging' or '404' in title_lower or 'error page' in title_lower:
            return 'Error Detection'
        
        # Tracking Stability Audit (1.1×) - Empty for now, but in scoring
        # No scenarios map here yet
        
        # Tag Firing Behavior (1.3×)
        if id_lower in ['multiple_server_calls', 'multiple_report_suite']:
            return 'Tag Firing Behavior'
        
        # Default fallback
        return 'Tag Presence Audit'
    
    def _calculate_weighted_score(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculate weighted health score based on PRD categories
        
        Formula: Σ(Category Score × Weight) / Σ(Weight) × 100
        
        Status Points:
        - PASS = 1.0 (100% credit)
        - WARN = 0.5 (50% credit)
        - INFO = 0.0 (Neutral, doesn't affect score)
        - FAIL = 0.0 (0% credit)
        
        Returns:
            Dict with health_score, category_scores, and total_weight
        """
        # Category weights from PRD
        CATEGORY_WEIGHTS = {
            'Tag Presence Audit': 1.5,
            'Library Validation': 1.4,
            'Interaction Tracking Audit': 1.2,
            'Form & Engagement Tracking Audit': 1.2,
            'Error Detection': 1.3,
            'Tracking Stability Audit': 1.1,
            'Tag Firing Behavior': 1.3
        }
        
        # Status to points mapping
        STATUS_POINTS = {
            'PASS': 1.0,   # 100% credit
            'WARN': 0.5,   # 50% credit
            'INFO': 0.0,   # 0% credit (neutral)
            'FAIL': 0.0    # 0% credit
        }
        
        # Group scenarios by category
        category_scenarios = {}
        for scenario in scenario_results:
            category = self._map_scenario_to_prd_category(
                scenario.get('scenario_id', ''),
                scenario.get('scenario_title', '')
            )
            if category not in category_scenarios:
                category_scenarios[category] = []
            category_scenarios[category].append(scenario)
        
        # Calculate category scores
        category_scores = {}
        total_weight = 0
        weighted_sum = 0.0
        
        for category, scenarios in category_scenarios.items():
            if category not in CATEGORY_WEIGHTS:
                continue  # Skip unknown categories
            
            weight = CATEGORY_WEIGHTS[category]
            total_weight += weight
            
            # Calculate average score for this category
            category_points = 0.0
            total_scenarios = len(scenarios)
            
            for scenario in scenarios:
                status = scenario.get('status', 'FAIL')
                points = STATUS_POINTS.get(status, 0.0)
                category_points += points
            
            # Average score for category (0.0 to 1.0)
            category_score = category_points / total_scenarios if total_scenarios > 0 else 0.0
            
            # Count statuses
            passed = sum(1 for s in scenarios if s.get('status') == 'PASS')
            warned = sum(1 for s in scenarios if s.get('status') == 'WARN')
            failed = sum(1 for s in scenarios if s.get('status') == 'FAIL')
            info = sum(1 for s in scenarios if s.get('status') == 'INFO')
            
            category_scores[category] = {
                'score': category_score,
                'score_percentage': round(category_score * 100, 2),
                'total': total_scenarios,
                'passed': passed,
                'warned': warned,
                'failed': failed,
                'info': info,
                'weight': weight
            }
            
            # Add to weighted sum
            weighted_sum += category_score * weight
        
        # Calculate overall score
        overall_score = (weighted_sum / total_weight * 100) if total_weight > 0 else 0
        
        return {
            'health_score': int(round(overall_score)),
            'category_scores': category_scores,
            'total_weight': total_weight,
            'weighted_sum': weighted_sum
        }

    def _generate_ga4_scenarios(self, ga4_events: List[Dict[str, Any]], current_url: str) -> List[Dict[str, Any]]:
        """
        Generate GA4 / GTM scenarios from captured GA4 hits for the current page.
        """
        scenarios: List[Dict[str, Any]] = []

        def _normalize(u: str) -> str:
            try:
                parsed = urlparse(u)
                host = (parsed.hostname or "").lower().lstrip("www.")
                path = parsed.path or "/"
                if path != "/" and path.endswith("/"):
                    path = path[:-1]
                return f"{host}{path}"
            except Exception:
                return u.strip().lower().lstrip("www/")

        normalized_current = _normalize(current_url)

        events_for_page: List[Dict[str, Any]] = []
        measurement_ids: set[str] = set()

        for e in ga4_events:
            mid = e.get("measurementId")
            if mid and mid != "unknown":
                measurement_ids.add(mid)

            page_url = e.get("pageUrl") or current_url
            if _normalize(page_url) == normalized_current:
                events_for_page.append(e)

        # page_view coverage
        has_page_view = any(ev.get("eventName") == "page_view" for ev in events_for_page)
        scenarios.append({
            "scenario_id": "ga4_page_view_coverage",
            "scenario_title": "GA4 page_view coverage",
            "status": "PASS" if has_page_view else "FAIL",
            "evidence": [] if has_page_view else [f"Missing GA4 page_view on {current_url}"],
            "details": "GA4 page_view detected on this page" if has_page_view else "GA4 page_view event is not detected on this page",
            "recommendation": (
                "Ensure GA4 page_view fires for this template via GTM triggers."
                if not has_page_view
                else "Keep GA4 page_view firing consistently on this page."
            ),
        })

        # duplicate events
        dup_evidence: List[str] = []
        counts: Dict[Tuple[str, str], int] = {}
        for e in events_for_page:
            key = (e.get("eventName", ""), e.get("measurementId", ""))
            counts[key] = counts.get(key, 0) + e.get("count", 1)
        for (name, mid), c in counts.items():
            if c > 1:
                dup_evidence.append(f'Duplicate GA4 event "{name}" ({mid}) on {current_url} - count={c}')
        if dup_evidence:
            scenarios.append({
                "scenario_id": "ga4_duplicate_events",
                "scenario_title": "Duplicate GA4 events via GTM",
                "status": "WARN",
                "evidence": dup_evidence,
                "details": "Some GA4 events are firing more than once per page load.",
                "recommendation": "Review GTM triggers for the reported events and ensure each event fires only once per page load unless intentional.",
            })

        # business events
        biz_hits = [e for e in events_for_page if e.get("eventName") in BUSINESS_EVENTS]
        scenarios.append({
            "scenario_id": "ga4_business_events_presence",
            "scenario_title": "Business events tracked via GA4 & GTM",
            "status": "PASS" if biz_hits else "FAIL",
            "evidence": [
                f'{e.get("eventName")} on {e.get("pageUrl")} params={json.dumps(e.get("parameters", {}))}'
                for e in biz_hits
            ][:10],
            "details": "Business events (e.g., purchase, add_to_cart, form_submit) detected on this page"
            if biz_hits
            else "No business events detected in GA4 on this page",
            "recommendation": (
                "Configure GTM to send key business events (e.g., add_to_cart, purchase, form_submit) to GA4 from this page."
                if not biz_hits
                else "Verify that all key conversion and engagement events for this page are mapped correctly to GA4."
            ),
        })

        # events without ep.* parameters
        bare_events = [
            e for e in events_for_page
            if e.get("eventName") != "page_view" and not e.get("parameters")
        ]
        if bare_events:
            scenarios.append({
                "scenario_id": "ga4_events_without_parameters",
                "scenario_title": "GA4 events missing custom parameters",
                "status": "WARN",
                "evidence": [
                    f'{e.get("eventName")} on {e.get("pageUrl")} (no ep.* parameters)'
                    for e in bare_events
                ][:10],
                "details": "Some GA4 events fire without custom event parameters (ep.*), limiting reporting detail.",
                "recommendation": "Add meaningful ep.* parameters (e.g., ep.value, ep.item_id, ep.form_id) to non-page_view events so GA4 reports have useful context.",
            })

        # multiple GA4 properties
        if len(measurement_ids) > 1:
            scenarios.append({
                "scenario_id": "ga4_multiple_properties",
                "scenario_title": "Multiple GA4 properties via GTM",
                "status": "WARN",
                "evidence": [f"Measurement IDs: {', '.join(sorted(measurement_ids))}"],
                "details": "Multiple distinct GA4 measurement IDs detected in GA4 traffic.",
                "recommendation": "Confirm that using multiple GA4 properties is intentional. If not, consolidate to a single property or scope each property to specific domains/environments.",
            })

        return scenarios
    
    def _generate_scenario_results(self, detection_results: Dict[str, Any], cta_results: Optional[Dict[str, Any]] = None, scroll_results: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Generate scenario results based on detection results"""
        scenarios = []
        
        # Adobe Analytics Beacons
        scenarios.append({
            "scenario_id": "adobe_analytics_beacons",
            "scenario_title": "Adobe Analytics Beacons Detection",
            "status": "PASS" if detection_results['adobe_analytics_beacons'] else "FAIL",
            "evidence": detection_results['beacon_urls'] if detection_results['adobe_analytics_beacons'] else [],
            "details": f"Found {len(detection_results['beacon_urls'])} Adobe Analytics beacons" if detection_results['adobe_analytics_beacons'] else "No Adobe Analytics beacons found",
            "recommendation": "Adobe Analytics beacons are properly configured" if detection_results['adobe_analytics_beacons'] else "Implement Adobe Analytics beacon tracking"
        })
        
        # Adobe Analytics JavaScript
        scenarios.append({
            "scenario_id": "adobe_analytics_js",
            "scenario_title": "Adobe Analytics JavaScript Objects",
            "status": "PASS" if detection_results['adobe_analytics_js'] else "FAIL",
            "evidence": [f"window.s: {detection_results['js_objects'].get('hasS', False)}", f"AppMeasurement: {detection_results['js_objects'].get('hasAppMeasurement', False)}"] if detection_results['adobe_analytics_js'] else [],
            "details": f"JavaScript objects detected: s={detection_results['js_objects'].get('hasS', False)}, AppMeasurement={detection_results['js_objects'].get('hasAppMeasurement', False)}" if detection_results['adobe_analytics_js'] else "No Adobe Analytics JavaScript objects found",
            "recommendation": "Adobe Analytics JavaScript is properly loaded" if detection_results['adobe_analytics_js'] else "Load Adobe Analytics JavaScript library"
        })
        
        # Adobe Launch Container
        scenarios.append({
            "scenario_id": "adobe_launch",
            "scenario_title": "Adobe Launch Container",
            "status": "PASS" if detection_results['adobe_launch'] else "FAIL",
            "evidence": detection_results['launch_scripts'] if detection_results['adobe_launch'] else [],
            "details": f"Found {len(detection_results['launch_scripts'])} Launch scripts" if detection_results['adobe_launch'] else "No Adobe Launch container found",
            "recommendation": "Adobe Launch container is properly configured" if detection_results['adobe_launch'] else "Implement Adobe Launch container"
        })
        
        # Adobe DTM (Legacy)
        scenarios.append({
            "scenario_id": "adobe_dtm",
            "scenario_title": "Adobe DTM (Legacy)",
            "status": "FAIL" if detection_results['adobe_dtm'] else "PASS",
            "evidence": detection_results['dtm_scripts'] if detection_results['adobe_dtm'] else [],
            "details": f"Found {len(detection_results['dtm_scripts'])} DTM scripts - DTM is deprecated" if detection_results['adobe_dtm'] else "No Adobe DTM detected - using modern implementation",
            "recommendation": "Migrate from Adobe DTM to Adobe Launch" if detection_results['adobe_dtm'] else "Adobe DTM not detected - good"
        })
        
        # Multiple Server Call Analysis
        if detection_results['multiple_server_call_analysis'] and detection_results['multiple_server_call_analysis']['has_issue']:
            scenarios.append({
                "scenario_id": "multiple_server_calls",
                "scenario_title": "Multiple Server Call Analysis",
                "status": "FAIL" if detection_results['multiple_server_call_analysis']['severity'] == 'CRITICAL' else "WARN",
                "evidence": [f"Total beacons: {detection_results['multiple_server_call_analysis']['total_beacons']}"],
                "details": f"Root cause: {detection_results['multiple_server_call_analysis']['root_cause']}",
                "recommendation": "; ".join(detection_results['multiple_server_call_analysis']['recommendations'][:2])
            })
        else:
            scenarios.append({
                "scenario_id": "multiple_server_calls",
                "scenario_title": "Multiple Server Call Analysis",
                "status": "PASS",
                "evidence": ["Single beacon detected - optimal configuration"],
                "details": "No multiple server call issues detected",
                "recommendation": "Adobe Analytics beacon configuration is optimal"
            })
        
        # RSID Detection
        scenarios.append({
            "scenario_id": "rsid_detection",
            "scenario_title": "RSID Detection and Validation",
            "status": "PASS" if len(detection_results['rsids_found']) > 0 else "FAIL",
            "evidence": detection_results['rsids_found'],
            "details": f"Found {len(detection_results['rsids_found'])} RSID(s): {', '.join(detection_results['rsids_found'])}" if detection_results['rsids_found'] else "No RSID found in beacons",
            "recommendation": "RSID is properly configured" if detection_results['rsids_found'] else "Add RSID to Adobe Analytics configuration"
        })

        # Multiple Report Suite (MRS) Detection - explicit per-URL scenario
        try:
            rsids = detection_results.get('rsids_found', []) or []
            mrs_status = "FAIL" if len(rsids) > 1 else "PASS"
            mrs_details = (
                f"Multiple report suites detected on the same page: {', '.join(rsids)}"
                if len(rsids) > 1
                else "Single (or no) report suite detected"
            )
            # normalize url: ensure https, strip fragments/query
            normalized_url = page_url or ""
            if normalized_url and not normalized_url.startswith(("http://", "https://")):
                normalized_url = f"https://{normalized_url}"
            mrs_evidence = [
                f"RSIDs: {', '.join(rsids) if rsids else 'none'}",
                f"__METADATA_SOURCE_URL__:{normalized_url}__"
            ]

            scenarios.append({
                "scenario_id": "multiple_report_suite",
                "scenario_title": "Multiple Report Suite",
                "status": mrs_status,
                "evidence": mrs_evidence,
                "details": mrs_details,
                "recommendation": "Ensure only one report suite is active per page" if mrs_status == "FAIL" else "No action required",
                "source_url": normalized_url
            })
        except Exception:
            # Do not block audit if MRS scenario creation fails
            pass
        
        # PageName Detection
        # Deduplicate pagenames AFTER all beacons have been analyzed
        # This happens at scenario creation time, not during beacon collection
        all_pagenames = detection_results['pagenames_found']  # Contains all pagenames from all beacons
        
        # Deduplicate while preserving order (first occurrence kept)
        unique_pagenames = []
        seen_pagenames = set()
        for pagename in all_pagenames:
            # Normalize pagename for comparison (strip whitespace, handle URL encoding)
            normalized = pagename.strip() if pagename else ""
            if normalized and normalized not in seen_pagenames:
                unique_pagenames.append(normalized)
                seen_pagenames.add(normalized)
        
        # Calculate counts
        unique_count = len(unique_pagenames)
        total_count = len(all_pagenames)
        
        # Build details string showing unique count and names
        if unique_pagenames:
            details_text = f"Found {unique_count} unique PageName(s)"
            if total_count > unique_count:
                details_text += f" (from {total_count} total beacon(s))"
            details_text += f": {', '.join(unique_pagenames)}"
        else:
            details_text = "No PageName found in beacons"
        
        scenarios.append({
            "scenario_id": "pagename_detection",
            "scenario_title": "PageName Detection and Validation",
            "status": "PASS" if unique_count > 0 else "FAIL",
            "evidence": all_pagenames,  # Keep all pagenames in evidence for debugging
            "details": details_text,  # Display only unique pagenames
            "recommendation": "PageName is properly configured" if unique_count > 0 else "Add PageName to Adobe Analytics configuration"
        })
        
        # Button Click Tracking (CTA Analysis)
        if cta_results:
            # Create a summary scenario for Button Click Tracking
            success_rate = (cta_results['successful_interactions'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0
            scenarios.append({
                "scenario_id": "button_click_tracking",
                "scenario_title": "Button Click Tracking",
                "status": "PASS" if success_rate >= 70 else "WARN" if success_rate >= 40 else "FAIL",
                "evidence": [
                    f"Total interactions: {cta_results['total_interactions']}",
                    f"Successful interactions: {cta_results['successful_interactions']}",
                    f"Success rate: {success_rate:.1f}%",
                    f"Link tracking calls: {cta_results['tracking_calls_with_link_params']}"
                ],
                "details": f"Button click tracking analysis completed with {success_rate:.1f}% success rate",
                "recommendation": "Button click tracking is working properly" if success_rate >= 70 else "Implement button click tracking properly"
            })
        else:
            scenarios.append({
                "scenario_id": "button_click_tracking",
                "scenario_title": "Button Click Tracking",
                "status": "WARN",
                "evidence": ["CTA tracking analysis returned no results (engine did not run or failed silently)"],
                "details": "CTA tracking analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate link/click tracking manually for this page."
            })
        
        # Scroll Depth Tracking
        if scroll_results:
            scroll_result = scroll_results.get('result')
            scroll_events = scroll_results.get('scroll_events_count', 0)
            aa_scroll = scroll_results.get('adobe_analytics_scroll_count', 0)
            websdk_scroll = scroll_results.get('websdk_scroll_count', 0)

            status = "PASS" if scroll_result == 'PASS' else "FAIL"

            if status == "PASS":
                details = "Scroll depth analysis completed"
            else:
                # Provide a descriptive failure reason using the captured metrics
                details = (
                    "Scroll depth analysis failed: no scroll-depth tracking beacons were detected "
                    "after automated scrolling. "
                    f"Scroll events captured={scroll_events}, "
                    f"Adobe Analytics scroll calls={aa_scroll}, "
                    f"Web SDK scroll calls={websdk_scroll}."
                )

            scenarios.append({
                "scenario_id": "scroll_depth_tracking",
                "scenario_title": "Scroll Depth Tracking",
                "status": status,
                "evidence": [
                    f"Scroll events: {scroll_events}",
                    f"Adobe Analytics: {aa_scroll}",
                    f"WebSDK: {websdk_scroll}",
                ],
                "details": details,
                "recommendation": "Scroll tracking is working properly" if status == "PASS" else "Implement or fix scroll depth tracking"
            })
        else:
            scenarios.append({
                "scenario_id": "scroll_depth_tracking",
                "scenario_title": "Scroll Depth Tracking",
                "status": "WARN",
                "evidence": ["Scroll depth analysis returned no results (engine did not run or failed silently)"],
                "details": "Scroll depth analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate scroll tracking manually for this page."
            })
        
        return scenarios
    
    def _generate_evidence_summary(self, detection_results: Dict[str, Any], url: str) -> Dict[str, Any]:
        """Generate evidence summary"""
        return {
            "total_pages_scanned": 1,
            "scanning_time": "30s",
            "total_issues_found": len([s for s in self._generate_scenario_results(detection_results) if s['status'] == 'FAIL']),
            "tags_detected": len(detection_results['beacon_urls']),
            "active_tags": len(detection_results['beacon_urls']),
            "failed_tags": 0,
            "coverage_rate": 100 if detection_results['adobe_analytics_beacons'] else 0,
            "last_audit": datetime.now().strftime("%b %d, %Y"),
            "data_quality": 100 if detection_results['adobe_analytics_beacons'] else 0,
            "tag_load_speed": 2.0,
            "error_rate": 0,
            "total_events_tracked": len(detection_results['beacon_urls']) * 100,
            "missing_parameters": 0,
            "analytics_tool": "Adobe Analytics",
            "tracking_id": detection_results['rsids_found'][0] if detection_results['rsids_found'] else "N/A",
            "data_layer_configured": detection_results['adobe_launch'],
            "custom_events": len(detection_results['beacon_urls']) - 1 if len(detection_results['beacon_urls']) > 1 else 0,
            "tag_manager": "Adobe Launch" if detection_results['adobe_launch'] else "Adobe DTM" if detection_results['adobe_dtm'] else "Direct Implementation"
        }
    
    def _generate_recommendations(self, detection_results: Dict[str, Any], health_score: int) -> List[str]:
        """Generate recommendations based on detection results"""
        recommendations = []
        
        if not detection_results['adobe_analytics_beacons']:
            recommendations.append("Implement Adobe Analytics beacon tracking")
        
        if not detection_results['adobe_analytics_js']:
            recommendations.append("Load Adobe Analytics JavaScript library")
        
        if not detection_results['adobe_launch'] and not detection_results['adobe_dtm']:
            recommendations.append("Consider implementing Adobe Launch for better tag management")
        
        if detection_results['adobe_dtm']:
            recommendations.append("Migrate from Adobe DTM to Adobe Launch (DTM is deprecated)")
        
        if detection_results['multiple_server_call_analysis'] and detection_results['multiple_server_call_analysis']['has_issue']:
            recommendations.extend(detection_results['multiple_server_call_analysis']['recommendations'][:3])
        
        if not detection_results['rsids_found']:
            recommendations.append("Add RSID to Adobe Analytics configuration")
        
        if not detection_results['pagenames_found']:
            recommendations.append("Add PageName to Adobe Analytics configuration")
        
        if health_score < 80:
            recommendations.append("Overall Adobe Analytics implementation needs improvement")
        
        return recommendations
    
    def _generate_cta_recommendations(self, cta_results: Dict[str, Any]) -> List[str]:
        """Generate CTA-specific recommendations"""
        recommendations = []
        
        # Check if any button click tracking scenarios have failures or warnings
        if cta_results.get('cta_scenarios'):
            has_failures = any(
                scenario.get('status') in ['FAIL', 'WARN'] 
                for scenario in cta_results['cta_scenarios']
            )
            
            if has_failures:
                recommendations.append("Implement button click tracking properly")
        
        return recommendations
    
    def _generate_technical_details(self, detection_results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate technical details"""
        return {
            "adobe_analytics_detection": {
                "beacons_found": len(detection_results['beacon_urls']),
                "js_objects_detected": detection_results['js_objects'],
                "launch_container": detection_results['adobe_launch'],
                "dtm_container": detection_results['adobe_dtm']
            },
            "beacon_analysis": {
                "total_beacons": len(detection_results['beacon_urls']),
                "rsids": detection_results['rsids_found'],
                "pagenames": detection_results['pagenames_found']
            },
            "multiple_server_call_analysis": detection_results['multiple_server_call_analysis'],
            "recommendations": self._generate_recommendations(detection_results, 0)
        }
    
    async def _run_cta_tracking_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run CTA tracking analysis using the CTA tracking engine"""
        try:
            self.audit_logger.info("Starting CTA tracking analysis...")
            
            # Import CTA tracking engine
            from .cta_tracking_engine import run_cta_tracking_analysis
            
            # Run CTA tracking analysis
            cta_results = await run_cta_tracking_analysis(url, self.audit_logger, self.audit_session_id)
            
            self.audit_logger.info(f"CTA tracking analysis completed: {cta_results['successful_interactions']} successful interactions")
            
            return cta_results
            
        except Exception as e:
            self.audit_logger.error(f"CTA tracking analysis failed: {str(e)}")
            logger.error(f"CTA tracking analysis failed: {str(e)}")
            return None
    
    async def _run_form_tracking_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run form tracking analysis using the form tracking engine"""
        try:
            self.audit_logger.info("Starting form tracking analysis...")
            
            # Import form tracking engine
            from .form_tracking_engine import run_form_tracking_analysis
            
            # Ensure URL has protocol
            if not url.startswith(('http://', 'https://')):
                url = f"https://{url}"
            
            # Navigate page to URL if not already there
            current_url = self.page.url
            # Normalize URLs for comparison
            normalized_current = current_url.replace('https://', '').replace('http://', '').rstrip('/')
            normalized_target = url.replace('https://', '').replace('http://', '').rstrip('/')
            
            if normalized_current != normalized_target and not normalized_current.startswith(normalized_target):
                self.audit_logger.info(f"Navigating to URL: {url}")
                await self.page.goto(url, wait_until="load", timeout=60000)
                # Wait for page to be fully loaded
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=10000)
                except Exception as e:
                    # Network may not settle within timeout, continue anyway
                    self.audit_logger.debug(f"Network did not settle within timeout: {e}")
                    pass
                await asyncio.sleep(2)
            else:
                self.audit_logger.info(f"Page already at target URL: {current_url}")
                # Small delay to ensure page is fully settled
                await asyncio.sleep(1)
            
            # Run form tracking analysis using existing page
            form_results = await run_form_tracking_analysis(url, self.page, self.audit_logger)
            
            self.audit_logger.info(f"Form tracking analysis completed: {form_results['passed_scenarios']}/{form_results['total_scenarios']} scenarios passed")
            
            return form_results
            
        except Exception as e:
            self.audit_logger.error(f"Form tracking analysis failed: {str(e)}")
            logger.error(f"Form tracking analysis failed: {str(e)}")
            return None

    async def _run_scroll_depth_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run scroll depth analysis using the scroll depth analyzer on the existing page"""
        try:
            self.audit_logger.info("Starting scroll depth analysis...")
            from .scroll_depth_analyzer import run_scroll_depth_analysis

            # Ensure URL has protocol
            if not url.startswith(('http://', 'https://')):
                url = f"https://{url}"

            # Navigate page to URL if not already there (aligns with analyzer expectations)
            try:
                current_url = self.page.url
            except Exception:
                current_url = ''
            normalized_current = current_url.replace('https://', '').replace('http://', '').rstrip('/')
            normalized_target = url.replace('https://', '').replace('http://', '').rstrip('/')
            if normalized_current != normalized_target and not normalized_current.startswith(normalized_target):
                self.audit_logger.info(f"Navigating to URL for scroll analysis: {url}")
                await self.page.goto(url, wait_until="load", timeout=60000)
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                await asyncio.sleep(2)

            results = await run_scroll_depth_analysis(self.page, url, self.audit_logger)
            self.audit_logger.info(
                f"Scroll depth analysis completed: result={results.get('result')} events={results.get('scroll_events_count', 0)}"
            )
            return results
        except Exception as e:
            self.audit_logger.error(f"Scroll depth analysis failed: {str(e)}")
            logger.error(f"Scroll depth analysis failed: {str(e)}")
            return None
    
    async def _run_404_tracking_analysis(self, base_url: str) -> Optional[Dict[str, Any]]:
        """Run 404 tracking analysis using the 404 tracking engine"""
        try:
            self.audit_logger.info("Starting 404 error page tagging analysis...")
            
            # Import 404 tracking engine
            from .page404_tracking_engine import run_404_tracking_analysis
            
            # Ensure URL has protocol
            if not base_url.startswith(('http://', 'https://')):
                base_url = f"https://{base_url}"
            
            # Run 404 tracking analysis (this creates its own browser instance)
            # Note: The 404 tracking engine uses its own browser, so we don't pass self.page
            result = await run_404_tracking_analysis(base_url, self.audit_logger)
            
            if result:
                self.audit_logger.info(f"404 tracking analysis completed: {result.get('status', 'UNKNOWN')}")
            else:
                self.audit_logger.warning("404 tracking analysis returned no result")
            
            return result
            
        except Exception as e:
            self.audit_logger.error(f"404 tracking analysis failed: {str(e)}")
            logger.error(f"404 tracking analysis failed: {str(e)}")
            return None

    async def _cleanup(self):
        """Cleanup browser resources with event loop check"""
        # Check if there's a running event loop before attempting cleanup
        if not _has_running_event_loop():
            logger.warning("No running event loop - skipping async browser cleanup")
            return
        
        try:
            # Always close the page (even if using shared browser)
            if self.page:
                await self.page.close()
            
            # Only close context and browser if we own them
            if self.owns_browser:
                if self.context:
                    await self.context.close()
                if self.browser:
                    await self.browser.close()
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    def _is_audit_cancelled(self, audit_session_id: str) -> bool:
        """Check if the audit has been cancelled"""
        from .comprehensive_audit_service import ComprehensiveAuditService
        is_cancelled = ComprehensiveAuditService.is_audit_cancelled(audit_session_id)
        return is_cancelled
    
    def _create_cancelled_result(self, url: str) -> Dict[str, Any]:
        """Create a cancelled audit result"""
        return {
            "audit_session_id": None,
            "url": url,
            "overall_status": "CANCELLED",
            "health_score": 0,
            "total_scenarios": 0,
            "passed_scenarios": 0,
            "failed_scenarios": 0,
            "warning_scenarios": 0,
            "scenario_results": [],
            "evidence_summary": {},
            "technical_details": {},
            "recommendations": ["Audit was cancelled by user"],
            "cancelled": True
        }
    
    async def _cleanup_browser(self):
        """Clean up browser resources"""
        try:
            # Always close the page (even if using shared browser)
            if self.page:
                await self.page.close()
            
            # Only close context and browser if we own them
            if self.owns_browser:
                if self.context:
                    await self.context.close()
                if self.browser:
                    await self.browser.close()
        except Exception as e:
            logger.error(f"Error during browser cleanup: {e}")
            