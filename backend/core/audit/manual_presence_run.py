"""Phase 02 — Manual / Diagnose full-audit create + correlation helpers.

Used by ``POST /api/analytics-presence-audit/run`` so every Manual and Diagnose
full audit: validates → INSERT Website Audit Results (RUNNING) → enqueue-or-fail
(Phase 01) with consistent ``technical_details`` stamps and structured logs.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlmodel import Session

from core.audit.scan_types import resolve_page_scan_urls, resolve_scan_type
from core.jobs.audit_enqueue_contract import (
    build_audit_trace_context,
    execution_source_for_trigger,
    log_audit_trace,
)
from core.jobs.enqueue_scan import TRIGGER_MANUAL
from models import AnalyticsPresenceAuditDB
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def payload_summary_for_log(request: AnalyticsPresenceAuditRequest) -> Dict[str, Any]:
    """Compact, non-PII-heavy summary for api_scan_received logs."""
    platforms = list(getattr(request, "audit_types", None) or [])
    if not platforms:
        audit_type = getattr(request, "audit_type", None)
        platforms = [audit_type] if audit_type else []
    urls = list(getattr(request, "urls", None) or [])
    return {
        "project_id": getattr(request, "project_id", None),
        "platforms": platforms,
        "scan_type": resolve_scan_type(request),
        "audit_depth": getattr(request, "audit_depth", None),
        "url_count": len(urls) if urls else (1 if getattr(request, "url", None) else 0),
        "has_interaction_scope": bool(getattr(request, "interaction_scope", None)),
        "discovery_mode": getattr(request, "discovery_mode", None),
    }


def log_api_scan_received(request: AnalyticsPresenceAuditRequest) -> None:
    summary = payload_summary_for_log(request)
    log_audit_trace(
        "api_scan_received",
        build_audit_trace_context(
            project_id=int(summary["project_id"] or 0) or None,
            platform=summary["platforms"][0] if summary["platforms"] else None,
            scan_type=summary.get("scan_type"),
            trigger=TRIGGER_MANUAL,
            operation="create",
            status="received",
            execution_source="UI",
        )
        | {"payload_summary": summary},
    )


def log_validation_result(
    request: AnalyticsPresenceAuditRequest,
    *,
    status: str,
    error: Optional[str] = None,
) -> None:
    platforms = list(getattr(request, "audit_types", None) or [])
    log_audit_trace(
        "validation_result",
        build_audit_trace_context(
            project_id=int(getattr(request, "project_id", 0) or 0) or None,
            platform=platforms[0] if platforms else getattr(request, "audit_type", None),
            scan_type=resolve_scan_type(request),
            trigger=TRIGGER_MANUAL,
            operation="create",
            status=status,
            error=error,
            execution_source="UI",
        ),
        level=logging.WARNING if status == "rejected" else logging.INFO,
    )


def validate_manual_run(
    request: AnalyticsPresenceAuditRequest,
) -> Tuple[List[str], str]:
    """Validate Manual/Diagnose run inputs; return (platforms, primary_url).

    Raises ``ValueError`` on rejection after emitting validation_result.
    Controllers should map that to HTTP 400.
    """
    effective_platforms = [str(p).strip() for p in (request.audit_types or []) if str(p).strip()]
    if not effective_platforms:
        error = "At least one audit platform is required"
        log_validation_result(request, status="rejected", error=error)
        raise ValueError(error)

    try:
        urls = resolve_page_scan_urls(request)
        if not urls:
            raise ValueError("A target URL is required to start the audit")
        primary_url = urls[0]
    except ValueError as exc:
        error = str(exc) or "Invalid audit URL"
        log_validation_result(request, status="rejected", error=error)
        raise ValueError(error) from exc

    log_validation_result(request, status="ok")
    return effective_platforms, primary_url


def build_presence_audit_technical_details(
    request: AnalyticsPresenceAuditRequest,
    *,
    platform: str,
    audit_group_id: Optional[str] = None,
    audit_types_requested: Optional[List[str]] = None,
    trigger: str = TRIGGER_MANUAL,
    schedule_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Initial technical_details for a Manual / Run Now Website Audit Results row."""
    from core.audit.scan_types import resolve_effective_audit_depth

    enqueue_trigger = str(trigger or TRIGGER_MANUAL).strip().lower() or TRIGGER_MANUAL
    requested_urls = resolve_page_scan_urls(request)
    details: Dict[str, Any] = {
        "requested_urls": requested_urls,
        "audit_type": platform,
        "platforms": [platform],
        "enqueue_trigger": enqueue_trigger,
        "multi_url_analysis": len(requested_urls) > 1,
        "audit_depth_requested": resolve_effective_audit_depth(request),
        "interaction_scope": request.interaction_scope,
        "show_infrastructure_issues": request.show_infrastructure_issues,
        "discovery_mode": request.discovery_mode,
    }
    mode = str(getattr(request, "interaction_scope_mode", None) or "").strip().lower()
    if mode:
        details["interaction_scope_mode"] = mode
    tier_keys = getattr(request, "interaction_scope_tier_keys", None)
    if isinstance(tier_keys, list) and tier_keys:
        details["interaction_scope_tier_keys"] = [
            str(key).strip() for key in tier_keys if str(key).strip()
        ]
    by_tier = getattr(request, "interaction_scope_by_tier", None)
    if isinstance(by_tier, dict) and by_tier:
        details["interaction_scope_by_tier"] = {
            str(tier).strip(): [
                str(key).strip() for key in (keys or []) if str(key).strip()
            ]
            for tier, keys in by_tier.items()
            if str(tier).strip()
        }
    scan_type_value = resolve_scan_type(request)
    if scan_type_value:
        details["scan_type"] = scan_type_value
    if audit_group_id:
        details["audit_group_id"] = audit_group_id
    if audit_types_requested:
        details["audit_types_requested"] = audit_types_requested
    if schedule_id is not None:
        details["schedule_id"] = int(schedule_id)
        # Schedule-linked (Run Now / scheduled) so stuck recovery can see the row.
        details["scheduled"] = True
    return details


def insert_running_presence_audit(
    db: Session,
    *,
    request: AnalyticsPresenceAuditRequest,
    platform: str,
    audit_session_id: str,
    primary_url: str,
    audit_group_id: Optional[str],
    audit_types_requested: Optional[List[str]],
    trigger: str = TRIGGER_MANUAL,
    schedule_id: Optional[int] = None,
) -> AnalyticsPresenceAuditDB:
    """INSERT a RUNNING Website Audit Results row and log db_audit_created."""
    enqueue_trigger = str(trigger or TRIGGER_MANUAL).strip().lower() or TRIGGER_MANUAL
    technical_details = build_presence_audit_technical_details(
        request,
        platform=platform,
        audit_group_id=audit_group_id,
        audit_types_requested=audit_types_requested,
        trigger=enqueue_trigger,
        schedule_id=schedule_id,
    )
    audit_record = AnalyticsPresenceAuditDB(
        audit_session_id=audit_session_id,
        project_id=request.project_id,
        url=primary_url,
        overall_status="RUNNING",
        health_score=0,
        total_scenarios=0,
        passed_scenarios=0,
        failed_scenarios=0,
        warning_scenarios=0,
        recommendations=["Audit in progress..."],
        technical_details=technical_details,
        interaction_scope=request.interaction_scope,
        show_infrastructure_issues=request.show_infrastructure_issues,
        audit_group_id=audit_group_id,
    )
    from core.audit.scan_types import resolve_planned_progress_url_total

    planned_urls = resolve_planned_progress_url_total(request, technical_details)
    if planned_urls is not None and planned_urls > 0:
        audit_record.evidence_summary = {
            "total_urls": int(planned_urls),
            "completed_urls": 0,
        }
    db.add(audit_record)
    db.commit()
    db.refresh(audit_record)

    log_audit_trace(
        "db_audit_created",
        build_audit_trace_context(
            project_id=request.project_id,
            schedule_id=schedule_id,
            audit_session_id=audit_session_id,
            audit_id=audit_record.id,
            platform=platform,
            scan_type=technical_details.get("scan_type"),
            trigger=enqueue_trigger,
            operation="create",
            status="RUNNING",
            result_id=audit_record.id,
            database_operation="INSERT",
            execution_source=execution_source_for_trigger(enqueue_trigger),
        )
        | ({"audit_group_id": audit_group_id} if audit_group_id else {}),
    )
    return audit_record
