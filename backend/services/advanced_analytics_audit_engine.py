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
from urllib.parse import parse_qs
from sqlalchemy.orm import Session
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)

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
    
    def __init__(self, db: Session, shared_browser=None, shared_context=None):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser  # Use shared browser if provided
        self.context = shared_context  # Use shared context if provided
        self.page = None
        self.owns_browser = shared_browser is None  # Flag to track if we need to close browser
    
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
            self.audit_logger.info("Browser initialized successfully")
    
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
        if id_lower in ['adobe_analytics_beacons', 'adobe_analytics_js', 'adobe_launch']:
            return 'Tag Presence Audit'
        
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
            