"""Audit schedule timer + admission.

Two ways to fire due rows in ``AuditScheduleDB``:

1. **Celery Beat** (preferred for always-on): ``audit.sweep_due_schedules``
   runs in a worker — no FastAPI process required.
2. **API poll loop** (optional backup): ``scheduler_loop`` in ``main.py``.

Both paths claim a schedule in the DB before starting work so dual timers
cannot double-fire the same due row (atomic compare-and-swap on
``next_run_at`` / ``is_active``). Durable Page/Deep scans enqueue Celery
tasks directly (no asyncio event loop required).
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import update
from sqlmodel import Session

from database import engine
from models import AnalyticsPresenceAuditDB, AuditScheduleDB, ProjectDB, utc_now
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

from core.jobs.audit_enqueue_contract import (
    TRIGGER_SCHEDULED,
    build_audit_trace_context,
    log_audit_trace,
)

logger = logging.getLogger(__name__)


SCHEDULER_POLL_SECONDS = 30


def _normalize_schedule_audit_type(raw: Optional[str]) -> str:
    """Same platform ids as Manual Diagnose: launch | gtm | aep_websdk."""
    from core.platform.ids import normalize_platform_id

    return normalize_platform_id(raw or "launch")


def _schedule_trace(
    *,
    schedule_id: Optional[int] = None,
    project_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    platform: Optional[str] = None,
    scan_type: Optional[str] = None,
    operation: Optional[str] = None,
    status: Optional[str] = None,
    error: Optional[str] = None,
    database_operation: Optional[str] = None,
    task_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build Phase 01 correlation context for scheduler hops."""
    return build_audit_trace_context(
        project_id=project_id,
        schedule_id=schedule_id,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        platform=platform,
        scan_type=scan_type,
        trigger=TRIGGER_SCHEDULED,
        execution_source="scheduler",
        operation=operation,
        status=status,
        error=error,
        database_operation=database_operation,
        result_id=audit_id,
    )


def _to_aware_utc_for_compare(dt: datetime) -> datetime:
    """Normalize datetimes for safe comparison.

    ``AuditScheduleDB.next_run_at`` is commonly stored as a *timezone-naive*
    MySQL ``DATETIME``. ``utc_now()`` is timezone-aware UTC. Python cannot
    compare naive and aware datetimes, so we attach/convert to UTC here.
    """

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_next_run_at(
    schedule: AuditScheduleDB,
    *,
    from_run_at: Optional[datetime] = None,
) -> Optional[datetime]:
    if schedule.schedule_type == "once":
        return None
    if (
        schedule.schedule_type == "interval_days"
        and schedule.interval_days
        and schedule.interval_days > 0
    ):
        base = from_run_at or schedule.next_run_at or utc_now()
        return base + timedelta(days=schedule.interval_days)
    return None


def _build_request_from_schedule(
    schedule: AuditScheduleDB,
) -> AnalyticsPresenceAuditRequest:
    depth = str(schedule.audit_depth or "single").strip().lower() or "single"
    if depth == "manual_entry":
        depth = "single"

    req_kwargs: Dict[str, Any] = {
        "project_id": schedule.project_id,
        "url": schedule.target_url,
        "audit_depth": depth,
        "audit_type": _normalize_schedule_audit_type(schedule.audit_type),
    }
    scan_type = str(getattr(schedule, "scan_type", None) or "").strip().lower()
    if scan_type:
        req_kwargs["scan_type"] = scan_type
    urls = getattr(schedule, "target_urls_json", None) or None
    if urls:
        req_kwargs["urls"] = urls
    scope = getattr(schedule, "interaction_scope", None) or None
    if scope:
        req_kwargs["interaction_scope"] = list(scope)
    return AnalyticsPresenceAuditRequest(**req_kwargs)


def _stamp_schedule_trigger_meta(
    *,
    audit_id: int,
    audit_session_id: str,
    schedule_id: Optional[int],
    celery_task_id: Optional[str] = None,
    mode: str = "scheduled",
    audit_type: Optional[str] = None,
    platforms: Optional[List[str]] = None,
) -> None:
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from core.platform.ids import coerce_canonical_platforms, normalize_platform_id
        from database import get_db_session

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is None:
                return
            technical = dict(audit.technical_details or {})
            technical["scheduled"] = True
            technical["enqueue_trigger"] = TRIGGER_SCHEDULED
            if schedule_id is not None:
                technical["schedule_id"] = int(schedule_id)
            technical["schedule_trigger_mode"] = mode
            canonical = coerce_canonical_platforms(
                platforms, audit_type=audit_type
            )
            if not canonical:
                # Never leave scheduled runs without a platform — match Manual Diagnose.
                fallback = normalize_platform_id(audit_type or "launch")
                canonical = [fallback]
            technical["audit_type"] = canonical[0]
            technical["platforms"] = canonical
            durable = bool(celery_task_id) or mode.startswith(
                "celery_beat_or_worker"
            ) or mode == "celery_cutover"
            if celery_task_id:
                technical["celery_task_id"] = celery_task_id
            if durable:
                technical["durable_orchestration"] = True
                technical["mode"] = mode
                evidence = dict(audit.evidence_summary or {})
                evidence["durable_orchestration"] = True
                audit.evidence_summary = evidence
                flag_modified(audit, "evidence_summary")
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.warning("Failed to stamp schedule trigger meta: %s", exc)


def try_enqueue_durable_scheduled_scan(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int] = None,
) -> Optional[str]:
    """Enqueue Tag/Page/Deep on Celery when durable orchestration is on.

    Returns task id or None (caller may fall back to in-process for Tag / durable-off).

    Scheduled **page_scan** and **deep_scan** always use the durable Celery crawl
    path when durable is on — same as Manual Diagnose (no in-process diversion).
    Scheduled **deep_scan** always defers URL discovery (``urls=None``).
    Explicit URL lists stay on **page_scan** only.

    Uses the Phase 01 ``enqueue_or_persist_failure`` contract so empty task ids
    and blocked enqueues terminal-fail the Website Audit Results row.
    """
    from core.jobs.audit_task_config import (
        durable_orchestration_enabled,
        schedule_use_inprocess_executor,
    )
    from core.jobs.audit_enqueue_contract import enqueue_or_persist_failure
    from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE, resolve_scan_type

    if not durable_orchestration_enabled():
        return None

    scan_type = resolve_scan_type(request)
    # Legacy null scan_type: do not force durable enqueue; caller may use
    # in-process ScanRouter (Phase 03 deferred backfill).
    if scan_type is None:
        log_audit_trace(
            "enqueue_fallback",
            _schedule_trace(
                schedule_id=schedule_id,
                audit_session_id=audit_session_id,
                audit_id=audit_id,
                operation="create",
                status="legacy_null_scan_type",
                error="legacy_null_scan_type",
            ),
        )
        return None

    # FastAPI-only escape hatch: Tag Scan may stay in-process when explicitly
    # requested. Page + Deep always enqueue Celery so results match Manual Diagnose.
    if (
        schedule_use_inprocess_executor()
        and scan_type not in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}
    ):
        return None

    outcome = enqueue_or_persist_failure(
        request,
        audit_session_id,
        audit_id,
        schedule_id=schedule_id,
        trigger=TRIGGER_SCHEDULED,
        allow_tag_inprocess_fallback=False,
        failure_phase="scheduled_durable_enqueue",
    )
    if outcome.get("ok"):
        return str(outcome.get("celery_task_id") or "") or None
    return None


def _fail_scheduled_durable_enqueue(
    *,
    audit_id: int,
    audit_session_id: str,
    schedule_id: Optional[int],
    reason: str,
    scan_type: Optional[str] = None,
    audit_type: Optional[str] = None,
) -> None:
    """Mark a scheduled audit FAILED when durable Celery enqueue cannot proceed.

    Prefer ``enqueue_or_persist_failure`` for new call sites; kept for tests and
    explicit refusal paths that already know the reason.
    """
    from core.audit.aggregation.runtime_finish import persist_terminal_audit_failure

    persist_terminal_audit_failure(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
        reason=reason,
        phase="scheduled_durable_enqueue",
        scan_type=scan_type,
        audit_type=audit_type,
        schedule_id=schedule_id,
        scheduled=True,
        recommendations=[
            f"Scheduled audit failed: durable Celery enqueue unavailable ({reason}). "
            "Ensure audit workers are running on AUDIT_CELERY_BROKER_URL."
        ],
        extra_technical={
            "schedule_trigger_mode": "durable_enqueue_failed",
            "durable_orchestration": True,
            "enqueue_trigger": "scheduled",
        },
    )


def _scheduled_deep_inventory_seeds(
    request: AnalyticsPresenceAuditRequest,
) -> Optional[List[str]]:
    """Optional discovery hints from schedule URL list (never exclusive seeds)."""
    configured = [
        str(u).strip()
        for u in (getattr(request, "urls", None) or [])
        if str(u).strip()
    ]
    return configured or None


def _dispatch_in_background(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    interaction_scope: Optional[List[str]] = None,
) -> None:
    """Start scan work without requiring a FastAPI event loop."""
    from core.audit.audit_thread_runner import run_audit_in_thread
    from core.audit.scan_router import ScanRouter

    scope = list(interaction_scope) if interaction_scope else None

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop is not None and loop.is_running():
        if ScanRouter.should_route(request):
            ScanRouter.schedule_in_executor(
                loop,
                request,
                audit_session_id,
                audit_id,
                interaction_scope=scope,
            )
        else:
            loop.run_in_executor(
                None,
                run_audit_in_thread,
                request,
                audit_session_id,
                audit_id,
                None,
                None,
                scope,
            )
        return

    if ScanRouter.should_route(request):
        threading.Thread(
            target=ScanRouter._run_in_thread,
            args=(
                request,
                audit_session_id,
                audit_id,
                None,
                None,
                scope,
                False,
            ),
            daemon=True,
            name=f"scheduled-scan-{audit_session_id}",
        ).start()
    else:
        threading.Thread(
            target=run_audit_in_thread,
            args=(request, audit_session_id, audit_id, None, None, scope),
            daemon=True,
            name=f"scheduled-legacy-{audit_session_id}",
        ).start()


def _start_scheduled_audit(session: Session, schedule: AuditScheduleDB) -> Dict[str, Any]:
    """
    Create an audit record and trigger scan work.

    Prefers durable Celery enqueue (no FastAPI). Page Scan never falls back to
    in-process ``PageScanService`` when durable is on — same Celery crawl path
    as Manual Diagnose. Tag Scan / durable-off / legacy null ``scan_type`` may
    still use background threads.

    Returns ``{ok, audit_session_id, audit_id, celery_task_id?, error?, mode?}``.
    ``ok=False`` means enqueue failed closed (Website Audit Results terminal FAIL);
    the schedule sweep must set ``last_status=trigger_failed``.
    """
    from core.audit.scan_types import (
        SCAN_TYPE_DEEP,
        SCAN_TYPE_PAGE,
        SCAN_TYPE_TAG,
        resolve_scan_type,
    )
    from core.jobs.audit_task_config import (
        durable_orchestration_enabled,
        schedule_use_inprocess_executor,
    )

    audit_session_id = f"audit_{uuid.uuid4()}"
    schedule_id = getattr(schedule, "id", None)
    project_id = int(getattr(schedule, "project_id", 0) or 0) or None

    # Ensure a new scheduled session never inherits a stale Redis/in-memory cancel flag.
    try:
        from core.audit.orchestrator import AuditOrchestrator

        AuditOrchestrator.clear_cancellation_flag(audit_session_id)
    except Exception as exc:
        logger.debug(
            "Could not clear cancellation flag for new scheduled session %s: %s",
            audit_session_id,
            exc,
        )

    platform = _normalize_schedule_audit_type(schedule.audit_type)
    scan_type = str(getattr(schedule, "scan_type", None) or "").strip().lower() or None
    initial_technical: Dict[str, Any] = {
        "audit_type": platform,
        "platforms": [platform],
        "scheduled": True,
        "enqueue_trigger": TRIGGER_SCHEDULED,
    }
    if schedule_id is not None:
        initial_technical["schedule_id"] = int(schedule_id)
    if scan_type:
        initial_technical["scan_type"] = scan_type
    else:
        initial_technical["legacy_null_scan_type"] = True

    audit_record = AnalyticsPresenceAuditDB(
        audit_session_id=audit_session_id,
        project_id=schedule.project_id,
        url=schedule.target_url,
        overall_status="RUNNING",
        health_score=0,
        total_scenarios=0,
        passed_scenarios=0,
        failed_scenarios=0,
        warning_scenarios=0,
        recommendations=["Scheduled audit in progress..."],
        technical_details=initial_technical,
    )
    session.add(audit_record)
    session.commit()
    session.refresh(audit_record)
    audit_id = int(audit_record.id)

    log_audit_trace(
        "scheduled_audit_created",
        _schedule_trace(
            schedule_id=schedule_id,
            project_id=project_id,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platform=platform,
            scan_type=scan_type,
            operation="create",
            status="RUNNING",
            database_operation="INSERT",
        ),
    )

    req = _build_request_from_schedule(schedule)
    scope = getattr(schedule, "interaction_scope", None) or None
    req_scan_type = resolve_scan_type(req) or scan_type

    celery_task_id = try_enqueue_durable_scheduled_scan(
        req,
        audit_session_id,
        audit_id,
        schedule_id=schedule_id,
    )
    if celery_task_id is not None:
        return {
            "ok": True,
            "audit_session_id": audit_session_id,
            "audit_id": audit_id,
            "celery_task_id": celery_task_id,
            "mode": "celery",
            "error": None,
        }

    # Durable-on: do not fall back to fragile Beat daemon threads for Page/Deep/Tag.
    # Tag may still use in-process when AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR is set.
    # Legacy null scan_type is intentionally allowed to fall through to in-process.
    # try_enqueue may already have terminal-failed via enqueue_or_persist_failure;
    # _fail_scheduled_durable_enqueue is idempotent for already-FAILED rows.
    allow_tag_inprocess = (
        req_scan_type == SCAN_TYPE_TAG and schedule_use_inprocess_executor()
    )
    is_known_router_type = req_scan_type in {
        SCAN_TYPE_PAGE,
        SCAN_TYPE_DEEP,
        SCAN_TYPE_TAG,
    }
    if (
        durable_orchestration_enabled()
        and is_known_router_type
        and not allow_tag_inprocess
    ):
        reason = f"{req_scan_type or 'scan'}_durable_enqueue_failed"
        logger.error(
            "Scheduled %s durable enqueue failed session=%s schedule_id=%s; "
            "not falling back to in-process",
            req_scan_type,
            audit_session_id,
            schedule_id,
        )
        _fail_scheduled_durable_enqueue(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            schedule_id=schedule_id,
            reason=reason,
            scan_type=req_scan_type,
            audit_type=getattr(req, "audit_type", None) or schedule.audit_type,
        )
        return {
            "ok": False,
            "audit_session_id": audit_session_id,
            "audit_id": audit_id,
            "celery_task_id": None,
            "mode": "durable_enqueue_failed",
            "error": reason,
        }

    _stamp_schedule_trigger_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        mode="in_process_thread",
        audit_type=getattr(req, "audit_type", None) or schedule.audit_type,
        platforms=[str(getattr(req, "audit_type", None) or schedule.audit_type or "launch")],
    )
    _dispatch_in_background(
        req,
        audit_session_id,
        audit_id,
        interaction_scope=list(scope) if scope else None,
    )
    return {
        "ok": True,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "celery_task_id": None,
        "mode": "in_process_thread",
        "error": None,
    }

def _try_claim_due_schedule(
    session: Session, schedule: AuditScheduleDB
) -> bool:
    """Atomically claim a due row via compare-and-swap on ``next_run_at``.

    Returns False when another worker already claimed (or the row is no longer
    due/active). Safe under concurrent Beat + API poll sweeps without relying
    on ``FOR UPDATE`` (portable across Postgres and SQLite).
    """
    previous_next = schedule.next_run_at
    schedule_id = getattr(schedule, "id", None)
    if previous_next is None or not schedule.is_active:
        log_audit_trace(
            "schedule_claim",
            _schedule_trace(
                schedule_id=schedule_id,
                project_id=getattr(schedule, "project_id", None),
                platform=_normalize_schedule_audit_type(
                    getattr(schedule, "audit_type", None)
                ),
                scan_type=str(getattr(schedule, "scan_type", None) or "").strip().lower()
                or None,
                operation="update",
                status="skipped",
                error="inactive_or_undated",
            ),
            level=logging.DEBUG,
        )
        return False

    new_next = _compute_next_run_at(schedule, from_run_at=previous_next)
    claimed_at = utc_now()

    # Option A (Phase 05): do NOT deactivate once schedules on claim.
    # CAS on next_run_at still prevents double-fire; deactivate after success
    # in _finalize_schedule_trigger / apply_once_lifecycle_after_trigger.
    result = session.execute(
        update(AuditScheduleDB)
        .where(
            AuditScheduleDB.id == schedule.id,
            AuditScheduleDB.is_active == True,  # noqa: E712
            AuditScheduleDB.next_run_at == previous_next,
        )
        .values(
            last_status="triggering",
            next_run_at=new_next,
            updated_date=claimed_at,
        )
    )
    session.commit()
    if int(result.rowcount or 0) != 1:
        session.refresh(schedule)
        log_audit_trace(
            "schedule_claim",
            _schedule_trace(
                schedule_id=schedule_id,
                project_id=getattr(schedule, "project_id", None),
                operation="update",
                status="skipped",
                database_operation="UPDATE",
                error="cas_lost",
            ),
        )
        return False

    schedule.last_status = "triggering"
    schedule.next_run_at = new_next
    schedule.updated_date = claimed_at
    session.refresh(schedule)
    claim_platform = _normalize_schedule_audit_type(
        getattr(schedule, "audit_type", None)
    )
    claim_scan_type = (
        str(getattr(schedule, "scan_type", None) or "").strip().lower() or None
    )
    log_audit_trace(
        "schedule_claim",
        _schedule_trace(
            schedule_id=schedule_id,
            project_id=getattr(schedule, "project_id", None),
            platform=claim_platform,
            scan_type=claim_scan_type,
            operation="update",
            status="claimed",
            database_operation="UPDATE",
        ),
    )
    try:
        from core.jobs.audit_worker_trace import HOP_CLAIM, log_pipeline_hop

        log_pipeline_hop(
            HOP_CLAIM,
            schedule_id=int(schedule_id) if schedule_id is not None else None,
            project_id=int(getattr(schedule, "project_id", 0) or 0) or None,
            platforms=[claim_platform] if claim_platform else None,
            scan_type=claim_scan_type,
            trigger=TRIGGER_SCHEDULED,
            status="claimed",
            execution_source="scheduler",
            extras={"database_operation": "UPDATE"},
        )
    except Exception:
        pass
    return True


# Back-compat alias used by older unit tests / callers.
def _claim_due_schedule(session: Session, schedule: AuditScheduleDB) -> None:
    if not _try_claim_due_schedule(session, schedule):
        schedule_id = getattr(schedule, "id", None)
        raise RuntimeError(
            f"Failed to claim audit schedule id={schedule_id}"
        )


def _finalize_schedule_trigger(
    schedule: AuditScheduleDB,
    *,
    start_result: Optional[Dict[str, Any]] = None,
    exc: Optional[Exception] = None,
) -> str:
    """Apply last_status / last_audit_session_id after claim+start; return status."""
    from core.audit.schedule_lifecycle import apply_once_lifecycle_after_trigger

    is_once = str(getattr(schedule, "schedule_type", "") or "").strip().lower() == "once"
    prior_status = str(getattr(schedule, "last_status", None) or "") or "triggering"

    if exc is not None:
        error = str(exc)
        session_id = getattr(schedule, "last_audit_session_id", None)
        apply_once_lifecycle_after_trigger(
            schedule, trigger_ok=False, from_status=prior_status
        )
        if not is_once:
            schedule.last_status = "trigger_failed"
        elif not str(getattr(schedule, "last_status", "") or "").startswith(
            "trigger_failed"
        ):
            schedule.last_status = "trigger_failed"
        status = str(schedule.last_status or "trigger_failed")
        log_audit_trace(
            "schedule_trigger_final",
            _schedule_trace(
                schedule_id=getattr(schedule, "id", None),
                project_id=getattr(schedule, "project_id", None),
                audit_session_id=session_id,
                scan_type=str(getattr(schedule, "scan_type", None) or "").strip().lower()
                or None,
                operation="update",
                status=status,
                database_operation="UPDATE",
                error=error,
            ),
            level=logging.ERROR,
        )
        return status

    result = start_result or {}
    session_id = str(result.get("audit_session_id") or "") or None
    if session_id:
        schedule.last_audit_session_id = session_id
    schedule.last_run_at = utc_now()
    if result.get("ok"):
        schedule.last_status = "triggered"
        apply_once_lifecycle_after_trigger(
            schedule, trigger_ok=True, from_status=prior_status
        )
        status = "triggered"
        level = logging.INFO
        error = None
    else:
        apply_once_lifecycle_after_trigger(
            schedule, trigger_ok=False, from_status=prior_status
        )
        if not is_once:
            schedule.last_status = "trigger_failed"
        elif not str(getattr(schedule, "last_status", "") or "").startswith(
            "trigger_failed"
        ):
            schedule.last_status = "trigger_failed"
        status = str(schedule.last_status or "trigger_failed")
        level = logging.ERROR
        error = str(result.get("error") or "trigger_failed")
    log_audit_trace(
        "schedule_trigger_final",
        _schedule_trace(
            schedule_id=getattr(schedule, "id", None),
            project_id=getattr(schedule, "project_id", None),
            audit_session_id=session_id,
            audit_id=result.get("audit_id"),
            task_id=result.get("celery_task_id"),
            scan_type=str(getattr(schedule, "scan_type", None) or "").strip().lower()
            or None,
            operation="update",
            status=status,
            database_operation="UPDATE",
            error=error,
        ),
        level=level,
    )
    return status


def process_due_schedules_once_sync() -> Dict[str, Any]:
    """Sync due-schedule sweep — safe from Celery workers (no FastAPI)."""
    now = utc_now()
    triggered = 0
    failed = 0
    skipped_inactive = 0
    skipped_claimed = 0

    with Session(engine) as session:
        from db.query.audit_queries import list_due_audit_schedules

        due_schedules = list_due_audit_schedules(session, now, limit=50)
        due_count = len(due_schedules or [])
        log_audit_trace(
            "schedule_sweep",
            {
                **_schedule_trace(operation="read", status="start"),
                "due_count": due_count,
            },
        )
        if not due_schedules:
            log_audit_trace(
                "schedule_sweep",
                {
                    **_schedule_trace(operation="read", status="ok"),
                    "due_count": 0,
                    "triggered": 0,
                    "failed": 0,
                },
            )
            return {
                "ok": True,
                "due": 0,
                "triggered": 0,
                "failed": 0,
                "skipped_inactive": 0,
                "skipped_claimed": 0,
            }

        for schedule in due_schedules:
            # Re-load by id so we do not mutate a stale detached snapshot under
            # race.
            schedule = session.get(AuditScheduleDB, schedule.id)
            if (
                schedule is None
                or not schedule.is_active
                or schedule.next_run_at is None
            ):
                skipped_claimed += 1
                continue

            # Guard against naive-vs-aware datetime comparison errors.
            # DB may return naive ``DATETIME`` while ``now`` is aware UTC.
            next_run_at_for_compare = _to_aware_utc_for_compare(
                schedule.next_run_at
            )
            if next_run_at_for_compare > now:
                skipped_claimed += 1
                continue

            project = session.get(ProjectDB, schedule.project_id)
            if not project or not project.is_active:
                schedule.is_active = False
                schedule.last_status = "project_inactive"
                schedule.updated_date = utc_now()
                session.add(schedule)
                session.commit()
                skipped_inactive += 1
                continue

            if not _try_claim_due_schedule(session, schedule):
                skipped_claimed += 1
                continue

            try:
                start_result = _start_scheduled_audit(session, schedule)
                final_status = _finalize_schedule_trigger(
                    schedule, start_result=start_result
                )
                if final_status == "triggered":
                    triggered += 1
                else:
                    failed += 1
            except Exception as exc:
                logger.exception(
                    "Failed to trigger scheduled audit id=%s: %s",
                    schedule.id,
                    exc,
                )
                _finalize_schedule_trigger(schedule, exc=exc)
                failed += 1
            finally:
                schedule.updated_date = utc_now()
                session.add(schedule)
                session.commit()

    summary = {
        "ok": True,
        "due": triggered + failed + skipped_inactive + skipped_claimed,
        "triggered": triggered,
        "failed": failed,
        "skipped_inactive": skipped_inactive,
        "skipped_claimed": skipped_claimed,
    }
    log_audit_trace(
        "schedule_sweep",
        {
            **_schedule_trace(operation="read", status="ok"),
            "due_count": summary["due"],
            "triggered": triggered,
            "failed": failed,
            "skipped_inactive": skipped_inactive,
            "skipped_claimed": skipped_claimed,
        },
    )
    return summary


async def process_due_schedules_once() -> None:
    """Async wrapper used by the optional FastAPI poll loop."""
    process_due_schedules_once_sync()


async def scheduler_loop(stop_event: asyncio.Event) -> None:
    logger.info("Audit scheduler loop started")
    while not stop_event.is_set():
        try:
            await process_due_schedules_once()
            try:
                from core.quick_scan.status_manager import scan_status_manager

                scan_status_manager.cleanup_old_sessions(max_age_hours=24)
            except Exception as cleanup_exc:
                logger.debug(
                    "Quick scan session cleanup skipped: %s", cleanup_exc
                )
        except Exception as exc:
            logger.exception("Audit scheduler iteration failed: %s", exc)
        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=SCHEDULER_POLL_SECONDS
            )
        except asyncio.TimeoutError:
            continue
    logger.info("Audit scheduler loop stopped")
