"""
GTM Validation Service - validates GTM/GA4 implementation against expected config.
Produces same output format as ExactValidationService for compatibility.
"""

import json
import logging
import os
from collections import defaultdict
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Output keys (aligned with ExactValidationService)
TOTAL_PAGES_KEY = "Total Number of Page"
FAILED_PAGES_KEY = "Failed Status (no. of pages)"
PASSED_PAGES_KEY = "Passed Status (no. of pages)"
GTM_SNIPPET_MISSING = "GTM snippet or dataLayer not detected on page"
PAGE_VIEW_MISSING = "GA4 page_view event not detected on page"
FORMLOAD_MISSING = "FormLoad is missing since it is form page"
FORMSTART_MISSING = "FormStart is missing since it is form page"
FORM_SUBMIT_MISSING = "Form submit event not detected for form page"
GLOBAL_ISSUE_URL = "__global__"


def _has_gtm_presence(value: Dict[str, Any]) -> bool:
    """Check if page has GTM presence (dataLayer content or GA4 events)."""
    dl = value.get("data_layer") or []
    ga4 = value.get("ga4_events") or []
    if isinstance(dl, list) and len(dl) > 0:
        return True
    if isinstance(ga4, list) and len(ga4) > 0:
        return True
    return False


def _get_ga4_event_names(value: Dict[str, Any]) -> List[str]:
    """Extract GA4 event names from collected hits."""
    events = value.get("ga4_events") or []
    if not isinstance(events, list):
        return []
    return list({str(e.get("eventName", "")).strip() for e in events if e.get("eventName")})


def _data_layer_has_event(data_layer: List, event_name: str) -> bool:
    """Check if dataLayer contains a push with given event name."""
    if not data_layer:
        return False
    event_lower = (event_name or "").lower()
    for item in data_layer:
        if not isinstance(item, dict):
            continue
        ev = item.get("event") or item.get("eventName") or ""
        if str(ev).lower() == event_lower:
            return True
    return False


class GtmValidationService:
    """
    Validates GTM/GA4 implementation. Same output contract as ExactValidationService.
    """

    def __init__(self, log_capture=None):
        self.summary: List[Dict[str, Any]] = []
        self.negative_log: List[Dict[str, str]] = []
        self.log_capture = log_capture

    def _log(self, msg: str) -> None:
        if self.log_capture:
            self.log_capture.add_log(f"INFO: {msg}")
        logger.info(msg)

    def _cleanup_previous_results(self) -> None:
        """Remove previous validation result files."""
        try:
            output_dir = "output"
            for fname in ["summary_report.json", "final_Error_log1.json"]:
                path = os.path.join(output_dir, fname)
                if os.path.exists(path):
                    os.remove(path)
                    logger.debug("Cleaned up previous result file: %s", fname)
        except Exception as e:
            logger.debug("Cleanup error: %s", e)

    def _validate_page_view(self, url: str, value: Dict[str, Any]) -> None:
        """Validate GA4 page_view fires on page load."""
        if not _has_gtm_presence(value):
            self.negative_log.append({"url": url, "issue": GTM_SNIPPET_MISSING})
            return
        event_names = _get_ga4_event_names(value)
        if "page_view" not in event_names:
            self.negative_log.append({"url": url, "issue": PAGE_VIEW_MISSING})

    def _validate_form_events(self, url: str, value: Dict[str, Any]) -> None:
        """Validate form page has formLoad, formStart; optionally form_submit in GA4."""
        if not _has_gtm_presence(value):
            return
        formtype = value.get("formtype") or []
        if not formtype or formtype[0].get("Form") != "Yes":
            return
        data_layer = value.get("data_layer") or []
        ga4_names = _get_ga4_event_names(value)
        has_form_load = _data_layer_has_event(data_layer, "formLoad") or "form_load" in ga4_names
        has_form_start = _data_layer_has_event(data_layer, "formStart") or "form_start" in ga4_names
        has_form_submit = "form_submit" in ga4_names
        if not has_form_load:
            self.negative_log.append({"url": url, "issue": FORMLOAD_MISSING})
        if not has_form_start:
            self.negative_log.append({"url": url, "issue": FORMSTART_MISSING})
        if not has_form_submit:
            self.negative_log.append({"url": url, "issue": FORM_SUBMIT_MISSING})

    def _run_validation(self, web_data_layers: Dict[str, Dict[str, Any]]) -> None:
        """Run all GTM validation rules per URL."""
        for url, value in web_data_layers.items():
            self._validate_page_view(url, value)
            self._validate_form_events(url, value)

    def _generate_summary(
        self, summary_page_total: int, scanned_pages: int
    ) -> Dict[str, Any]:
        """Write output files and return result dict."""
        self._cleanup_previous_results()
        grouped = defaultdict(list)
        for item in self.negative_log:
            u = item.get("url", "")
            issue = item.get("issue", "")
            if issue and issue not in [x.get("issue") for x in grouped[u]]:
                grouped[u].append({"issue": issue})
        grouped_output = dict(grouped)
        urls_with_issues = set(grouped_output.keys())
        if urls_with_issues == {GLOBAL_ISSUE_URL}:
            failed_pages = summary_page_total if summary_page_total > 0 else 1
            passed_pages = 0
        else:
            failed_pages = len(grouped_output)
            passed_pages = max(0, summary_page_total - failed_pages)

        os.makedirs("output", exist_ok=True)
        with open("output/final_Error_log1.json", "w", encoding="utf-8") as f:
            json.dump(grouped_output, f, indent=2, ensure_ascii=False)
        self.summary.append({
            TOTAL_PAGES_KEY: str(summary_page_total),
            FAILED_PAGES_KEY: str(failed_pages),
            PASSED_PAGES_KEY: str(passed_pages),
        })
        with open("output/summary_report.json", "w", encoding="utf-8") as f:
            json.dump(self.summary, f, indent=2, ensure_ascii=False)

        return {
            "total_pages": summary_page_total,
            "scanned_pages": scanned_pages,
            "failed_pages": failed_pages,
            "passed_pages": passed_pages,
            "issues_count": len(self.negative_log),
        }

    async def validate_data(
        self,
        total_pages: int,
        scanned_pages: int,
        web_data: str,
        project_id: int,
    ) -> Dict[str, Any]:
        """
        Validate GTM/GA4 data. web_data is JSON str from GtmDataLayerService output.
        Returns same structure as ExactValidationService.validate_data.
        """
        self.summary = []
        self.negative_log = []
        self._log(f"GTM validation started: project_id={project_id}, pages={total_pages}")

        if not web_data or web_data == "None":
            web_data = "{}"
        try:
            web_data_layers = json.loads(web_data)
        except json.JSONDecodeError:
            web_data_layers = {}
        if not isinstance(web_data_layers, dict):
            web_data_layers = {}

        if not web_data_layers:
            self.negative_log.append({
                "url": GLOBAL_ISSUE_URL,
                "issue": "No page data collected. Site may be unreachable or blocked.",
            })
        else:
            self._run_validation(web_data_layers)
        self._log(f"Validation completed. Found {len(self.negative_log)} issues")
        page_total = len(web_data_layers) if web_data_layers else total_pages
        self._log("GTM summary page total=%s (crawl total was %s)" % (page_total, total_pages))
        return self._generate_summary(page_total, scanned_pages)
