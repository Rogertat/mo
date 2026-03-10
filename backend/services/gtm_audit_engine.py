"""
GTM (Google Tag Manager) Audit Engine.
Runs GTM presence detection and returns scenario results in the same shape as Adobe engine
so the existing audit UI can display results.
"""

import asyncio
import logging
import re
from typing import Dict, List, Any, Optional

from playwright.async_api import async_playwright
from sqlalchemy.orm import Session

from services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)


class GtmAuditEngine:
    """Audit engine for Google Tag Manager detection. Same interface as AdvancedAnalyticsAuditEngine."""

    def __init__(
        self,
        db: Session,
        shared_browser=None,
        shared_context=None,
    ):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser
        self.context = shared_context
        self.page = None
        self._playwright = None
        self._owns_browser = shared_browser is None

    async def run_comprehensive_audit(
        self,
        url: str,
        audit_logger: AuditLogger,
        audit_session_id: str = None,
        base_url: str = None,
    ) -> Dict[str, Any]:
        """
        Run GTM presence audit. Returns same structure as Adobe engine for UI compatibility.
        """
        self.audit_logger = audit_logger
        audit_logger.info(f"Starting GTM audit for {url}")

        try:
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                return self._create_cancelled_result(url)

            await self._initialize_browser()
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                await self._cleanup()
                return self._create_cancelled_result(url)

            detection_results = await self._detect_gtm(url)
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                await self._cleanup()
                return self._create_cancelled_result(url)

            scenario_results = self._generate_gtm_scenario_results(detection_results, url)
            passed = sum(1 for s in scenario_results if s.get("status") == "PASS")
            failed = sum(1 for s in scenario_results if s.get("status") == "FAIL")
            warning = sum(1 for s in scenario_results if s.get("status") == "WARN")
            total = len(scenario_results)
            health_score = int((passed / total * 100)) if total else 0
            if health_score >= 90:
                overall_status = "COMPLETED"
            elif health_score >= 60:
                overall_status = "WARN"
            else:
                overall_status = "FAIL"

            evidence_summary = {
                "gtm_container_loaded": detection_results.get("gtm_container_loaded", False),
                "container_ids": detection_results.get("container_ids", []),
                "data_layer_present": detection_results.get("data_layer_present", False),
                "ga4_collect_seen": detection_results.get("ga4_collect_seen", False),
            }
            recommendations = []
            if not detection_results.get("gtm_container_loaded"):
                recommendations.append("Ensure GTM container script (gtm.js) is loaded on the page.")
            if not detection_results.get("data_layer_present"):
                recommendations.append("Consider implementing dataLayer for GTM data-driven configuration.")

            technical_details = {
                "tag_manager": "Google Tag Manager",
                "container_ids": detection_results.get("container_ids", []),
                "gtm_script_urls": detection_results.get("gtm_script_urls", []),
            }

            return {
                "audit_session_id": audit_session_id or getattr(audit_logger, "audit_session_id", ""),
                "url": url,
                "overall_status": overall_status,
                "health_score": health_score,
                "total_scenarios": total,
                "passed_scenarios": passed,
                "failed_scenarios": failed,
                "warning_scenarios": warning,
                "evidence_summary": evidence_summary,
                "recommendations": recommendations,
                "technical_details": technical_details,
                "scenario_results": scenario_results,
            }
        except Exception as e:
            audit_logger.error(f"GTM audit failed: {str(e)}")
            raise
        finally:
            await self._cleanup()

    def _create_cancelled_result(self, url: str) -> Dict[str, Any]:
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
            "recommendations": ["Audit was cancelled by user"],
            "technical_details": {},
            "cancelled": True,
        }

    async def _initialize_browser(self):
        if self.browser and self.context:
            self.page = await self.context.new_page()
            return
        self._playwright = await async_playwright().start()
        self.browser = await self._playwright.chromium.launch(
            headless=True,
            args=["--ignore-certificate-errors", "--disable-web-security"],
        )
        self.context = await self.browser.new_context(
            ignore_https_errors=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
        )
        self.page = await self.context.new_page()

    async def _cleanup(self):
        if self.page:
            try:
                await self.page.close()
            except Exception:
                pass
            self.page = None
        if self._owns_browser and self.context:
            try:
                await self.context.close()
            except Exception:
                pass
        if self._owns_browser and self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception:
                pass
        self.context = None
        self.browser = None
        self._playwright = None

    async def _detect_gtm(self, url: str) -> Dict[str, Any]:
        """Detect GTM on page: script URLs, container ID, dataLayer, GA4 collect."""
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        gtm_script_urls: List[str] = []
        container_ids: List[str] = []
        ga4_seen_ref: List[bool] = [False]
        container_re = re.compile(r"gtm\.js\?id=(GTM-[A-Z0-9]+)", re.I)
        gtm_host_re = re.compile(r"googletagmanager\.com", re.I)
        ga4_re = re.compile(r"google-analytics\.com/(g|j)/collect", re.I)

        def on_request(request):
            u = request.url
            if container_re.search(u):
                gtm_script_urls.append(u)
                m = container_re.search(u)
                if m and m.group(1) not in container_ids:
                    container_ids.append(m.group(1))
            elif gtm_host_re.search(u) and "gtm" in u:
                gtm_script_urls.append(u)
            if ga4_re.search(u):
                ga4_seen_ref[0] = True

        self.page.on("request", on_request)

        await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)
        try:
            await self.page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass
        await asyncio.sleep(1)

        # Re-scan request list for container ID if not from gtm.js (e.g. iframe)
        for u in gtm_script_urls:
            m = container_re.search(u)
            if m and m.group(1) not in container_ids:
                container_ids.append(m.group(1))

        js_check = await self.page.evaluate(
            """
            () => ({
                dataLayer: Array.isArray(window.dataLayer),
                dataLayerLength: Array.isArray(window.dataLayer) ? window.dataLayer.length : 0,
                googleTagManager: typeof window.google_tag_manager !== 'undefined'
            })
            """
        )
        data_layer_present = js_check.get("dataLayer", False) or js_check.get("googleTagManager", False)
        gtm_container_loaded = len(gtm_script_urls) > 0 or js_check.get("googleTagManager", False)

        return {
            "gtm_container_loaded": bool(gtm_container_loaded),
            "gtm_script_urls": list(gtm_script_urls),
            "container_ids": list(container_ids),
            "data_layer_present": bool(data_layer_present),
            "ga4_collect_seen": ga4_seen_ref[0],
        }

    def _generate_gtm_scenario_results(self, detection: Dict[str, Any], url: str) -> List[Dict[str, Any]]:
        """Build scenario list in same format as Adobe engine."""
        scenarios = []

        # GTM container loaded
        scenarios.append({
            "scenario_id": "gtm_container",
            "scenario_title": "GTM container loaded",
            "status": "PASS" if detection.get("gtm_container_loaded") else "FAIL",
            "evidence": detection.get("gtm_script_urls", [])[:3] or ["No GTM script detected"],
            "details": f"Container IDs: {', '.join(detection.get('container_ids', [])) or 'None'}",
            "recommendation": "Ensure gtm.js is loaded (e.g. googletagmanager.com/gtm.js?id=GTM-XXXXX).",
        })

        # dataLayer / GTM object
        scenarios.append({
            "scenario_id": "gtm_datalayer",
            "scenario_title": "dataLayer or google_tag_manager present",
            "status": "PASS" if detection.get("data_layer_present") else "WARN",
            "evidence": ["dataLayer/GTM object found"] if detection.get("data_layer_present") else ["Not detected"],
            "details": "Used for GTM data-driven configuration.",
            "recommendation": "Implement dataLayer for richer tag management.",
        })

        # GA4 collect (optional)
        scenarios.append({
            "scenario_id": "gtm_ga4",
            "scenario_title": "GA4 / gtag collect requests",
            "status": "PASS" if detection.get("ga4_collect_seen") else "WARN",
            "evidence": ["GA4 collect seen"] if detection.get("ga4_collect_seen") else ["No GA4 collect in capture window"],
            "details": "Google Analytics 4 requests (e.g. /g/collect) indicate tags firing.",
            "recommendation": "If using GA4, ensure tags fire on page load or events.",
        })

        return scenarios

    def _is_audit_cancelled(self, audit_session_id: str) -> bool:
        from .comprehensive_audit_service import ComprehensiveAuditService
        return ComprehensiveAuditService.is_audit_cancelled(audit_session_id)
