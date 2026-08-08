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

logger = logging.getLogger(__name__)


SCHEDULER_POLL_SECONDS = 30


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
        "audit_type": schedule.audit_type or "launch",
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
) -> None:
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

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
            if schedule_id is not None:
                technical["schedule_id"] = int(schedule_id)
            technical["schedule_trigger_mode"] = mode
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
    """Enqueue Page/Deep work on Celery without FastAPI.

    Returns task id or None.

    Scheduled **deep_scan** always defers URL discovery to Celery (``urls=None``),
    matching Manual Diagnose. Explicit URL lists stay on **page_scan** only.
    When durable orchestration is on, deep schedules use Celery even if the
    in-process schedule executor flag is set.
    """
    from core.audit.scan_types import (
        SCAN_TYPE_DEEP,
        SCAN_TYPE_PAGE,
        resolve_page_scan_urls,
        resolve_scan_type,
        resolve_target_url,
    )
    from core.jobs.audit_task_config import durable_orchestration_enabled
    from core.jobs.audit_task_config import schedule_use_inprocess_executor

    if not durable_orchestration_enabled():
        return None

    scan_type = resolve_scan_type(request)
    if scan_type not in {SCAN_TYPE_DEEP, SCAN_TYPE_PAGE}:
        return None

    # Page Scan may stay in-process when the operator opts in; Deep Scan must
    # use the durable Celery graph so discovery is not skipped.
    if schedule_use_inprocess_executor() and scan_type != SCAN_TYPE_DEEP:
        return None

    platforms = [str(getattr(request, "audit_type", None) or "launch")]
    scope = list(getattr(request, "interaction_scope", None) or []) or None
    entry_url = resolve_target_url(request)

    if scan_type == SCAN_TYPE_PAGE:
        from core.jobs.audit_tasks import orchestrate_page_scan_task

        urls = resolve_page_scan_urls(request) or [entry_url]
        async_result = orchestrate_page_scan_task.delay(
            audit_session_id,
            audit_id,
            urls,
            platforms=platforms,
            interaction_scope=scope,
        )
        task_id = getattr(async_result, "id", None)
        _stamp_schedule_trigger_meta(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            schedule_id=schedule_id,
            celery_task_id=str(task_id) if task_id else None,
            mode="celery_beat_or_worker_page",
        )
        try:
            from core.audit.page_scan.service import PageScanService

            PageScanService._stamp_page_scan_meta(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                requested_urls=urls,
                target_url=entry_url,
            )
        except Exception as stamp_exc:
            logger.debug("Page scan stamp skipped: %s", stamp_exc)
        logger.info(
            "Scheduled page_scan durable enqueue session=%s "
            "task_id=%s pages=%s",
            audit_session_id,
            task_id,
            len(urls),
        )
        return str(task_id) if task_id else ""

    from core.jobs.audit_tasks import orchestrate_deep_scan_task
    from core.audit.depth_limits import normalize_audit_depth, parse_audit_depth_to_limit

    # Never pass schedule target_urls as exclusive ``urls`` — that skips
    # discover_urls and collapses Deep Scan into a one-page Page Scan.
    inventory_seeds = _scheduled_deep_inventory_seeds(request)
    req_depth = normalize_audit_depth(getattr(request, "audit_depth", None) or "all")
    audit_depth = "all" if req_depth == "single" else req_depth
    async_result = orchestrate_deep_scan_task.delay(
        audit_session_id,
        audit_id,
        entry_url,
        urls=None,
        inventory_seeds=inventory_seeds,
        platforms=platforms,
        interaction_scope=scope,
        journeys=list(getattr(request, "journeys", None) or []) or None,
        requested_page_target=parse_audit_depth_to_limit(audit_depth),
    )
    task_id = getattr(async_result, "id", None)
    _stamp_schedule_trigger_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        celery_task_id=str(task_id) if task_id else None,
        mode="celery_beat_or_worker_deep",
    )
    logger.info(
        "Scheduled deep_scan durable enqueue session=%s task_id=%s "
        "deferred_discovery=True inventory_seeds=%s",
        audit_session_id,
        task_id,
        len(inventory_seeds or []),
    )
    return str(task_id) if task_id else ""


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


def _start_scheduled_audit(session: Session, schedule: AuditScheduleDB) -> str:
    """
    Create an audit record and trigger scan work.

    Prefers durable Celery enqueue (no FastAPI) unless explicitly configured
    to use the manual in-process executor path. Falls back to background
    thread / API executor for Tag Scan and non-durable paths.
    """
    audit_session_id = f"audit_{uuid.uuid4()}"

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
    )
    session.add(audit_record)
    session.commit()
    session.refresh(audit_record)

    req = _build_request_from_schedule(schedule)
    scope = getattr(schedule, "interaction_scope", None) or None

    celery_task_id = try_enqueue_durable_scheduled_scan(
        req,
        audit_session_id,
        int(audit_record.id),
        schedule_id=getattr(schedule, "id", None),
    )
    if celery_task_id is not None:
        return audit_session_id

    _stamp_schedule_trigger_meta(
        audit_id=int(audit_record.id),
        audit_session_id=audit_session_id,
        schedule_id=getattr(schedule, "id", None),
        mode="in_process_thread",
    )
    _dispatch_in_background(
        req,
        audit_session_id,
        int(audit_record.id),
        interaction_scope=list(scope) if scope else None,
    )
    return audit_session_id


def _try_claim_due_schedule(
    session: Session, schedule: AuditScheduleDB
) -> bool:
    """Atomically claim a due row via compare-and-swap on ``next_run_at``.

    Returns False when another worker already claimed (or the row is no longer
    due/active). Safe under concurrent Beat + API poll sweeps without relying
    on ``FOR UPDATE`` (portable across Postgres and SQLite).
    """
    previous_next = schedule.next_run_at
    if previous_next is None or not schedule.is_active:
        return False

    new_next = _compute_next_run_at(schedule, from_run_at=previous_next)
    deactivate = schedule.schedule_type == "once"
    claimed_at = utc_now()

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
            is_active=False if deactivate else True,
            updated_date=claimed_at,
        )
    )
    session.commit()
    if int(result.rowcount or 0) != 1:
        session.refresh(schedule)
        return False

    schedule.last_status = "triggering"
    schedule.next_run_at = new_next
    schedule.updated_date = claimed_at
    if deactivate:
        schedule.is_active = False
    session.refresh(schedule)
    return True


# Back-compat alias used by older unit tests / callers.
def _claim_due_schedule(session: Session, schedule: AuditScheduleDB) -> None:
    if not _try_claim_due_schedule(session, schedule):
        schedule_id = getattr(schedule, "id", None)
        raise RuntimeError(
            f"Failed to claim audit schedule id={schedule_id}"
        )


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
        if not due_schedules:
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
                session_id = _start_scheduled_audit(session, schedule)
                schedule.last_run_at = utc_now()
                schedule.last_status = "triggered"
                schedule.last_audit_session_id = session_id
                triggered += 1
            except Exception as exc:
                logger.exception(
                    "Failed to trigger scheduled audit id=%s: %s",
                    schedule.id,
                    exc,
                )
                schedule.last_status = "trigger_failed"
                failed += 1
            finally:
                schedule.updated_date = utc_now()
                session.add(schedule)
                session.commit()

    return {
        "ok": True,
        "due": triggered + failed + skipped_inactive + skipped_claimed,
        "triggered": triggered,
        "failed": failed,
        "skipped_inactive": skipped_inactive,
        "skipped_claimed": skipped_claimed,
    }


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
