#!/usr/bin/env python3
"""
AEP Web SDK Audit Engine
Adobe Experience Platform Web SDK (Alloy) presence detection and validation using Playwright.
"""

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)

# AEP Web SDK: window.alloy + /interact or /ee (no Edge host filter)
AEP_WEBSDK_PATHS = ["/interact", "/ee/", "/ee"]


def _has_running_event_loop() -> bool:
    """Check if there is a running event loop in the current context."""
    try:
        loop = asyncio.get_running_loop()
        return loop.is_running() if loop else False
    except RuntimeError:
        return False


class AepWebSdkAuditEngine:
    """AEP Web SDK audit engine for Adobe Experience Platform detection."""

    def __init__(self, db: Session, shared_browser=None, shared_context=None):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser
        self.context = shared_context
        self.page = None
        self.owns_browser = shared_browser is None
        self.audit_session_id = None

    async def run_comprehensive_audit(
        self,
        url: str,
        audit_logger: AuditLogger,
        audit_session_id: str = None,
        base_url: str = None,
    ) -> Dict[str, Any]:
        """
        Run comprehensive AEP Web SDK audit on a website.
        """
        self.audit_logger = audit_logger
        self.audit_session_id = audit_session_id

        audit_logger.info(f"Starting AEP Web SDK audit for {url}")

        try:
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled before browser initialization")
                return self._create_cancelled_result(url)

            await self._initialize_browser()

            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after browser initialization")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            detection_results = await self._detect_aep_websdk(url)

            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after AEP detection")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            # Run interaction analyses (reuse existing engines with AEP support)
            cta_results = await self._run_cta_tracking_analysis(url)
            form_results = await self._run_form_tracking_analysis(url)
            scroll_results = await self._run_scroll_depth_analysis(url)

            page404_results = None
            if base_url:
                normalized_current = url.replace("https://", "").replace("http://", "").rstrip("/")
                normalized_base = base_url.replace("https://", "").replace("http://", "").rstrip("/")
                if normalized_current == normalized_base:
                    audit_logger.info("Running 404 error page tagging analysis (base URL only)...")
                    page404_results = await self._run_404_tracking_analysis(base_url)

            # Generate scenario results
            scenario_results = self._generate_aep_scenario_results(
                detection_results, cta_results, form_results, scroll_results
            )

            if cta_results:
                ui_cta_scenarios = [
                    s
                    for s in cta_results.get("cta_scenarios", [])
                    if s.get("status") in ["FAIL", "WARN"] and not s.get("csv_only", False)
                ]
                scenario_results.extend(ui_cta_scenarios)

            if form_results:
                scenario_results.extend(form_results.get("form_scenarios", []))

            if page404_results:
                scenario_results.append(page404_results)

            total_scenarios = len(scenario_results)
            passed_scenarios = len([s for s in scenario_results if s.get("status") == "PASS"])
            failed_scenarios = len([s for s in scenario_results if s.get("status") == "FAIL"])
            warning_scenarios = len([s for s in scenario_results if s.get("status") == "WARN"])

            weighted_result = self._calculate_aep_weighted_score(scenario_results)
            health_score = weighted_result["health_score"]

            if health_score >= 90:
                overall_status = "COMPLETED"
            elif health_score >= 75:
                overall_status = "COMPLETED"
            elif health_score >= 60:
                overall_status = "WARN"
            elif health_score >= 40:
                overall_status = "WARN"
            else:
                overall_status = "FAIL"

            evidence_summary = self._generate_evidence_summary(detection_results, url)
            if cta_results:
                evidence_summary.update(
                    {
                        "cta_total_interactions": cta_results.get("total_interactions", 0),
                        "cta_successful_interactions": cta_results.get("successful_interactions", 0),
                    }
                )
            if form_results:
                evidence_summary.update(
                    {
                        "form_total_scenarios": form_results.get("total_scenarios", 0),
                        "forms_found": form_results.get("forms_found", 0),
                    }
                )

            technical_details = {
                "audit_type": "aep_websdk",
                "config_id": detection_results.get("config_id"),
                "interact_ee_requests": detection_results.get("interact_ee_requests", []),
                "launch_scripts_detected": detection_results.get("launch_scripts", []),
                "category_scores": weighted_result.get("category_scores", {}),
            }

            recommendations = self._generate_recommendations(detection_results, health_score)
            if cta_results:
                recommendations.extend(self._generate_cta_recommendations(cta_results))

            return {
                "audit_session_id": audit_session_id,
                "url": url,
                "overall_status": overall_status,
                "health_score": health_score,
                "total_scenarios": total_scenarios,
                "passed_scenarios": passed_scenarios,
                "failed_scenarios": failed_scenarios,
                "warning_scenarios": warning_scenarios,
                "scenario_results": scenario_results,
                "evidence_summary": evidence_summary,
                "technical_details": technical_details,
                "recommendations": recommendations,
            }

        except Exception as e:
            audit_logger.error(f"AEP Web SDK audit failed: {str(e)}")
            logger.exception(f"AEP Web SDK audit failed for {url}")
            raise

        finally:
            await self._cleanup_browser()

    def _is_audit_cancelled(self, audit_session_id: str) -> bool:
        """Check if audit session has been cancelled."""
        from services.comprehensive_audit_service import ComprehensiveAuditService
        return ComprehensiveAuditService.is_audit_cancelled(audit_session_id)

    def _create_cancelled_result(self, url: str) -> Dict[str, Any]:
        """Create result for cancelled audit."""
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
            "cancelled": True,
        }

    async def _initialize_browser(self):
        """Initialize Playwright browser and context."""
        if self.context:
            self.page = await self.context.new_page()
            self.audit_logger.info("Using shared browser context")
            return

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=True,
            args=[
                "--ignore-certificate-errors",
                "--disable-web-security",
            ],
        )
        self.context = await self.browser.new_context(
            ignore_https_errors=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            viewport={"width": 1920, "height": 1080},
        )
        self.page = await self.context.new_page()
        self.audit_logger.info("Browser initialized successfully")

    async def _cleanup_browser(self):
        """Clean up browser resources."""
        if not _has_running_event_loop():
            return
        try:
            if self.page:
                await self.page.close()
            if self.context and self.owns_browser:
                await self.context.close()
            if self.browser and self.owns_browser:
                await self.browser.close()
            if hasattr(self, "playwright") and self.playwright:
                await self.playwright.stop()
        except Exception as e:
            logger.debug(f"Error during browser cleanup: {e}")

    async def _detect_aep_websdk(self, url: str) -> Dict[str, Any]:
        """Detect AEP Web SDK: window.alloy + /interact or /ee, config ID from datastreamId."""
        self.audit_logger.info(f"Starting AEP Web SDK detection for {url}")

        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        launch_scripts = []
        interact_ee_requests = []
        xdm_payloads = []
        config_ids = []
        alloy_object_present = False

        async def handle_request(request):
            url_str = request.url
            url_lower = url_str.lower()

            # Detect /interact or /ee requests (no Edge host filter)
            if any(p in url_str for p in AEP_WEBSDK_PATHS):
                if url_str not in interact_ee_requests:
                    interact_ee_requests.append(url_str)
                try:
                    from urllib.parse import urlparse, parse_qs
                    parsed = urlparse(url_str)
                    params = parse_qs(parsed.query)
                    if "datastreamId" in params and params["datastreamId"]:
                        config_ids.append(params["datastreamId"][0])
                except Exception:
                    pass

            # Launch library (Launch or _satellite)
            if re.search(r"launch-[a-zA-Z0-9]+\.min\.js", url_str) or "adobedtm.com" in url_lower:
                if url_str not in launch_scripts:
                    launch_scripts.append(url_str)

            # Capture POST body for XDM (interact/collect)
            if request.method == "POST" and any(p in url_str for p in AEP_WEBSDK_PATHS):
                try:
                    post_data = request.post_data
                    if post_data:
                        try:
                            payload = json.loads(post_data)
                            xdm_payloads.append({"url": url_str[:100], "payload_keys": list(payload.keys())[:10]})
                        except json.JSONDecodeError:
                            pass
                except Exception:
                    pass

        self.page.on("request", handle_request)

        try:
            await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)

            # Handle cookie consent
            try:
                for selector in ['button:has-text("Accept")', '[id*="accept"]', '.cookie-accept']:
                    try:
                        btn = self.page.locator(selector).first
                        if await btn.is_visible(timeout=1000):
                            await btn.click()
                            await asyncio.sleep(2)
                            break
                    except Exception:
                        continue
            except Exception:
                pass

            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(2)
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(3)

            # Check window.alloy and Launch (_satellite) via console
            js_check = await self.page.evaluate("""
                () => ({
                    hasAlloy: typeof window.alloy !== 'undefined',
                    hasSatellite: typeof window._satellite !== 'undefined',
                    hasAdobe: typeof window.adobe !== 'undefined',
                    has_alloy_configured: typeof window.alloy === 'function'
                })
            """)
            alloy_object_present = js_check.get("hasAlloy", False) or js_check.get("has_alloy_configured", False)
            launch_present = len(launch_scripts) > 0 or js_check.get("hasSatellite", False)

            # AEP Web SDK: (Launch OR _satellite OR window.alloy) AND /interact or /ee
            has_launch_or_alloy = launch_present or alloy_object_present
            has_interact_ee = len(interact_ee_requests) > 0
            has_alloy_library = has_launch_or_alloy and has_interact_ee

            config_id = config_ids[0] if config_ids else None

            self.audit_logger.info(
                f"AEP Detection: launch_or_alloy={has_launch_or_alloy}, interact_ee={len(interact_ee_requests)}, "
                f"config_id={config_id}"
            )

            return {
                "launch_scripts": launch_scripts,
                "alloy_object_present": alloy_object_present,
                "interact_ee_requests": interact_ee_requests,
                "config_id": config_id,
                "xdm_payloads": xdm_payloads,
                "has_alloy_library": has_alloy_library,
                "has_interact_ee": has_interact_ee,
                "js_check": js_check,
            }

        except Exception as e:
            self.audit_logger.error(f"Error during AEP detection: {str(e)}")
            return {
                "alloy_object_present": False,
                "interact_ee_requests": [],
                "config_id": None,
                "xdm_payloads": [],
                "has_alloy_library": False,
                "has_interact_ee": False,
                "js_check": {},
            }

    async def _run_cta_tracking_analysis(self, url: str) -> Optional[Dict]:
        """Run CTA tracking analysis (reuses existing engine)."""
        try:
            from services.cta_tracking_engine import run_cta_tracking_analysis
            return await run_cta_tracking_analysis(url, self.page, self.audit_logger)
        except Exception as e:
            self.audit_logger.error(f"CTA tracking analysis failed: {e}")
            return None

    async def _run_form_tracking_analysis(self, url: str) -> Optional[Dict]:
        """Run form tracking analysis (reuses existing engine with AEP support)."""
        try:
            from services.form_tracking_engine import run_form_tracking_analysis
            return await run_form_tracking_analysis(url, self.page, self.audit_logger)
        except Exception as e:
            self.audit_logger.error(f"Form tracking analysis failed: {e}")
            return None

    async def _run_scroll_depth_analysis(self, url: str) -> Optional[Dict]:
        """Run scroll depth analysis (reuses existing engine with Web SDK support)."""
        try:
            from services.scroll_depth_analyzer import run_scroll_depth_analysis
            return await run_scroll_depth_analysis(self.page, url, self.audit_logger)
        except Exception as e:
            self.audit_logger.error(f"Scroll depth analysis failed: {e}")
            return None

    async def _run_404_tracking_analysis(self, base_url: str) -> Optional[Dict]:
        """Run 404 tracking analysis (already has Web SDK detection)."""
        try:
            from services.page404_tracking_engine import run_404_tracking_analysis
            return await run_404_tracking_analysis(base_url, self.audit_logger)
        except Exception as e:
            self.audit_logger.error(f"404 tracking analysis failed: {e}")
            return None

    def _generate_aep_scenario_results(
        self,
        detection: Dict,
        cta_results: Optional[Dict],
        form_results: Optional[Dict],
        scroll_results: Optional[Dict],
    ) -> List[Dict]:
        """Generate AEP-specific scenario results."""
        scenarios = []

        # AEP Web SDK: window.alloy + /interact or /ee (Launch or _satellite or alloy)
        ev = detection.get("launch_scripts") or detection.get("interact_ee_requests", [])
        scenarios.append({
            "scenario_id": "aep_websdk_loaded",
            "scenario_title": "AEP Web SDK (window.alloy / interact / ee)",
            "status": "PASS" if detection.get("has_alloy_library") else "FAIL",
            "evidence": [u[:80] + ("..." if len(u) > 80 else "") for u in (ev or [])[:3]],
            "details": "window.alloy or Launch + /interact or /ee detected" if detection.get("has_alloy_library") else "Need Launch or window.alloy + /interact or /ee",
            "recommendation": "Web SDK is properly loaded" if detection.get("has_alloy_library") else "Implement AEP Web SDK with window.alloy and sendEvent",
        })

        # window.alloy or Launch (_satellite) - detection rule
        scenarios.append({
            "scenario_id": "aep_alloy_launch",
            "scenario_title": "window.alloy or Launch (_satellite)",
            "status": "PASS" if detection.get("alloy_object_present") or detection.get("launch_scripts") else "WARN",
            "evidence": ["window.alloy present"] if detection.get("alloy_object_present") else detection.get("launch_scripts", [])[:2] or [],
            "details": "window.alloy or Launch present" if (detection.get("alloy_object_present") or detection.get("launch_scripts")) else "window.alloy and Launch not found",
            "recommendation": "Alloy or Launch initialized" if (detection.get("alloy_object_present") or detection.get("launch_scripts")) else "Load via Launch or window.alloy",
        })

        # /interact or /ee requests (no Edge host)
        scenarios.append({
            "scenario_id": "aep_interact_ee",
            "scenario_title": "AEP /interact or /ee Requests",
            "status": "PASS" if detection.get("has_interact_ee") else "FAIL",
            "evidence": [u[:80] + "..." for u in detection.get("interact_ee_requests", [])[:3]],
            "details": f"Found {len(detection.get('interact_ee_requests', []))} /interact or /ee request(s)" if detection.get("has_interact_ee") else "No /interact or /ee requests detected",
            "recommendation": "Interact/ee requests firing" if detection.get("has_interact_ee") else "Verify config and sendEvent calls",
        })

        # AEP Config ID (from datastreamId)
        config_id = detection.get("config_id")
        scenarios.append({
            "scenario_id": "aep_config_id",
            "scenario_title": "AEP Config ID (datastream)",
            "status": "PASS" if config_id else "WARN",
            "evidence": [config_id] if config_id else [],
            "details": f"Config ID: {config_id}" if config_id else "Config ID not found in request",
            "recommendation": "Config is set" if config_id else "Configure datastream in AEP Data Collection",
        })

        # Page view (XDM)
        xdm_payloads = detection.get("xdm_payloads", [])
        scenarios.append({
            "scenario_id": "aep_page_view",
            "scenario_title": "AEP Page View / XDM Events",
            "status": "PASS" if xdm_payloads or detection.get("has_interact_ee") else "FAIL",
            "evidence": [str(p) for p in xdm_payloads[:2]],
            "details": f"Captured {len(xdm_payloads)} XDM payload(s)" if xdm_payloads else "No XDM payload (interact/ee may use different format)",
            "recommendation": "Page view events sent" if (xdm_payloads or detection.get("has_interact_ee")) else "Implement sendEvent for page views",
        })

        # Scroll depth (AEP Web SDK)
        if scroll_results:
            scenarios.append({
                "scenario_id": "aep_scroll_depth",
                "scenario_title": "AEP Scroll Depth Tracking",
                "status": "PASS" if scroll_results.get("result") == "PASS" or scroll_results.get("websdk_scroll_count", 0) > 0 else "WARN",
                "evidence": [
                    f"Scroll events: {scroll_results.get('scroll_events_count', 0)}",
                    f"WebSDK scroll: {scroll_results.get('websdk_scroll_count', 0)}",
                ],
                "details": "Scroll depth analysis completed for AEP Web SDK",
                "recommendation": "Scroll tracking is working" if scroll_results.get("websdk_scroll_count", 0) > 0 else "Implement scroll depth tracking with AEP sendEvent",
            })

        return scenarios

    def _map_aep_scenario_to_category(self, scenario_id: str, scenario_title: str) -> str:
        """Map AEP scenario to scoring category."""
        id_lower = scenario_id.lower()
        if "alloy" in id_lower or "interact" in id_lower or "config" in id_lower or "websdk" in id_lower:
            return "Tag Presence"
        if "page_view" in id_lower or "xdm" in id_lower:
            return "Page View"
        if "button" in id_lower or "cta" in id_lower:
            return "Interaction"
        if "form" in id_lower:
            return "Form"
        if "scroll" in id_lower:
            return "Scroll"
        if "404" in id_lower or "error" in id_lower:
            return "Error"
        return "Configuration"

    def _calculate_aep_weighted_score(self, scenario_results: List[Dict]) -> Dict:
        """Calculate weighted health score for AEP audit."""
        CATEGORY_WEIGHTS = {
            "Tag Presence": 1.5,
            "Configuration": 1.4,
            "Page View": 1.3,
            "Interaction": 1.2,
            "Form": 1.2,
            "Scroll": 1.1,
            "Error": 1.2,
        }
        STATUS_POINTS = {"PASS": 1.0, "WARN": 0.5, "INFO": 0.0, "FAIL": 0.0}

        category_scenarios = {}
        for scenario in scenario_results:
            cat = self._map_aep_scenario_to_category(
                scenario.get("scenario_id", ""),
                scenario.get("scenario_title", ""),
            )
            if cat not in category_scenarios:
                category_scenarios[cat] = []
            category_scenarios[cat].append(scenario)

        total_weight = 0
        weighted_sum = 0.0
        category_scores = {}

        for category, scenarios in category_scenarios.items():
            weight = CATEGORY_WEIGHTS.get(category, 1.0)
            total_weight += weight
            pts = sum(STATUS_POINTS.get(s.get("status", "FAIL"), 0) for s in scenarios)
            cat_score = pts / len(scenarios) if scenarios else 0
            category_scores[category] = {"score": cat_score, "weight": weight}
            weighted_sum += cat_score * weight

        health_score = int(round((weighted_sum / total_weight * 100) if total_weight > 0 else 0))

        return {
            "health_score": health_score,
            "category_scores": category_scores,
        }

    def _generate_evidence_summary(self, detection: Dict, url: str) -> Dict:
        """Generate evidence summary for AEP audit."""
        return {
            "url_audited": url,
            "launch_scripts_count": len(detection.get("launch_scripts", [])),
            "interact_ee_count": len(detection.get("interact_ee_requests", [])),
            "config_id": detection.get("config_id"),
            "audit_type": "aep_websdk",
        }

    def _generate_recommendations(self, detection: Dict, health_score: int) -> List[str]:
        """Generate recommendations based on detection and score."""
        recs = []
        if not detection.get("has_alloy_library"):
            recs.append("Implement AEP Web SDK with window.alloy and sendEvent to /interact or /ee")
        if not detection.get("has_interact_ee"):
            recs.append("Verify config and ensure sendEvent fires to /interact or /ee")
        if not detection.get("config_id"):
            recs.append("Configure datastream ID in AEP Data Collection property")
        if health_score < 60:
            recs.append("Review AEP Web SDK implementation guide for complete setup")
        return recs

    def _generate_cta_recommendations(self, cta_results: Dict) -> List[str]:
        """Generate CTA-specific recommendations."""
        recs = []
        total = cta_results.get("total_interactions", 0)
        success = cta_results.get("successful_interactions", 0)
        if total > 0:
            rate = success / total * 100
            if rate < 40:
                recs.append("Improve CTA/link tracking - low success rate for interaction events")
        return recs
