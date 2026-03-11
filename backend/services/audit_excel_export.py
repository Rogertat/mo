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
    evidence_summary = audit.evidence_summary or {}
    total_pages_scanned = evidence_summary.get("total_pages_scanned") or 0
    total_issues_found = evidence_summary.get("total_issues_found") or 0

    pages_by_url = _get_pages_by_url(scenarios, audit.url or "")
    analyzed_urls = sorted(pages_by_url.keys())

    # Summary rows for Excel
    generated = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    header = {
        "title": "ANALYTICS AUDIT REPORT",
        "generated": generated,
        "url": audit.url or "N/A",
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
    }


def write_xlsx_to_buffer(export_data: Dict[str, Any]) -> io.BytesIO:
    """
    Write export data to an Excel workbook (Summary + Page Results sheets).
    Returns a BytesIO buffer containing the .xlsx file.
    """
    wb = Workbook()
    header = export_data["header"]
    summary = export_data["summary"]
    pages_by_url = export_data["pages_by_url"]
    analyzed_urls = export_data["analyzed_urls"]

    # ----- Sheet 1: Summary -----
    ws_summary = wb.active
    ws_summary.title = "Summary"
    summary_data = [
        [header["title"]],
        ["Generated:", header["generated"]],
        ["URL:", header["url"]],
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
    page_headers = ["Page URL", "Scenario ID", "Scenario Title", "Status", "Details", "Recommendation"]
    row_num = 1
    for col_idx, h in enumerate(page_headers, start=1):
        ws_pages.cell(row=row_num, column=col_idx, value=h)
    row_num += 1

    for url_index, url in enumerate(analyzed_urls):
        scenarios_list = pages_by_url[url]
        ws_pages.cell(row=row_num, column=1, value=f"URL {url_index + 1}: {url}")
        row_num += 1
        for scenario, _ in scenarios_list:
            ws_pages.cell(row=row_num, column=1, value=url)
            ws_pages.cell(row=row_num, column=2, value=scenario.scenario_id or "N/A")
            ws_pages.cell(row=row_num, column=3, value=(scenario.scenario_title or "")[:255])
            ws_pages.cell(row=row_num, column=4, value=scenario.status or "UNKNOWN")
            ws_pages.cell(row=row_num, column=5, value=(scenario.details or "")[:1000])
            ws_pages.cell(row=row_num, column=6, value=(scenario.recommendation or "")[:1000])
            row_num += 1
        row_num += 1  # empty row between URL groups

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
        .order_by(AnalyticsPresenceScenarioDB.scenario_id)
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
