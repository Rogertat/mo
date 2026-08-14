#!/usr/bin/env python3
"""
Audit Excel Export Service

Generates .xlsx audit report from AnalyticsPresenceAuditDB and scenarios.
Structure mirrors the frontend export (Summary + Page Results sheets).
"""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook
from sqlmodel import Session, select

from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB

# Scenario ID -> business impact (non-technical, for stakeholders)
SCENARIO_BUSINESS_IMPACT: Dict[str, str] = {
    "adobe_page_view": "Total Insight Blackout: page views are not measured, so traffic and marketing spend cannot be justified.",
    "adobe_analytics_beacons": "Total Insight Blackout: high-value pages are invisible, so marketing spend cannot be justified.",
    "adobe_analytics_js": "Total Insight Blackout: core tracking script is missing, so campaign performance cannot be trusted.",
    "adobe_launch": "Operational Paralysis: teams cannot deploy tracking fixes or experiments without IT dependency.",
    "adobe_dtm": "Operational Risk: deprecated DTM increases likelihood of sudden tracking failure and long outages.",
    "button_click_tracking": "Conversion Blindness: you cannot prove which CTAs drive revenue or where intent is lost.",
    "cta_interaction_2": "Missing Attribution: key user actions occur without credit to the right campaign or channel.",
    "form_tracking_analysis": "Lead Gen Mystery: form engagement and abandonment are not measurable across the funnel.",
    "form_tracking_1_start": "Lead Gen Mystery: form starts are not tracked, so top-of-funnel friction stays hidden.",
    "form_tracking_2_complete": "Success Blindness: final form submissions happen off the books, hiding true conversion.",
    "page404_error_tagging": "Revenue Leakage: broken journeys remain undetected, causing avoidable abandonment.",
    "pagename_detection": "Reporting Chaos: data collapses into generic buckets, hiding page-level performance.",
    "rsid_detection": "Decision-Making Risk: data can land in wrong suites, leading to false strategic conclusions.",
    "scroll_depth_tracking": "Completion Rate Blindness: missing depth milestones hides whether users consume key content sections.",
    "multiple_server_calls": "Metric Inflation: duplicate calls overstate traffic and conversion, corrupting KPIs.",
    "form_tracking": "Lead Gen Mystery: form funnel stages are under-measured, obscuring true conversion health.",
    "default_analytics_code": "Total Insight Blackout: core measurement is missing, leaving business performance unobservable.",
    "gtm_tag_presence": "Total Governance Failure: without GTM script, no marketing or analytics tags can load, causing complete page-level data blackout.",
    "gtm_library_validation": "Initialization Failure: broken dataLayer or GTM runtime causes business events to be missed or delayed.",
    "ga4_page_view_coverage": "Traffic Blindness: baseline visit measurement breaks, so traffic and source reporting cannot be trusted.",
    "gtm_error_detection": "Data Quality Risk: console errors can silently break tracking and corrupt decision-making data.",
    "gtm_form_start": "Lead Attrition Mystery: without form_start tracking, you cannot measure starts versus drop-offs.",
    "gtm_form_load": "Form Visibility Gap: without formLoad tracking, you cannot see which forms were present on arrival.",
    "gtm_form_validation_error": "Form Friction Blind Spot: without validation-error tracking, you cannot see where users get stuck.",
    "gtm_form_complete": "Conversion Blind Spot: without formComplete/submit tracking, successful submissions are invisible.",
    "gtm_cta_tracking": "Conversion Blindness: critical CTA actions happen off the books, so true ROI cannot be calculated.",
    "gtm_cta_tracking_missing": "Funnel Invisibility: missing CTA trigger setup hides which specific buttons drive business value.",
    "gtm_cta_tracking_unknown_event": "Reporting Devaluation: CTA event fired with weak naming, reducing actionability in reporting.",
    "gtm_cta_tracking_delayed_collect": "Conversion Blindness: click intent is detected but delayed/blocked collection breaks attribution.",
    "gtm_cta_scroll_event_name_mismatch": "Metric Pollution: CTA intent is mislabeled as scroll, distorting interaction metrics.",
    "ga4_business_events_presence": "Bottom-Line Mystery: missing business events prevent reliable measurement of revenue outcomes.",
    "ga4_duplicate_events": "Metric Inflation: duplicate event firing overstates performance and leads to over-investment.",
    "ga4_events_without_parameters": "Reporting Devaluation: events fire without context parameters, limiting insight quality.",
    "ga4_multiple_properties": "Data Fragmentation: multiple GA4 properties split journey data and weaken source-of-truth reporting.",
    "aep_alloy_launch": "SDK Initialization Risk: if Launch and Alloy are not both active, AEP tracking is structurally unstable.",
    "aep_interact_ee": "Interaction Blackout: when /interact or /ee traffic is missing, core AEP behavior tracking disappears.",
    "aep_ee_interact_active": "Interaction Blackout: /ee is visible but active interact traffic is missing, so live behavior cannot be trusted.",
    "aep_ee_events_present": "Payload Blindness: /ee requests without events[].xdm break reliable event-level analytics.",
    "aep_config_id": "Datastream Governance Risk: missing or inconsistent config ID can route events to the wrong destination.",
    "aep_page_view": "Journey Blindness: missing AEP page-view signals undercounts visits and distorts channel performance.",
    "aep_click_tracking_classified": "Conversion Blindness: click intent is not consistently classified in AEP, weakening attribution.",
    "generic_interaction_identity": "Interaction Attribution Gap: events fire, but actions share a generic name (AEP adobeEvent / Launch pev2 catch-all / GTM en=click), so individual interactions cannot be distinguished in reports.",
    "aep_internal_search_classified": "Intent Ignorance: missing internal search classification hides direct customer demand signals.",
    "aep_form_submit_classified": "Lead Outcome Blindness: form submissions are not reliably classified, obscuring funnel completion.",
    "aep_commerce_events_classified": "Revenue Attribution Risk: missing commerce classifications weaken product and purchase insight.",
    "aep_scroll_depth": "Engagement Blindness: missing scroll depth classification hides true content-consumption behavior.",
    "aep_duplicate_events": "Metric Inflation: duplicate AEP events overstate performance and degrade trust in reporting.",
    "aep_multiple_datastreams": "Data Fragmentation: multiple datastream IDs split profiles and create inconsistent journey views.",
    "aep_excessive_firing": "Signal Noise Risk: excessive event firing increases cost and reduces reporting clarity.",
    "aep_form_start_tracking": "Funnel Blindness: form-start visibility is incomplete, so early-stage drop-off cannot be quantified.",
    "aep_websdk_ee_detected": "Tracking Availability Risk: if /ee is not detected, AEP collection may be effectively offline.",
    "aep_websdk_loaded": "SDK Initialization Risk: if Launch and Alloy are not both active, AEP tracking is structurally unstable.",
    "aep_tracking_stability": "Stability Risk: failed requests or SDK errors can silently corrupt downstream reporting.",
    "aep_ee_event_fields_valid": "Schema Integrity Risk: missing eventType or incomplete XDM fields reduce trust in event analytics.",
    "aep_scroll_tracking_classified": "Engagement Blindness: unclassified scroll behavior hides depth-of-content consumption signals.",
}
DEFAULT_IMPACT = "Incomplete analytics leads to unreliable reporting and weaker business decisions."
PASS_IMPACT = "No business impact; tracking is in place."
AEP_CTA_DUPLICATE_WARN_IMPACT = (
    "Multiple AEP link-click events fired for one interaction; click counts may inflate. "
    "Review Launch/rules so only one sendEvent fires per click."
)
STATUS_DISPLAY_LABELS: Dict[str, str] = {
    "PASS": "Accurate",
    "WARN": "Mistracked",
    "FAIL": "Dark",
}

# Legacy audits may still have these rows; exclude from Excel Page Results and Issue List.
EXCEL_EXCLUDED_AEP_SCENARIO_IDS = frozenset(
    {
        "aep_websdk_ee_detected",
        "aep_websdk_loaded",
        "aep_tracking_stability",
        "aep_ee_event_fields_valid",
        "aep_scroll_tracking_classified",
    }
)


class _FailedUrlPlaceholder:
    """Placeholder for failed URL rows in Excel export (has scenario-like attributes)."""
    scenario_id = "analysis_failed"
    scenario_title = "Analysis failed"
    status = "FAIL"
    recommendation = "Check network connectivity and URL accessibility"

    def __init__(self, details: str):
        self.details = details or "Page could not be analyzed"


def _get_impact(
    scenario_id: str,
    status: str,
    recommendation: str = "",
    details: str = "",
) -> str:
    """Return business impact for a scenario (PASS = no impact, else mapped or default)."""
    st = (status or "").strip().upper()
    if st == "PASS":
        return PASS_IMPACT
    sid = (scenario_id or "").strip()
    sid_lower = sid.lower()
    rec = (recommendation or "").lower()
    det = (details or "").lower()
    if (
        st == "WARN"
        and sid_lower.startswith("aep_cta_")
        and ("duplicate" in rec or "duplicate" in det)
    ):
        return AEP_CTA_DUPLICATE_WARN_IMPACT
    if st in {"WARN", "FAIL"} and (
        "generic placeholder" in det
        or "cta-level reporting is not possible" in det
        or "generic_interaction_identity" in det
    ):
        return SCENARIO_BUSINESS_IMPACT["generic_interaction_identity"]
    if st == "INFO" and (sid == "gtm_cta_tracking" or sid.startswith("gtm_cta_")):
        return (
            "Informational: submit-style CTA was tested without full form submission; "
            "GA4 activity was observed — confirm production form-submit tracking separately."
        )
    if sid in SCENARIO_BUSINESS_IMPACT:
        return SCENARIO_BUSINESS_IMPACT[sid]
    for key in SCENARIO_BUSINESS_IMPACT:
        if sid.startswith(key.replace("_2", "")) or key in sid:
            return SCENARIO_BUSINESS_IMPACT[key]
    return DEFAULT_IMPACT


def _normalize_url(raw: Optional[str]) -> str:
    """Normalize URL for grouping (consistent with frontend)."""
    if not raw or not str(raw).strip():
        return "/"
    u = str(raw).strip()
    if not u.startswith(("http://", "https://")):
        u = f"https://{u}"
    try:
        from urllib.parse import urlsplit, urlunsplit
        parts = urlsplit(u)
        host = (parts.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = parts.path or "/"
        if path != "/" and path.endswith("/"):
            path = path[:-1]
        return urlunsplit(("https", host, path, parts.query, ""))
    except Exception:
        return raw or "/"


def _status_display_label(raw_status: str) -> str:
    """Convert backend status to UI-facing label used in exports."""
    status = (raw_status or "").strip().upper()
    if not status:
        return "UNKNOWN"
    return STATUS_DISPLAY_LABELS.get(status, status)


def _get_pages_by_url(
    scenarios: List[AnalyticsPresenceScenarioDB],
    audit_url: str,
) -> Dict[str, List[Tuple[AnalyticsPresenceScenarioDB, int]]]:
    """
    Group scenarios by source_url (or audit url if missing).
    Returns dict: normalized_url -> [(scenario, index), ...]
    """
    groups: Dict[str, List[Tuple[AnalyticsPresenceScenarioDB, int]]] = defaultdict(list)
    for idx, s in enumerate(scenarios):
        url = _normalize_url(getattr(s, "source_url", None) or audit_url)
        groups[url].append((s, idx))
    return dict(groups)


def build_export_data(
    audit: AnalyticsPresenceAuditDB,
    scenarios: List[AnalyticsPresenceScenarioDB],
) -> Dict[str, Any]:
    """
    Build export structure compatible with frontend (Summary + Page Results).
    """
    scenarios = [
        s
        for s in scenarios
        if (getattr(s, "scenario_id", None) or "") not in EXCEL_EXCLUDED_AEP_SCENARIO_IDS
    ]
    evidence_summary = audit.evidence_summary or {}
    technical_details = audit.technical_details or {}
    coverage_summary = (
        evidence_summary.get("coverage_summary")
        or technical_details.get("coverage_summary")
        or {}
    )
    requested_urls = technical_details.get("requested_urls") or []
    total_pages_scanned = (
        evidence_summary.get("total_pages_scanned")
        or evidence_summary.get("requested_pages")
        or (coverage_summary.get("urls_declared") if isinstance(coverage_summary, dict) else None)
        or (len(requested_urls) if isinstance(requested_urls, list) and requested_urls else 0)
        or 0
    )
    total_issues_found = evidence_summary.get("total_issues_found") or 0
    all_issues = evidence_summary.get("all_issues") or []

    pages_by_url = _get_pages_by_url(scenarios, audit.url or "")
    analyzed_urls = sorted(pages_by_url.keys())

    # Add failed URLs to pages_by_url so all attempted URLs appear in report
    aep_org_id = None
    alloy_versions = None
    try:
        aep_org_id = technical_details.get("aep_org_id")
        alloy_versions = technical_details.get("alloy_versions")
    except Exception:
        aep_org_id = None
        alloy_versions = None
    failed_url_details = technical_details.get("failed_url_details") or []
    if isinstance(failed_url_details, list):
        for failed in failed_url_details:
            if isinstance(failed, dict):
                failed_url = (failed.get("url") or "").strip()
                if failed_url:
                    normalized_failed = _normalize_url(failed_url)
                    if normalized_failed not in pages_by_url:
                        # Create placeholder scenario for failed URL (object with required attrs)
                        placeholder = _FailedUrlPlaceholder(
                            failed.get("error") or "Page could not be analyzed"
                        )
                        pages_by_url[normalized_failed] = [(placeholder, 0)]
    # Rebuild analyzed_urls to include failed URLs
    analyzed_urls = sorted(pages_by_url.keys())

    # Summary rows for Excel
    generated = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    header = {
        "title": "ANALYTICS AUDIT REPORT",
        "generated": generated,
        "url": audit.url or "N/A",
        "aep_org_id": aep_org_id,
        "alloy_versions": alloy_versions,
        "health_score": audit.health_score or 0,
        "status": audit.overall_status or "Unknown",
        "status_description": (audit.recommendations or [None])[0] or "N/A",
    }
    summary = {
        "total_pages_scanned": total_pages_scanned,
        "total_issues_found": total_issues_found,
        "total_scenarios": audit.total_scenarios,
        "passed_scenarios": audit.passed_scenarios,
        "failed_scenarios": audit.failed_scenarios,
        "warning_scenarios": audit.warning_scenarios,
    }
    technical_details = audit.technical_details or {}
    scroll_depth_metrics = technical_details.get("scroll_depth_analysis") or {}
    per_url_scroll_depth_metrics: Dict[str, Dict[str, Any]] = {}
    try:
        per_url_details = technical_details.get("per_url_details") or []
        if isinstance(per_url_details, list):
            for entry in per_url_details:
                if not isinstance(entry, dict):
                    continue
                raw_url = (entry.get("url") or "").strip()
                details = entry.get("details") or {}
                if not raw_url or not isinstance(details, dict):
                    continue
                per_url_scroll = details.get("scroll_depth_analysis") or {}
                if isinstance(per_url_scroll, dict) and per_url_scroll:
                    per_url_scroll_depth_metrics[_normalize_url(raw_url)] = per_url_scroll
    except Exception:
        per_url_scroll_depth_metrics = {}

    # Page-based rows: by URL, then scenario rows
    page_rows: List[Dict[str, Any]] = []
    for url in analyzed_urls:
        for scenario, _ in pages_by_url[url]:
            page_rows.append({
                "url": url,
                "scenario_id": scenario.scenario_id or "N/A",
                "scenario_title": scenario.scenario_title or "",
                "status": scenario.status or "UNKNOWN",
                "details": scenario.details or "",
                "recommendation": scenario.recommendation or "",
            })

    return {
        "header": header,
        "summary": summary,
        "page_rows": page_rows,
        "pages_by_url": pages_by_url,
        "analyzed_urls": analyzed_urls,
        "scroll_depth_metrics": scroll_depth_metrics,
        "per_url_scroll_depth_metrics": per_url_scroll_depth_metrics,
        "all_issues": all_issues,
    }


def write_xlsx_to_buffer(export_data: Dict[str, Any]) -> io.BytesIO:
    """
    Write export data to an Excel workbook (Summary + Page Results sheets).
    Returns a BytesIO buffer containing the .xlsx file.
    """
    wb = Workbook()
    header = export_data["header"]
    summary = export_data["summary"]
    all_issues = (export_data.get("all_issues") or []) if isinstance(export_data, dict) else []
    pages_by_url = export_data["pages_by_url"]
    analyzed_urls = export_data["analyzed_urls"]
    scroll_depth_metrics = export_data.get("scroll_depth_metrics") or {}
    per_url_scroll_depth_metrics = export_data.get("per_url_scroll_depth_metrics") or {}

    # ----- Sheet 1: Summary -----
    ws_summary = wb.active
    ws_summary.title = "Summary"
    summary_data = [
        [header["title"]],
        ["Generated:", header["generated"]],
        ["URL:", header["url"]],
        *([["AEP Org ID:", header.get("aep_org_id")]] if header.get("aep_org_id") else []),
        *([["Alloy Version(s):", header.get("alloy_versions")]] if header.get("alloy_versions") else []),
        ["Health Score:", f"{header['health_score']}/100"],
        ["Status:", header["status"]],
        ["Status Description:", header["status_description"]],
        [],
        ["=== AUDIT SUMMARY ==="],
        ["Metric", "Value"],
        ["Total Pages Scanned", summary["total_pages_scanned"]],
        ["Total Issues Found", summary["total_issues_found"]],
        ["Total Scenarios", summary["total_scenarios"]],
        ["Passed Scenarios", summary["passed_scenarios"]],
        ["Failed Scenarios", summary["failed_scenarios"]],
        ["Warning Scenarios", summary["warning_scenarios"]],
    ]
    for row_idx, row in enumerate(summary_data, start=1):
        for col_idx, value in enumerate(row, start=1):
            ws_summary.cell(row=row_idx, column=col_idx, value=value)

    # ----- Sheet 2: Page Results -----
    ws_pages = wb.create_sheet("Page Results", index=1)
    page_headers = [
        "Page URL",
        "Scenario ID",
        "Scenario Title",
        "Status",
        "Details",
        "Recommendation",
        "Impact",
        "Scroll Events",
        "Adobe Scroll Calls",
        "WebSDK Scroll Calls",
        "WebSDK Scroll Percents",
        "WebSDK Scroll Buckets",
        "WebSDK 25% detected",
        "WebSDK 75% detected",
        "WebSDK 100% detected",
        "WebSDK milestones summary",
        "GA4 Scroll Calls",
        "GA4 Scroll Percents",
    ]
    row_num = 1
    for col_idx, h in enumerate(page_headers, start=1):
        ws_pages.cell(row=row_num, column=col_idx, value=h)
    row_num += 1

    for url_index, url in enumerate(analyzed_urls):
        scenarios_list = pages_by_url[url]
        url_scroll_depth = (
            per_url_scroll_depth_metrics.get(url)
            if isinstance(per_url_scroll_depth_metrics, dict)
            else None
        ) or scroll_depth_metrics
        ws_pages.cell(row=row_num, column=1, value=f"URL {url_index + 1}: {url}")
        row_num += 1
        for scenario, _ in scenarios_list:
            if (scenario.status or "").strip().upper() == "INFO":
                continue
            impact = _get_impact(
                scenario.scenario_id or "",
                scenario.status or "UNKNOWN",
                scenario.recommendation or "",
                scenario.details or "",
            )
            ws_pages.cell(row=row_num, column=1, value=url)
            ws_pages.cell(row=row_num, column=2, value=scenario.scenario_id or "N/A")
            ws_pages.cell(row=row_num, column=3, value=(scenario.scenario_title or "")[:255])
            ws_pages.cell(
                row=row_num,
                column=4,
                value=_status_display_label(scenario.status or "UNKNOWN"),
            )
            ws_pages.cell(row=row_num, column=5, value=(scenario.details or "")[:1000])
            ws_pages.cell(row=row_num, column=6, value=(scenario.recommendation or "")[:1000])
            ws_pages.cell(row=row_num, column=7, value=impact[:1000])
            # Populate structured scroll-depth metrics only for scroll scenario rows.
            # Note: some audits classify scroll tracking from /ee payloads without producing a full scroll-depth run,
            # so include the classified scenario id as well for Excel visibility.
            scenario_id = (scenario.scenario_id or "")
            if scenario_id in ("scroll_depth_tracking", "aep_scroll_depth"):
                ga4_percents = url_scroll_depth.get("ga4_scroll_percents") or []
                ga4_percents_text = ", ".join([str(p) for p in ga4_percents]) if ga4_percents else "N/A"
                websdk_percents = url_scroll_depth.get("websdk_scroll_percents") or []
                websdk_buckets = url_scroll_depth.get("websdk_scroll_buckets") or []
                websdk_percents_text = ", ".join([str(p) for p in websdk_percents]) if websdk_percents else "N/A"
                websdk_buckets_text = ", ".join([str(p) for p in websdk_buckets]) if websdk_buckets else "N/A"
                milestones = url_scroll_depth.get("websdk_scroll_milestones") or {}
                if not isinstance(milestones, dict):
                    milestones = {}
                m25 = milestones.get("25")
                m75 = milestones.get("75")
                m100 = milestones.get("100")
                yn = lambda v: "yes" if v else "no" if v is False else ""
                ms_summary = (url_scroll_depth.get("websdk_scroll_milestones_summary") or "")[:1000]
                ws_pages.cell(row=row_num, column=8, value=url_scroll_depth.get("scroll_events_count", 0))
                ws_pages.cell(row=row_num, column=9, value=url_scroll_depth.get("adobe_analytics_scroll_count", 0))
                ws_pages.cell(row=row_num, column=10, value=url_scroll_depth.get("websdk_scroll_count", 0))
                ws_pages.cell(row=row_num, column=11, value=websdk_percents_text[:1000])
                ws_pages.cell(row=row_num, column=12, value=websdk_buckets_text[:1000])
                ws_pages.cell(row=row_num, column=13, value=yn(m25))
                ws_pages.cell(row=row_num, column=14, value=yn(m75))
                ws_pages.cell(row=row_num, column=15, value=yn(m100))
                ws_pages.cell(row=row_num, column=16, value=ms_summary)
                ws_pages.cell(row=row_num, column=17, value=url_scroll_depth.get("ga4_scroll_count", 0))
                ws_pages.cell(row=row_num, column=18, value=ga4_percents_text[:1000])
            else:
                for c in range(8, 19):
                    ws_pages.cell(row=row_num, column=c, value="")
            row_num += 1
        row_num += 1  # empty row between URL groups

    # ----- Sheet 3: Issue List (UI parity) -----
    # The UI Issue List is based on `all_issues` (stored under evidence_summary / technical_details),
    # not only scenario rows. Export it so Excel matches UI.
    ws_issues = wb.create_sheet("Issue List", index=2)
    issue_headers = [
        "Category",
        "Issue Title",
        "Impact",
        "Status",
        "Page",
        "Evidence",
        "Recommendation",
        "Scenario ID",
    ]
    for col_idx, h in enumerate(issue_headers, start=1):
        ws_issues.cell(row=1, column=col_idx, value=h)

    def _join_evidence(ev: Any) -> str:
        if ev is None:
            return ""
        if isinstance(ev, list):
            try:
                return "; ".join([str(x) for x in ev if x is not None])[:2000]
            except Exception:
                return str(ev)[:2000]
        return str(ev)[:2000]

    issue_row = 2
    if isinstance(all_issues, list):
        for it in all_issues:
            if not isinstance(it, dict):
                continue
            scenario_id = (it.get("scenarioId") or it.get("scenario_id") or "").strip()
            if scenario_id in EXCEL_EXCLUDED_AEP_SCENARIO_IDS:
                continue
            status = (it.get("status") or "").strip() or "Issue"
            if status.upper() == "INFO":
                continue
            category = (it.get("tag") or it.get("category") or "Other").strip()
            title = (it.get("issue") or it.get("title") or it.get("description") or "").strip()
            page = (it.get("page") or it.get("url") or "/").strip()
            recommendation = (it.get("recommendation") or "").strip()
            evidence_text = _join_evidence(it.get("evidence"))
            impact = _get_impact(
                scenario_id,
                status,
                recommendation,
                evidence_text,
            )

            ws_issues.cell(row=issue_row, column=1, value=category[:255])
            ws_issues.cell(row=issue_row, column=2, value=title[:255])
            ws_issues.cell(row=issue_row, column=3, value=impact[:1000])
            ws_issues.cell(row=issue_row, column=4, value=_status_display_label(status)[:50])
            ws_issues.cell(row=issue_row, column=5, value=page[:500])
            ws_issues.cell(row=issue_row, column=6, value=evidence_text)
            ws_issues.cell(row=issue_row, column=7, value=recommendation[:1000])
            ws_issues.cell(row=issue_row, column=8, value=(scenario_id or "N/A")[:255])
            issue_row += 1

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def generate_audit_excel(audit_id: int, db: Session) -> Tuple[io.BytesIO, str]:
    """
    Load audit and scenarios by audit_id, build export data, and return
    (xlsx buffer, suggested filename).

    Raises:
        ValueError: If audit or scenarios not found (caller should map to 404).
    """
    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if not audit:
        raise ValueError("Audit not found")

    statement = (
        select(AnalyticsPresenceScenarioDB)
        .where(AnalyticsPresenceScenarioDB.audit_id == audit_id)
        .order_by(AnalyticsPresenceScenarioDB.id)
    )
    scenarios = list(db.exec(statement).all())

    export_data = build_export_data(audit, scenarios)
    buffer = write_xlsx_to_buffer(export_data)

    # Suggested filename: audit-{host}-{date}.xlsx
    try:
        from urllib.parse import urlparse
        parsed = urlparse(audit.url or "https://site.example")
        host = (parsed.netloc or "site").replace(".", "-")[:50]
    except Exception:
        host = "audit"
    date_str = datetime.utcnow().strftime("%Y-%m-%d")
    filename = f"audit-{host}-{date_str}.xlsx"
    return buffer, filename
