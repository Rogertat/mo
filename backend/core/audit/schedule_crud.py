"""Phase 03 — schedule CRUD validation, next_run_at, and structured logs.

Soft-delete contract
--------------------
Deleting / stopping a schedule sets ``is_active=False`` (UPDATE). Historical
Website Audit Results (``analytics_presence_audits``) are never deleted by
schedule deactivate. An optional ``DELETE /api/audit-schedules/{id}`` alias
performs the same soft-delete.

Null ``scan_type`` backfill
--------------------------
Legacy ``audit_schedules.scan_type`` rows may still be NULL (column added
nullable). New creates require ``tag_scan|page_scan|deep_scan``. Updates must
not clear ``scan_type``. Data migration / backfill of legacy nulls is deferred
(operators can PATCH each row with an explicit scan_type); Beat/Run Now paths
should treat missing scan_type as legacy (Phase 04/05).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from core.audit.scan_types import VALID_SCAN_TYPES
from core.jobs.audit_enqueue_contract import (
    build_audit_trace_context,
    log_audit_trace,
)
from models.base import utc_now

_SCAN_TYPE_CHOICES = ", ".join(sorted(VALID_SCAN_TYPES))


def require_schedule_scan_type(raw: Optional[str]) -> str:
    """Require and normalize ``scan_type`` for schedule create."""
    normalized = str(raw or "").strip().lower()
    if not normalized:
        raise ValueError(
            f"scan_type is required and must be one of: {_SCAN_TYPE_CHOICES}"
        )
    if normalized not in VALID_SCAN_TYPES:
        raise ValueError(
            f"Unsupported scan_type '{normalized}'. Expected one of: {_SCAN_TYPE_CHOICES}"
        )
    return normalized


def normalize_scan_type_for_update(raw: Optional[str]) -> str:
    """Normalize a provided update value; reject clearing or invalid values."""
    if raw is None:
        raise ValueError(
            f"scan_type cannot be cleared; provide one of: {_SCAN_TYPE_CHOICES}"
        )
    normalized = str(raw).strip().lower()
    if not normalized:
        raise ValueError(
            f"scan_type cannot be cleared; provide one of: {_SCAN_TYPE_CHOICES}"
        )
    if normalized not in VALID_SCAN_TYPES:
        raise ValueError(
            f"Unsupported scan_type '{normalized}'. Expected one of: {_SCAN_TYPE_CHOICES}"
        )
    return normalized


def compute_create_next_run_at(
    *,
    schedule_type: str,
    run_at: Optional[datetime],
    now: Optional[datetime] = None,
) -> Optional[datetime]:
    """Compute ``next_run_at`` for a new schedule row."""
    if schedule_type == "interval_days":
        return run_at or (now or utc_now())
    return run_at


def compute_update_next_run_at(
    *,
    schedule_type: str,
    is_active: bool,
    run_at: Optional[datetime],
    interval_days: Optional[int],
    existing_next_run_at: Optional[datetime] = None,
    now: Optional[datetime] = None,
) -> Optional[datetime]:
    """Recalculate ``next_run_at`` after timing / active-flag changes."""
    if schedule_type == "once":
        if not run_at:
            raise ValueError("run_at is required for once schedule")
        return run_at if is_active else None
    if not interval_days or interval_days < 1:
        raise ValueError("interval_days must be >= 1 for interval_days schedule")
    return run_at or existing_next_run_at or (now or utc_now())


def serialize_schedule_detail(schedule: Any) -> Dict[str, Any]:
    """Shared create/update/delete response payload."""
    return {
        "id": schedule.id,
        "project_id": schedule.project_id,
        "target_url": schedule.target_url,
        "target_urls": schedule.target_urls_json or [],
        "audit_type": schedule.audit_type,
        "audit_depth": schedule.audit_depth,
        "scan_type": getattr(schedule, "scan_type", None),
        "interaction_scope": getattr(schedule, "interaction_scope", None) or [],
        "schedule_type": schedule.schedule_type,
        "run_at": schedule.run_at.isoformat() if schedule.run_at else None,
        "interval_days": schedule.interval_days,
        "next_run_at": schedule.next_run_at.isoformat() if schedule.next_run_at else None,
        "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        "last_status": schedule.last_status,
        "last_audit_session_id": getattr(schedule, "last_audit_session_id", None),
        "is_active": schedule.is_active,
        "created_date": (
            schedule.created_date.isoformat() if getattr(schedule, "created_date", None) else None
        ),
        "updated_date": (
            schedule.updated_date.isoformat() if getattr(schedule, "updated_date", None) else None
        ),
    }


def log_schedule_crud(
    event: str,
    *,
    operation: str,
    schedule_id: Optional[int] = None,
    project_id: Optional[int] = None,
    platform: Optional[str] = None,
    scan_type: Optional[str] = None,
    status: Optional[str] = None,
    database_operation: Optional[str] = None,
    execution_source: str = "UI",
    changed_fields: Optional[Iterable[str]] = None,
    next_run_at: Optional[Any] = None,
    count: Optional[int] = None,
) -> Dict[str, Any]:
    """Emit Phase 03 schedule CRUD structured logs via the Phase 01 helper."""
    trace = build_audit_trace_context(
        project_id=project_id,
        schedule_id=schedule_id,
        platform=platform,
        scan_type=scan_type,
        operation=operation,
        status=status,
        database_operation=database_operation,
        execution_source=execution_source,
    )
    if changed_fields is not None:
        fields: List[str] = [str(f) for f in changed_fields if f]
        if fields:
            trace["changed_fields"] = fields
    if next_run_at is not None:
        if hasattr(next_run_at, "isoformat"):
            trace["next_run_at"] = next_run_at.isoformat()
        else:
            trace["next_run_at"] = next_run_at
    if count is not None:
        trace["count"] = count
    log_audit_trace(event, trace)
    return trace


def summarize_schedule_updates(
    *,
    before: Dict[str, Any],
    after: Dict[str, Any],
) -> List[str]:
    """Return field names that changed between two schedule snapshots."""
    keys = (
        "target_url",
        "target_urls",
        "audit_type",
        "audit_depth",
        "scan_type",
        "interaction_scope",
        "schedule_type",
        "run_at",
        "interval_days",
        "is_active",
        "next_run_at",
        "last_status",
    )
    changed: List[str] = []
    for key in keys:
        if before.get(key) != after.get(key):
            changed.append(key)
    return changed
