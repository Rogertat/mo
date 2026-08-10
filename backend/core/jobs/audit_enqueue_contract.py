"""Phase 01 — shared audit enqueue correlation + enqueue-or-fail contract.

Field dictionary (correlation / technical_details)
-------------------------------------------------
project_id            Project owning the scan
schedule_id           audit_schedules.id when scheduled / run_now
scan_id               Prefer audit_session_id; also include numeric audit_id
task_id               Celery celery_task_id
platform              launch | gtm | aep_websdk
scan_type             Engine: tag_scan | page_scan | deep_scan
trigger               enqueue_trigger: manual | scheduled | run_now
execution_source      UI | scheduler | Celery (derived from trigger)
operation             create | read | update | delete
status                queued | failed | RUNNING | FAIL | ...
started_at            ISO timestamp when attempt begins
completed_at          ISO timestamp when attempt ends (success or fail)
page_url / page_status
  Phase 06 page workers (`scan_page`)
result_id             Website Audit Results row id (audit_id)
error                 Failure reason
database_operation    INSERT | UPDATE | SELECT | ...
durable_orchestration technical_details flag
scheduled             technical_details bool for Beat-fired / schedule-linked runs

Callers must prefer ``enqueue_or_persist_failure`` over ad-hoc
``enqueue_scan_work`` + ``persist_terminal_audit_failure`` pairs so Manual,
Diagnose, Run Now, and Scheduled never leave an unowned RUNNING row when
durable enqueue cannot proceed for Page/Deep (and Tag when fallback is off).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

from core.jobs.enqueue_scan import (
    TRIGGER_MANUAL,
    TRIGGER_RUN_NOW,
    TRIGGER_SCHEDULED,
)

logger = logging.getLogger(__name__)

# Canonical technical_details / log keys for later phases.
TRACE_KEYS = (
    "project_id",
    "schedule_id",
    "scan_id",
    "audit_id",
    "task_id",
    "platform",
    "scan_type",
    "trigger",
    "execution_source",
    "operation",
    "status",
    "started_at",
    "completed_at",
    "page_url",
    "page_status",
    "result_id",
    "error",
    "database_operation",
)

_EXECUTION_SOURCE_BY_TRIGGER = {
    TRIGGER_MANUAL: "UI",
    TRIGGER_RUN_NOW: "UI",
    TRIGGER_SCHEDULED: "scheduler",
}


def execution_source_for_trigger(trigger: Optional[str]) -> str:
    """Map enqueue trigger to execution_source for structured logs."""
    key = str(trigger or TRIGGER_MANUAL).strip().lower()
    return _EXECUTION_SOURCE_BY_TRIGGER.get(key, "UI")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_audit_trace_context(
    *,
    project_id: Optional[int] = None,
    schedule_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    task_id: Optional[str] = None,
    platform: Optional[str] = None,
    scan_type: Optional[str] = None,
    trigger: Optional[str] = None,
    operation: Optional[str] = None,
    status: Optional[str] = None,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    page_url: Optional[str] = None,
    page_status: Optional[str] = None,
    result_id: Optional[int] = None,
    error: Optional[str] = None,
    database_operation: Optional[str] = None,
    execution_source: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a compact correlation dict for structured logging."""
    trace: Dict[str, Any] = {
        "project_id": project_id,
        "schedule_id": schedule_id,
        "scan_id": audit_session_id,
        "audit_id": audit_id,
        "task_id": task_id,
        "platform": platform,
        "scan_type": scan_type,
        "trigger": trigger or TRIGGER_MANUAL,
        "execution_source": execution_source
        or execution_source_for_trigger(trigger),
        "operation": operation,
        "status": status,
        "started_at": started_at,
        "completed_at": completed_at,
        "page_url": page_url,
        "page_status": page_status,
        "result_id": result_id if result_id is not None else audit_id,
        "error": error,
        "database_operation": database_operation,
    }
    return {key: value for key, value in trace.items() if value is not None}


def log_audit_trace(event: str, trace: Dict[str, Any], *, level: int = logging.INFO) -> None:
    """Emit one structured correlation log line."""
    logger.log(level, "audit_trace event=%s %s", event, trace)


def stamp_enqueue_technical_details(
    *,
    audit_id: int,
    audit_session_id: str,
    schedule_id: Optional[int],
    celery_task_id: Optional[str],
    scan_type: str,
    platforms: list,
    trigger: str,
    mode: str,
) -> None:
    """Persist enqueue metadata on the Website Audit Results row.

    Delegates to ``enqueue_scan._stamp_enqueue_meta`` (single writer).
    """
    from core.jobs.enqueue_scan import _stamp_enqueue_meta

    _stamp_enqueue_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        celery_task_id=celery_task_id,
        scan_type=scan_type,
        platforms=list(platforms or []),
        trigger=trigger,
        mode=mode,
    )


def _resolve_platform(request: AnalyticsPresenceAuditRequest) -> Optional[str]:
    from core.platform.ids import PLATFORM_LAUNCH, coerce_canonical_platforms

    platforms = coerce_canonical_platforms(
        audit_type=getattr(request, "audit_type", None) or PLATFORM_LAUNCH
    ) or [PLATFORM_LAUNCH]
    return platforms[0] if platforms else None


def _persist_enqueue_failure(
    *,
    audit_id: int,
    audit_session_id: str,
    reason: str,
    phase: str,
    scan_type: Optional[str],
    platform: Optional[str],
    schedule_id: Optional[int],
    trigger: str,
) -> bool:
    from core.audit.aggregation.runtime_finish import persist_terminal_audit_failure

    scheduled = trigger == TRIGGER_SCHEDULED or schedule_id is not None
    ok = persist_terminal_audit_failure(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
        reason=reason,
        phase=phase,
        scan_type=scan_type,
        audit_type=platform,
        schedule_id=schedule_id,
        scheduled=True if scheduled else None,
        recommendations=[
            f"Audit failed: durable Celery enqueue unavailable ({reason}). "
            "Ensure audit workers are running on AUDIT_CELERY_BROKER_URL."
        ],
        extra_technical={
            "enqueue_trigger": trigger,
            "durable_orchestration": True,
            "schedule_trigger_mode": "durable_enqueue_failed",
        },
    )
    log_audit_trace(
        "terminal_failure_persisted",
        build_audit_trace_context(
            schedule_id=schedule_id,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platform=platform,
            scan_type=scan_type,
            trigger=trigger,
            operation="update",
            status="FAIL",
            result_id=audit_id,
            error=reason,
            database_operation="UPDATE",
            completed_at=_utc_now_iso(),
        ),
        level=logging.ERROR if not ok else logging.WARNING,
    )
    return bool(ok)


def enqueue_or_persist_failure(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int] = None,
    trigger: str = TRIGGER_MANUAL,
    allow_tag_inprocess_fallback: bool = False,
    failure_phase: str = "durable_enqueue",
) -> Dict[str, Any]:
    """Enqueue durable work or terminal-fail the Website Audit Results row.

    Returns a dict:
      ok: True only when a non-empty celery_task_id was obtained
      celery_task_id: task id or None
      scan_type: resolved engine scan type when known
      fallback_allowed: caller may use in-process / ScanRouter
      reason: failure or skip reason
      enqueued: raw ``enqueue_scan_work`` result (or None)
      terminal_failure_persisted: whether FAIL was written
      trace: correlation context
    """
    from core.audit.scan_types import (
        SCAN_TYPE_DEEP,
        SCAN_TYPE_PAGE,
        SCAN_TYPE_TAG,
        resolve_scan_type,
    )
    from core.jobs.enqueue_scan import enqueue_scan_work

    project_id = int(getattr(request, "project_id", 0) or 0) or None
    platform = _resolve_platform(request)
    scan_type = resolve_scan_type(request)
    started_at = _utc_now_iso()
    base_trace = build_audit_trace_context(
        project_id=project_id,
        schedule_id=schedule_id,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platform=platform,
        scan_type=scan_type,
        trigger=trigger,
        operation="create",
        status="enqueue_attempt",
        started_at=started_at,
        result_id=audit_id,
    )
    log_audit_trace("enqueue_attempt", base_trace)

    enqueued = enqueue_scan_work(
        request,
        audit_session_id,
        audit_id,
        schedule_id=schedule_id,
        trigger=trigger,
    )

    if enqueued is None:
        trace = build_audit_trace_context(
            project_id=project_id,
            schedule_id=schedule_id,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platform=platform,
            scan_type=scan_type,
            trigger=trigger,
            operation="create",
            status="fallback",
            started_at=started_at,
            completed_at=_utc_now_iso(),
            result_id=audit_id,
            error="durable_off_or_legacy",
        )
        log_audit_trace("enqueue_fallback", trace, level=logging.INFO)
        return {
            "ok": False,
            "celery_task_id": None,
            "scan_type": scan_type,
            "fallback_allowed": True,
            "reason": "durable_off_or_legacy",
            "enqueued": None,
            "terminal_failure_persisted": False,
            "trace": trace,
        }

    scan_type = str(enqueued.get("scan_type") or scan_type or "") or None
    task_id = str(enqueued.get("celery_task_id") or "").strip() or None

    if enqueued.get("ok") and task_id:
        trace = build_audit_trace_context(
            project_id=project_id,
            schedule_id=schedule_id,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            task_id=task_id,
            platform=platform,
            scan_type=scan_type,
            trigger=trigger,
            operation="create",
            status="queued",
            started_at=started_at,
            completed_at=_utc_now_iso(),
            result_id=audit_id,
            database_operation="UPDATE",
        )
        log_audit_trace("enqueue_success", trace)
        return {
            "ok": True,
            "celery_task_id": task_id,
            "scan_type": scan_type,
            "fallback_allowed": False,
            "reason": None,
            "enqueued": enqueued,
            "terminal_failure_persisted": False,
            "trace": trace,
        }

    # Fail-closed: empty task id must never count as success.
    if enqueued.get("ok") and not task_id:
        reason = "empty_celery_task_id"
    elif enqueued.get("blocked"):
        reason = str(enqueued.get("reason") or "enqueue_blocked")
    elif enqueued.get("skip_celery"):
        reason = str(enqueued.get("reason") or "skip_celery")
    else:
        reason = str(enqueued.get("reason") or "enqueue_failed")

    is_page_or_deep = scan_type in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}
    tag_fallback = (
        scan_type == SCAN_TYPE_TAG and bool(allow_tag_inprocess_fallback)
    )
    fallback_allowed = (not is_page_or_deep) and tag_fallback

    terminal_persisted = False
    if not fallback_allowed:
        terminal_persisted = _persist_enqueue_failure(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            reason=reason,
            phase=failure_phase,
            scan_type=scan_type,
            platform=platform,
            schedule_id=schedule_id,
            trigger=trigger,
        )

    trace = build_audit_trace_context(
        project_id=project_id,
        schedule_id=schedule_id,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platform=platform,
        scan_type=scan_type,
        trigger=trigger,
        operation="create",
        status="failed",
        started_at=started_at,
        completed_at=_utc_now_iso(),
        result_id=audit_id,
        error=reason,
        database_operation="UPDATE" if terminal_persisted else None,
    )
    log_audit_trace("enqueue_failure", trace, level=logging.ERROR)

    return {
        "ok": False,
        "celery_task_id": None,
        "scan_type": scan_type,
        "fallback_allowed": fallback_allowed,
        "reason": reason,
        "enqueued": enqueued,
        "terminal_failure_persisted": terminal_persisted,
        "trace": trace,
    }
