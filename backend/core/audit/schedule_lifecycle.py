"""Phase 05 — Run Now linking + once-schedule lifecycle + terminal writeback.

Once-lifecycle strategy (Option A)
---------------------------------
Claim advances ``next_run_at`` (to ``None`` for once) but **does not**
deactivate. After a successful trigger, once schedules are deactivated.
On ``trigger_failed``, ``next_run_at`` is restored to ``utc_now()`` so Beat
can retry while the row stays active — never permanently stranded by a
claim-time deactivate.

Phase 08: cap once ``trigger_failed`` re-arms via
``AUDIT_ONCE_TRIGGER_FAILED_MAX_REARMS`` (default 3) to prevent infinite loops.

Run Now stamps ``scheduled=True`` + ``schedule_id`` + ``enqueue_trigger=run_now``
so stuck recovery (which keys on ``technical_details.scheduled`` + ``schedule_id``)
can see Run Now audits the same way as Beat-fired ones.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Mapping, Optional

from sqlmodel import Session

from core.jobs.audit_enqueue_contract import (
    build_audit_trace_context,
    log_audit_trace,
)
from core.jobs.enqueue_scan import TRIGGER_RUN_NOW, TRIGGER_SCHEDULED
from models import AuditScheduleDB, utc_now

logger = logging.getLogger(__name__)

_IN_FLIGHT_SCHEDULE_STATUSES = frozenset(
    {"triggered", "manual_triggered", "running", "triggering"}
)


def once_trigger_failed_max_rearms() -> int:
    return max(1, int(os.getenv("AUDIT_ONCE_TRIGGER_FAILED_MAX_REARMS", "3")))


def parse_once_trigger_failed_rearm_count(status: Optional[str]) -> int:
    """Extract consecutive trigger_failed re-arm count from last_status."""
    text = str(status or "").strip().lower()
    if text.startswith("trigger_failed_rearm_"):
        try:
            return max(0, int(text.rsplit("_", 1)[-1]))
        except ValueError:
            return 1
    if text == "trigger_failed":
        return 1
    if text == "trigger_failed_exhausted":
        return once_trigger_failed_max_rearms() + 1
    return 0


def audit_looks_like_engine_crash(audit: Any) -> bool:
    """True when FAIL means scheduler/engine abort, not audit findings."""
    total = int(getattr(audit, "total_scenarios", 0) or 0)
    failed = int(getattr(audit, "failed_scenarios", 0) or 0)
    tech = getattr(audit, "technical_details", None) or {}
    if not isinstance(tech, dict):
        tech = {}

    if tech.get("background_failure") or tech.get("stuck_recovered"):
        return True
    if tech.get("cancelled_during_run"):
        return True

    recommendations = getattr(audit, "recommendations", None) or []
    if isinstance(recommendations, list):
        for item in recommendations:
            text = str(item or "").strip().lower()
            if text.startswith("audit failed:") or "background audit failed" in text:
                return True

    validation = (
        tech.get("validation_summary")
        if isinstance(tech.get("validation_summary"), dict)
        else {}
    )
    outcomes = tech.get("page_scan_outcomes")
    has_outcomes = isinstance(outcomes, list) and len(outcomes) > 0
    collected = sum(
        int((row or {}).get("scenario_count") or 0)
        for row in (outcomes or [])
        if isinstance(row, dict)
    )

    if total <= 0 and failed <= 0 and collected <= 0 and not has_outcomes:
        reason = str(validation.get("reason") or "").strip().lower()
        if reason in {"no_runtime_evidence", "validation_not_run", ""}:
            return True
        if not validation:
            return True

    return False


def normalize_schedule_audit_status(
    overall_status: Optional[str],
    audit: Any = None,
) -> Optional[str]:
    """Map Website Audit Results overall_status → schedule last_status."""
    status_value = str(overall_status or "").strip().upper()
    if not status_value:
        return None
    if status_value in {
        "RUNNING",
        "IN_PROGRESS",
        "IN PROGRESS",
        "QUEUED",
        "STARTED",
        "PENDING",
    }:
        return "running"
    if status_value in {"FAILED", "FAIL", "ERROR"}:
        if audit is not None and not audit_looks_like_engine_crash(audit):
            return "completed"
        return "failed"
    if status_value in {"CANCELLED", "CANCELED"}:
        return "cancelled"
    if status_value in {
        "COMPLETED",
        "PASS",
        "WARN",
        "GOOD",
        "POOR",
        "EXCELLENT",
        "FAIR",
        "CRITICAL",
        "SUCCESS",
        "ISSUES_FOUND",
    }:
        return "completed"
    return None


def resolve_presence_run_link(
    response: Any,
) -> Dict[str, Any]:
    """Extract session/group ids from single- or multi-platform run responses.

    Multi-platform responses have no top-level ``audit_session_id``; link the
    first platform slot so ``last_audit_session_id`` always points at a real
    Website Audit Results row.
    """
    platforms = getattr(response, "platforms", None)
    if platforms is not None and not hasattr(response, "audit_session_id"):
        slots = list(platforms or [])
        first = slots[0] if slots else None
        return {
            "audit_session_id": getattr(first, "audit_session_id", None) if first else None,
            "audit_id": getattr(first, "audit_id", None) if first else None,
            "audit_group_id": getattr(response, "audit_group_id", None),
            "status": getattr(first, "status", None) if first else None,
            "multi_platform": True,
            "platform_count": len(slots),
        }
    return {
        "audit_session_id": getattr(response, "audit_session_id", None),
        "audit_id": getattr(response, "audit_id", None),
        "audit_group_id": None,
        "status": getattr(response, "status", None),
        "multi_platform": False,
        "platform_count": 1,
    }


def apply_once_lifecycle_after_trigger(
    schedule: AuditScheduleDB,
    *,
    trigger_ok: bool,
    from_status: Optional[str] = None,
) -> None:
    """Option A: deactivate once only after success; restore due time on failure.

    Phase 08: re-arm on ``trigger_failed`` is capped; after the max the once
    schedule is deactivated with ``last_status=trigger_failed_exhausted``.
    """
    if str(getattr(schedule, "schedule_type", "") or "").strip().lower() != "once":
        return

    schedule_id = getattr(schedule, "id", None)
    prior = str(from_status or "triggering").strip() or "triggering"

    if trigger_ok:
        if getattr(schedule, "is_active", True):
            schedule.is_active = False
            log_audit_trace(
                "schedule_lifecycle",
                build_audit_trace_context(
                    schedule_id=schedule_id,
                    project_id=getattr(schedule, "project_id", None),
                    audit_session_id=getattr(schedule, "last_audit_session_id", None),
                    trigger=TRIGGER_SCHEDULED,
                    execution_source="scheduler",
                    operation="update",
                    status="deactivated_after_trigger",
                    database_operation="UPDATE",
                )
                | {
                    "from_status": prior,
                    "to_status": "triggered",
                    "once_lifecycle": "deactivate_after_success",
                },
            )
        return

    # Failure recovery: re-arm with cap to avoid infinite Beat loops.
    rearm_count = parse_once_trigger_failed_rearm_count(prior) + 1
    max_rearms = once_trigger_failed_max_rearms()
    if rearm_count > max_rearms:
        schedule.is_active = False
        schedule.next_run_at = None
        schedule.last_status = "trigger_failed_exhausted"
        log_audit_trace(
            "schedule_lifecycle",
            build_audit_trace_context(
                schedule_id=schedule_id,
                project_id=getattr(schedule, "project_id", None),
                audit_session_id=getattr(schedule, "last_audit_session_id", None),
                trigger=TRIGGER_SCHEDULED,
                execution_source="scheduler",
                operation="update",
                status="trigger_failed_exhausted",
                database_operation="UPDATE",
                error="trigger_failed_rearm_cap",
            )
            | {
                "from_status": prior,
                "to_status": "trigger_failed_exhausted",
                "once_lifecycle": "exhaust_trigger_failed_rearms",
                "rearm_count": rearm_count,
                "max_rearms": max_rearms,
                "is_active": False,
            },
            level=logging.ERROR,
        )
        return

    if getattr(schedule, "next_run_at", None) is None:
        schedule.next_run_at = utc_now()
    if not getattr(schedule, "is_active", False):
        schedule.is_active = True
    schedule.last_status = f"trigger_failed_rearm_{rearm_count}"
    log_audit_trace(
        "schedule_lifecycle",
        build_audit_trace_context(
            schedule_id=schedule_id,
            project_id=getattr(schedule, "project_id", None),
            audit_session_id=getattr(schedule, "last_audit_session_id", None),
            trigger=TRIGGER_SCHEDULED,
            execution_source="scheduler",
            operation="update",
            status="rearmed_after_trigger_failed",
            database_operation="UPDATE",
            error="trigger_failed",
        )
        | {
            "from_status": prior,
            "to_status": schedule.last_status,
            "once_lifecycle": "restore_next_run_on_failure",
            "rearm_count": rearm_count,
            "max_rearms": max_rearms,
            "is_active": bool(schedule.is_active),
        },
        level=logging.WARNING,
    )


def writeback_schedule_terminal_status(
    *,
    schedule_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    overall_status: Optional[str] = None,
    audit: Any = None,
    session: Optional[Session] = None,
) -> bool:
    """Update schedule ``last_status`` when a stamped schedule-linked audit finishes.

    Single writeback helper for finish / terminal-failure paths (Phase 05 owns
    schedule status; Phase 07 should call this rather than duplicating).
    """
    sid = int(schedule_id) if schedule_id is not None else None
    session_key = str(audit_session_id or "").strip() or None

    if audit is not None and sid is None:
        tech = getattr(audit, "technical_details", None) or {}
        if isinstance(tech, dict) and tech.get("schedule_id") is not None:
            try:
                sid = int(tech.get("schedule_id"))
            except (TypeError, ValueError):
                sid = None
        if not session_key:
            session_key = str(getattr(audit, "audit_session_id", None) or "").strip() or None
        if overall_status is None:
            overall_status = getattr(audit, "overall_status", None)

    if sid is None:
        return False

    mapped = normalize_schedule_audit_status(overall_status, audit)
    if mapped not in {"completed", "failed", "cancelled"}:
        return False

    try:
        if session is not None:
            return _writeback_on_session(
                session,
                sid=sid,
                session_key=session_key,
                mapped=mapped,
                overall_status=overall_status,
            )
        from database import get_db_session

        with get_db_session() as db:
            return _writeback_on_session(
                db,
                sid=sid,
                session_key=session_key,
                mapped=mapped,
                overall_status=overall_status,
                commit=True,
            )
    except Exception as exc:
        logger.warning(
            "schedule_result_writeback failed schedule_id=%s session=%s: %s",
            sid,
            session_key,
            exc,
        )
        return False


def writeback_schedule_on_terminal(
    *,
    schedule_id: int,
    audit_session_id: str = "",
    overall_status: str = "",
    audit_id: Optional[int] = None,
    audit: Any = None,
) -> bool:
    """Phase 07-facing alias for ``writeback_schedule_terminal_status``."""
    _ = audit_id  # reserved for correlation; status mapping uses audit when given
    return writeback_schedule_terminal_status(
        schedule_id=schedule_id,
        audit_session_id=audit_session_id or None,
        overall_status=overall_status or None,
        audit=audit,
    )


def _writeback_on_session(
    db: Session,
    *,
    sid: int,
    session_key: Optional[str],
    mapped: str,
    overall_status: Optional[str],
    commit: bool = False,
) -> bool:
    schedule = db.get(AuditScheduleDB, sid)
    if schedule is None:
        return False

    linked = str(getattr(schedule, "last_audit_session_id", None) or "").strip()
    # Only write back when this audit is the linked run (or no link yet).
    if linked and session_key and linked != session_key:
        return False

    current = str(getattr(schedule, "last_status", None) or "").strip().lower()
    if current in {"completed", "failed", "cancelled"} and current == mapped:
        return True
    if current and current not in _IN_FLIGHT_SCHEDULE_STATUSES:
        # Do not clobber unrelated terminal states from a stale finish.
        if current in {"completed", "failed", "cancelled"}:
            return False
        # Preserve stuck-recovery / trigger-failed re-arm markers (Phase 08).
        if (
            "retry_due_to_stuck_audit" in current
            or current.startswith("trigger_failed_rearm_")
            or current == "trigger_failed_exhausted"
        ):
            return False

    from_status = current or None
    schedule.last_status = mapped
    if session_key and not linked:
        schedule.last_audit_session_id = session_key
    schedule.updated_date = utc_now()
    db.add(schedule)
    if commit:
        db.commit()

    log_audit_trace(
        "schedule_result_writeback",
        build_audit_trace_context(
            schedule_id=sid,
            project_id=getattr(schedule, "project_id", None),
            audit_session_id=session_key,
            trigger=TRIGGER_RUN_NOW
            if current == "manual_triggered"
            else TRIGGER_SCHEDULED,
            operation="update",
            status=mapped,
            database_operation="UPDATE",
            completed_at=utc_now().isoformat(),
        )
        | {
            "from_status": from_status,
            "to_status": mapped,
            "overall_status": overall_status,
        },
    )
    return True


def schedule_id_from_audit(audit: Any) -> Optional[int]:
    """Read ``technical_details.schedule_id`` when present."""
    tech = getattr(audit, "technical_details", None) or {}
    if not isinstance(tech, Mapping):
        return None
    raw = tech.get("schedule_id")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None
