"""
GTM Validation Service - validates GTM/GA4 implementation against expected config.
Produces same output format as ExactValidationService for compatibility.
"""

import json
import logging
import os

from core.platform.gtm.data_layer import GTM_PROBE_AGGREGATE_KEY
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


def normalize_gtm_web_data_payload(raw: Any) -> Dict[str, Any]:
    """URL-keyed crawl dict or {"pages": [...] }; sync ga4_events/ga4_hits and lists."""
    if not isinstance(raw, dict):
        return {}
    pages = raw.get("pages")
    if isinstance(pages, list):
        out: Dict[str, Any] = {}
        for page in pages:
            if not isinstance(page, dict):
                continue
            url = page.get("url") or page.get("page_url") or ""
            url = str(url).strip()
            if not url:
                continue
            cell = dict(page)
            ga4 = list(cell.get("ga4_events") or [])
            if not ga4 and isinstance(cell.get("ga4_hits"), list):
                ga4 = list(cell["ga4_hits"])
            cell["ga4_events"] = ga4
            cell["ga4_hits"] = ga4
            dl = list(cell.get("data_layer") or [])
            cell["data_layer"] = dl
            dli = cell.get("data_layer_items")
            cell["data_layer_items"] = (
                int(dli) if isinstance(dli, int) and dli >= 0 else len(dl)
            )
            if cell.get("detected") is None and cell.get("gtm_container_detected") is not None:
                cell["detected"] = bool(cell.get("gtm_container_detected"))
            out[url] = cell
        meta = raw.get(GTM_PROBE_AGGREGATE_KEY)
        if isinstance(meta, dict):
            out[GTM_PROBE_AGGREGATE_KEY] = meta
        return out

    out = {}
    for k, v in raw.items():
        if k == GTM_PROBE_AGGREGATE_KEY:
            out[k] = v if isinstance(v, dict) else {}
            continue
        if not isinstance(v, dict):
            out[k] = v
            continue
        cell = dict(v)
        ga4 = list(cell.get("ga4_events") or [])
        if not ga4 and isinstance(cell.get("ga4_hits"), list):
            ga4 = list(cell["ga4_hits"])
        cell["ga4_events"] = ga4
        cell["ga4_hits"] = ga4
        dl = list(cell.get("data_layer") or [])
        cell["data_layer"] = dl
        dli = cell.get("data_layer_items")
        cell["data_layer_items"] = (
            int(dli) if isinstance(dli, int) and dli >= 0 else len(dl)
        )
        if cell.get("detected") is None and cell.get("gtm_container_detected") is not None:
            cell["detected"] = bool(cell.get("gtm_container_detected"))
        out[k] = cell
    return out


def _has_gtm_presence(value: Dict[str, Any]) -> bool:
    """GTM present if crawl marked detected, gtm_container_detected, dataLayer, or GA4 hits."""
    if not isinstance(value, dict):
        return False
    if value.get("detected") or value.get("gtm_container_detected"):
        return True
    dli = value.get("data_layer_items")
    if isinstance(dli, int) and dli > 0:
        return True
    dl = value.get("data_layer") or []
    if isinstance(dl, list) and len(dl) > 0:
        return True
    ga4 = value.get("ga4_events")
    if not isinstance(ga4, list):
        ga4 = value.get("ga4_hits") if isinstance(value.get("ga4_hits"), list) else []
    if isinstance(ga4, list) and len(ga4) > 0:
        return True
    return False


def _iter_ga4_hit_event_names(hit: Dict[str, Any]):
    """Yield possible event name strings from one network hit (top-level + parameters)."""
    if not isinstance(hit, dict):
        return
    for key in ("event_name", "en", "eventName", "name", "_en"):
        v = hit.get(key)
        if v is not None and str(v).strip():
            yield str(v).strip()
    params = hit.get("parameters") if isinstance(hit.get("parameters"), dict) else {}
    for pk in ("event_name", "en", "ep.event_name"):
        pv = params.get(pk)
        if pv is not None and str(pv).strip():
            yield str(pv).strip()


def _ga4_hits_explicit_page_view(ga4_events: List[Any]) -> bool:
    """True if any GA4 hit names page_view (case-insensitive)."""
    if not isinstance(ga4_events, list):
        return False
    for hit in ga4_events:
        for name in _iter_ga4_hit_event_names(hit if isinstance(hit, dict) else {}):
            if name.lower() == "page_view":
                return True
    return False


def _get_ga4_event_names(value: Dict[str, Any]) -> List[str]:
    """Extract GA4 event names from network-parsed hits (all common keys + ep params)."""
    events = value.get("ga4_events")
    if not isinstance(events, list):
        events = value.get("ga4_hits") if isinstance(value.get("ga4_hits"), list) else []
    if not isinstance(events, list):
        return []
    ordered: List[str] = []
    seen = set()
    for e in events:
        if not isinstance(e, dict):
            continue
        for s in _iter_ga4_hit_event_names(e):
            if s and s.lower() not in seen:
                seen.add(s.lower())
                ordered.append(s)
    return ordered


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


def _data_layer_has_page_view(data_layer: List[Any]) -> bool:
    """True if dataLayer exposes a page_view style event."""
    return _data_layer_has_event(data_layer, "page_view")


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
        """page_view from GA4 network hits (en/event_name/...) and/or dataLayer; pass if GA4 hits exist."""
        ga4_raw = value.get("ga4_events")
        if not isinstance(ga4_raw, list):
            ga4_raw = value.get("ga4_hits")
        ga4_events = ga4_raw if isinstance(ga4_raw, list) else []
        data_layer = value.get("data_layer") or []
        if not isinstance(data_layer, list):
            data_layer = []
        presence = _has_gtm_presence(value)
        self._log(
            "[VALIDATION DEBUG] url=%s detected=%s gtm_container_detected=%s "
            "data_layer_items=%s ga4_hits=%s gtm_presence=%s"
            % (
                url,
                value.get("detected"),
                value.get("gtm_container_detected"),
                len(data_layer),
                len(ga4_events),
                presence,
            )
        )
        if not presence:
            self.negative_log.append({"url": url, "issue": GTM_SNIPPET_MISSING})
            return

        page_view_from_hits = _ga4_hits_explicit_page_view(ga4_events)
        page_view_from_dl = _data_layer_has_page_view(data_layer)
        ga4_hits_count = len(ga4_events)
        page_view_from_any_ga4 = ga4_hits_count >= 1

        page_view_found = (
            page_view_from_hits or page_view_from_dl or page_view_from_any_ga4
        )

        msg = (
            "[VALIDATION DEBUG] url=%s ga4_hits=%s data_layer_items=%s "
            "page_view_found=%s from_explicit_hit=%s from_data_layer=%s from_ga4_presence=%s"
            % (
                url,
                ga4_hits_count,
                len(data_layer),
                page_view_found,
                page_view_from_hits,
                page_view_from_dl,
                page_view_from_any_ga4 and not (page_view_from_hits or page_view_from_dl),
            )
        )
        self._log(msg)

        if not page_view_found:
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
        ga4_lower = {n.lower() for n in ga4_names if n}
        has_form_load = _data_layer_has_event(data_layer, "formLoad") or "form_load" in ga4_lower
        has_form_start = _data_layer_has_event(data_layer, "formStart") or "form_start" in ga4_lower
        has_form_submit = "form_submit" in ga4_lower
        if not has_form_load:
            self.negative_log.append({"url": url, "issue": FORMLOAD_MISSING})
        if not has_form_start:
            self.negative_log.append({"url": url, "issue": FORMSTART_MISSING})
        if not has_form_submit:
            self.negative_log.append({"url": url, "issue": FORM_SUBMIT_MISSING})

    def _run_validation(self, web_data_layers: Dict[str, Dict[str, Any]]) -> None:
        """Run all GTM validation rules per URL."""
        for url, value in web_data_layers.items():
            if url == GTM_PROBE_AGGREGATE_KEY:
                continue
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

        payload_str = web_data if web_data and str(web_data).strip() != "None" else "{}"
        try:
            web_data_layers = json.loads(payload_str)
        except json.JSONDecodeError as exc:
            logger.error("GTM validation JSON decode failed: %s", exc)
            web_data_layers = {}
        if isinstance(web_data_layers, list):
            web_data_layers = {"pages": web_data_layers}
        elif not isinstance(web_data_layers, dict):
            logger.error(
                "GTM validation payload type unsupported: %s",
                type(web_data_layers).__name__,
            )
            web_data_layers = {}

        web_data_layers = normalize_gtm_web_data_payload(web_data_layers)

        for pg_url, pg_val in web_data_layers.items():
            if pg_url == GTM_PROBE_AGGREGATE_KEY or not isinstance(pg_val, dict):
                continue
            ga4_raw = pg_val.get("ga4_events")
            if not isinstance(ga4_raw, list):
                ga4_raw = pg_val.get("ga4_hits")
            glist = ga4_raw if isinstance(ga4_raw, list) else []
            dlist = pg_val.get("data_layer") or []
            if not isinstance(dlist, list):
                dlist = []
            dli = pg_val.get("data_layer_items")
            dl_items = int(dli) if isinstance(dli, int) else len(dlist)
            self._log(
                "[VALIDATION INPUT CHECK] url=%s detected=%s data_layer_items=%s ga4_hits=%s"
                % (pg_url, pg_val.get("detected"), dl_items, len(glist))
            )

        page_keys = [k for k in web_data_layers if k != GTM_PROBE_AGGREGATE_KEY]
        if not page_keys:
            self.negative_log.append({
                "url": GLOBAL_ISSUE_URL,
                "issue": "No page data collected. Site may be unreachable or blocked.",
            })
        else:
            self._run_validation(web_data_layers)
        self._log(f"Validation completed. Found {len(self.negative_log)} issues")
        page_total = len(page_keys) if page_keys else total_pages
        self._log("GTM summary page total=%s (crawl total was %s)" % (page_total, total_pages))
        return self._generate_summary(page_total, scanned_pages)


# Step 2.8 — keep GtmValidationService for validation-run parity with ExactValidationService.
# Registry / heal-loop proof uses GtmProofDriver in heal_proof_driver.py (preferred proof name).
