"""Phase 06 — structured correlation logs for Celery scan workers.

Workers always use ``execution_source=Celery``. Correlation fields
(``schedule_id``, ``enqueue_trigger``, ``scan_type``, ``platforms``) are
read from the Website Audit Results ``technical_details`` stamp (Phase 01)
so Manual / Scheduled / Run Now context survives enqueue.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence

from core.jobs.audit_enqueue_contract import (
    build_audit_trace_context,
    log_audit_trace,
)

logger = logging.getLogger(__name__)

WORKER_EXECUTION_SOURCE = "Celery"

# Durable pipeline hops — grep: ``audit_trace event=hop_``
HOP_CLAIM = "hop_claim"
HOP_ENQUEUE = "hop_enqueue"
HOP_LEASE = "hop_lease"
HOP_COMPLETE = "hop_complete"
HOP_FAIL = "hop_fail"
HOP_AGGREGATE_DISPATCH = "hop_aggregate_dispatch"
HOP_AGGREGATE = "hop_aggregate"

PIPELINE_HOPS = (
    HOP_CLAIM,
    HOP_ENQUEUE,
    HOP_LEASE,
    HOP_COMPLETE,
    HOP_FAIL,
    HOP_AGGREGATE_DISPATCH,
    HOP_AGGREGATE,
)

# Keys that progress / phase stamps must never drop from technical_details.
CORRELATION_TECH_KEYS = (
    "schedule_id",
    "celery_task_id",
    "enqueue_trigger",
    "scan_type",
    "platforms",
    "audit_type",
    "scheduled",
    "durable_orchestration",
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def load_audit_worker_meta(
    *,
    audit_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Load correlation fields from the audit row (best-effort, never raises)."""
    meta: Dict[str, Any] = {}
    if not audit_id and not audit_session_id:
        return meta
    try:
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = None
            if audit_id:
                audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
            if audit is None and audit_session_id:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is None:
                return meta
            tech = dict(getattr(audit, "technical_details", None) or {})
            platforms = tech.get("platforms") or []
            if isinstance(platforms, list):
                platforms = [str(p) for p in platforms if str(p).strip()]
            else:
                platforms = []
            platform = (
                (platforms[0] if platforms else None)
                or str(tech.get("audit_type") or getattr(audit, "audit_type", "") or "")
                .strip()
                or None
            )
            meta = {
                "project_id": _optional_int(getattr(audit, "project_id", None)),
                "schedule_id": _optional_int(tech.get("schedule_id")),
                "trigger": str(tech.get("enqueue_trigger") or "").strip() or None,
                "scan_type": str(tech.get("scan_type") or "").strip() or None,
                "platform": platform,
                "platforms": platforms,
            }
            return {k: v for k, v in meta.items() if v is not None and v != []}
    except Exception as exc:
        logger.debug(
            "worker meta load skipped audit_id=%s session=%s: %s",
            audit_id,
            audit_session_id,
            exc,
        )
        return {}


def resolve_platform(platforms: Optional[Sequence[str]], meta: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Pick canonical platform from task kwargs or loaded meta."""
    if platforms:
        for item in platforms:
            text = str(item or "").strip()
            if text:
                return text
    if meta:
        return meta.get("platform")
    return None


def worker_trace(
    *,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    task_id: Optional[str] = None,
    platform: Optional[str] = None,
    scan_type: Optional[str] = None,
    schedule_id: Optional[int] = None,
    project_id: Optional[int] = None,
    trigger: Optional[str] = None,
    status: Optional[str] = None,
    page_url: Optional[str] = None,
    page_status: Optional[str] = None,
    error: Optional[str] = None,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build worker correlation context with ``execution_source=Celery``."""
    loaded = meta or {}
    return build_audit_trace_context(
        project_id=project_id if project_id is not None else loaded.get("project_id"),
        schedule_id=schedule_id if schedule_id is not None else loaded.get("schedule_id"),
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=platform or loaded.get("platform"),
        scan_type=scan_type or loaded.get("scan_type"),
        trigger=trigger or loaded.get("trigger"),
        execution_source=WORKER_EXECUTION_SOURCE,
        operation="update",
        status=status,
        started_at=started_at,
        completed_at=completed_at,
        page_url=page_url,
        page_status=page_status,
        result_id=audit_id,
        error=error,
    )


def log_task_started(
    *,
    audit_session_id: str,
    audit_id: int,
    task_id: Optional[str],
    platforms: Optional[Sequence[str]] = None,
    scan_type: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Emit ``task_started`` at Celery task entry."""
    loaded = meta if meta is not None else load_audit_worker_meta(
        audit_id=audit_id, audit_session_id=audit_session_id
    )
    trace = worker_trace(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=resolve_platform(platforms, loaded),
        scan_type=scan_type,
        status="started",
        started_at=_utc_now_iso(),
        meta=loaded,
    )
    log_audit_trace("task_started", trace)
    return loaded


def log_page_event(
    event: str,
    *,
    audit_session_id: str,
    audit_id: int,
    task_id: Optional[str],
    page_url: str,
    page_status: str,
    platforms: Optional[Sequence[str]] = None,
    scan_type: Optional[str] = None,
    error: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
    level: int = logging.INFO,
) -> None:
    """Emit ``page_started`` / ``page_completed`` / ``page_failed``."""
    loaded = meta or {}
    trace = worker_trace(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=resolve_platform(platforms, loaded),
        scan_type=scan_type or loaded.get("scan_type"),
        status=page_status,
        page_url=page_url,
        page_status=page_status,
        error=error,
        meta=loaded,
        completed_at=_utc_now_iso() if page_status in {"passed", "failed", "completed"} else None,
    )
    log_audit_trace(event, trace, level=level)


def log_pipeline_hop(
    hop: str,
    *,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    task_id: Optional[str] = None,
    platforms: Optional[Sequence[str]] = None,
    scan_type: Optional[str] = None,
    schedule_id: Optional[int] = None,
    project_id: Optional[int] = None,
    trigger: Optional[str] = None,
    status: Optional[str] = None,
    page_url: Optional[str] = None,
    page_status: Optional[str] = None,
    error: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
    execution_source: Optional[str] = None,
    extras: Optional[Dict[str, Any]] = None,
    level: int = logging.INFO,
) -> None:
    """Emit one greppable pipeline hop (``hop_claim`` … ``hop_aggregate``).

    Best-effort: never raises. ``extras`` holds hop-specific scalars
    (``page_id``, ``lease_token``, ``queue``, ``reason``, ``attempt``).
    """
    try:
        loaded = meta or {}
        hop_name = str(hop or "").strip() or "hop_unknown"
        trace = worker_trace(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            task_id=task_id,
            platform=resolve_platform(platforms, loaded),
            scan_type=scan_type or loaded.get("scan_type"),
            schedule_id=schedule_id if schedule_id is not None else loaded.get("schedule_id"),
            project_id=project_id if project_id is not None else loaded.get("project_id"),
            trigger=trigger or loaded.get("trigger"),
            status=status or hop_name,
            page_url=page_url,
            page_status=page_status,
            error=error,
            meta=loaded,
        )
        if execution_source:
            trace["execution_source"] = execution_source
        trace["hop"] = hop_name
        if extras:
            for key, value in extras.items():
                if value is None or key in trace:
                    continue
                if isinstance(value, (bool, int, float)):
                    trace[key] = value
                elif isinstance(value, str) and len(value) <= 256:
                    trace[key] = value
        log_audit_trace(hop_name, trace, level=level)
    except Exception as exc:
        logger.debug("pipeline hop log skipped hop=%s: %s", hop, exc)


def log_platform_scan_result(
    *,
    platform: str,
    status: str,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    task_id: Optional[str] = None,
    scan_type: Optional[str] = None,
    summary: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    level: int = logging.INFO,
) -> None:
    """Emit ``platform_scan_result`` with compact summary metrics (no payloads)."""
    loaded = meta or {}
    trace = worker_trace(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=platform,
        scan_type=scan_type or loaded.get("scan_type"),
        status=status,
        meta=loaded,
        completed_at=_utc_now_iso(),
    )
    if summary:
        compact = _compact_summary(summary)
        if compact:
            trace = {**trace, "summary": compact}
    log_audit_trace("platform_scan_result", trace, level=level)


_SUMMARY_BLOCKED_KEYS = frozenset(
    {
        "body",
        "html",
        "payload",
        "content",
        "raw",
        "scenarios",
        "inventory",
        "signals",
        "nested",
    }
)


def _compact_summary(summary: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only small scalar metrics — never HTML/payload dumps."""
    compact: Dict[str, Any] = {}
    for key, value in summary.items():
        if value is None or key in _SUMMARY_BLOCKED_KEYS:
            continue
        if isinstance(value, bool):
            compact[key] = value
        elif isinstance(value, (int, float)):
            compact[key] = value
        elif isinstance(value, str) and len(value) <= 64 and "<" not in value:
            compact[key] = value
    return compact


def log_task_finished_handoff(
    *,
    audit_session_id: str,
    audit_id: int,
    task_id: Optional[str] = None,
    status: str,
    platforms: Optional[Sequence[str]] = None,
    scan_type: Optional[str] = None,
    error: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
    level: Optional[int] = None,
) -> None:
    """Emit ``task_finished_handoff`` (``aggregating`` or ``failed``)."""
    loaded = meta or {}
    handoff_status = str(status or "").strip().lower() or "failed"
    if handoff_status not in {"aggregating", "failed"}:
        handoff_status = "failed" if "fail" in handoff_status else "aggregating"
    log_level = level if level is not None else (
        logging.ERROR if handoff_status == "failed" else logging.INFO
    )
    trace = worker_trace(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=resolve_platform(platforms, loaded),
        scan_type=scan_type or loaded.get("scan_type"),
        status=handoff_status,
        error=error,
        meta=loaded,
        completed_at=_utc_now_iso(),
    )
    log_audit_trace("task_finished_handoff", trace, level=log_level)


def summarize_page_collection(collection: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Compact metrics for platform_scan_result from CDP collection."""
    data = collection or {}
    return {
        "mode": data.get("mode"),
        "scenario_count": data.get("scenario_count"),
        "passed_count": data.get("passed_count"),
        "failed_count": data.get("failed_count"),
        "ok": bool(data.get("ok", True)),
        "blocked_reason": data.get("blocked_reason"),
    }


def summarize_tag_parse(
    *,
    platform: str,
    launch_parse: Any = None,
    gtm_parse: Any = None,
    aep_parse: Any = None,
) -> Dict[str, Any]:
    """Compact parse metrics for tag-scan platform_scan_result."""
    summary: Dict[str, Any] = {"platform": platform}
    if platform == "launch" and launch_parse is not None:
        summary["parse_status"] = getattr(launch_parse, "parse_status", None)
        summary["rule_count"] = len(getattr(launch_parse, "rule_details", None) or [])
    elif platform == "gtm" and gtm_parse is not None:
        summary["parse_status"] = getattr(gtm_parse, "parse_status", None)
        summary["tag_count"] = len(getattr(gtm_parse, "tags", None) or [])
    elif platform == "aep" and aep_parse is not None:
        summary["parse_status"] = getattr(aep_parse, "parse_status", None)
        summary["deployment_pattern"] = getattr(aep_parse, "deployment_pattern", None)
        summary["event_marker_count"] = len(
            getattr(aep_parse, "event_markers", None) or []
        )
    else:
        summary["parse_status"] = "missing"
    return summary


def preserve_correlation_keys(
    technical: Dict[str, Any],
    previous: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Re-apply correlation keys from ``previous`` if a writer dropped them."""
    if not previous:
        return technical
    out = dict(technical or {})
    for key in CORRELATION_TECH_KEYS:
        if key not in out and key in previous and previous[key] is not None:
            out[key] = previous[key]
    return out
