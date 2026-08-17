"""Celery tasks for durable Tag / Page / Deep Scan.

Task graph:
- Tag: orchestrate_tag_scan → TagScanService (worker)
- Page/Deep: orchestrate → discover (optional) → scan_page* → aggregate

``scan_page`` performs real CDP page collection when nodriver is enabled;
falls back to a lightweight no-browser completion for eager/unit tests.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from core.audit.aggregation.runtime_finish import persist_one_url_live
from core.jobs.audit_celery_app import audit_celery_app
from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    is_cancel_requested,
    load_audit_task_limits,
)
from core.jobs.audit_watchdog import abort_if_no_page_worker, redispatch_queued_pages
from core.jobs.domain_concurrency import get_domain_concurrency_gate
from core.realtime.audit_progress_bridge import publish_progress_event
from core.audit.page_scan.cdp_runner import (
    collect_page_via_cdp,
    execute_page_collection,
    format_page_collection_error,
    persist_page_collection_to_audit as _persist_page_collection_to_audit,
    persist_page_result_to_db as _persist_page_result_to_db,
)


MSG_FAILED_TO_RECORD_DLQ_ENTRY_S = "Failed to record DLQ entry: %s"

logger = logging.getLogger(__name__)


def _acquire_scan_page_lease(
    ledger: Any, *, page_id: str, url: str, worker_id: str
) -> Any:
    """Lease the dispatched page by id/url; FIFO only when no target is given."""
    if page_id or url:
        return ledger.lease_page(
            page_id=str(page_id or ""),
            url=str(url or ""),
            worker_id=worker_id,
        )
    return ledger.lease_next(worker_id=worker_id)


def recover_stuck_scheduled_audits_sync() -> Dict[str, Any]:
    """Best-effort recovery for stuck scheduled / Run Now audits.

    If a schedule-linked audit is still ``RUNNING`` but has ``total_scenarios=0``
    long enough to indicate it never progressed, we cancel it and (for
    ``schedule_type='once'``) re-activate the schedule exactly once.
    Never deletes Website Audit Results rows.
    """

    import os

    from sqlmodel import Session, select

    from database import engine
    from models import AnalyticsPresenceAuditDB, AuditScheduleDB, utc_now

    from core.jobs.audit_stuck_recovery import (
        ACTION_CANCEL,
        ACTION_REACTIVATE_SCHEDULE,
        ACTION_TERMINAL_FAIL,
        SKIP_MAX_BATCH,
        SKIP_PHASE_PROTECTED,
        SKIP_RETRY_CAP,
        SKIP_SCHEDULE_NOT_FOUND,
        SKIP_TOO_YOUNG,
        is_schedule_linked_for_recovery,
        log_recovery_action,
        log_recovery_exhausted,
        log_recovery_scan,
        log_recovery_skip,
        utc_age_seconds,
    )
    from core.jobs.audit_task_config import (
        schedule_stuck_threshold_seconds,
        set_cancel_requested,
    )

    threshold_s = int(schedule_stuck_threshold_seconds())
    max_recoveries = int(os.getenv("AUDIT_SCHEDULE_STUCK_AUDIT_MAX_RECOVERIES", "3"))

    now = utc_now()
    recovered: List[str] = []
    skipped: List[str] = []
    execution_source = "scheduler"

    with Session(engine) as session:
        stmt = (
            select(AnalyticsPresenceAuditDB)
            .where(
                AnalyticsPresenceAuditDB.overall_status == "RUNNING",
                AnalyticsPresenceAuditDB.total_scenarios == 0,
            )
            .order_by(AnalyticsPresenceAuditDB.created_date.asc())
            .limit(20)
        )
        candidates = session.exec(stmt).all()
        log_recovery_scan(
            candidates_count=len(candidates),
            execution_source=execution_source,
            extra={"recovery_kind": "scheduled_zero_scenarios"},
        )

        for audit in candidates:
            if len(recovered) >= max_recoveries:
                log_recovery_skip(
                    audit_session_id=str(audit.audit_session_id or ""),
                    reason=SKIP_MAX_BATCH,
                    audit_id=getattr(audit, "id", None),
                    execution_source=execution_source,
                )
                break

            tech = dict(audit.technical_details or {})
            session_id = str(audit.audit_session_id or "")
            audit_id = getattr(audit, "id", None)
            trigger = str(tech.get("enqueue_trigger") or "").strip() or None
            linked, link_reason = is_schedule_linked_for_recovery(tech)
            if not linked:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=link_reason,
                    schedule_id=tech.get("schedule_id"),
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue

            schedule_id = tech.get("schedule_id")
            schedule = session.get(AuditScheduleDB, int(schedule_id))
            if schedule is None:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_SCHEDULE_NOT_FOUND,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue

            # Prevent infinite retry loops: only allow one "stuck retry" per schedule.
            last_status = str(getattr(schedule, "last_status", None) or "")
            if "retry_due_to_stuck_audit" in last_status:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_RETRY_CAP,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"last_status": last_status},
                )
                skipped.append(session_id)
                continue

            created = getattr(audit, "created_date", None)
            age_s = utc_age_seconds(created, now)
            if age_s is None or age_s < threshold_s:
                # Fresh scheduled runs are RUNNING with 0 scenarios briefly — do not
                # set cancel flags until they exceed the stuck threshold.
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_TOO_YOUNG,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"age_s": int(age_s) if age_s is not None else None},
                )
                skipped.append(session_id)
                continue

            # Phase-aware: durable Deep Scan discovery may run up to ~900s+ with
            # zero scenarios. Do not cancel healthy discovery via the 420s timer.
            from core.jobs.audit_stuck_recovery import (
                should_skip_stuck_cancel_for_durable,
            )

            evidence = dict(getattr(audit, "evidence_summary", None) or {})
            skip, skip_reason = should_skip_stuck_cancel_for_durable(
                session_id,
                tech=tech,
                evidence=evidence,
                age_s=age_s,
                schedule_threshold_s=threshold_s,
            )
            if skip:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_PHASE_PROTECTED,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"detail": skip_reason, "age_s": int(age_s)},
                )
                skipped.append(session_id)
                continue

            # Cancel/mark failed the stuck audit, then retry the schedule once.
            try:
                set_cancel_requested(session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "stuck recovery cancel key failed session=%s: %s",
                    session_id,
                    cancel_exc,
                )

            fail_reason = "running_zero_scenarios_timeout"
            tech["stuck_recovered"] = True
            tech["stuck_age_seconds"] = int(age_s)
            tech["stuck_recovery_reason"] = fail_reason
            audit.technical_details = tech
            # FAILED (not FAIL) so dashboard maps to Failed / engine-crash, not Completed.
            audit.overall_status = "FAILED"
            audit.recommendations = [
                "Scheduled audit recovered as failed: stuck RUNNING with zero scenarios."
            ]

            session.add(audit)

            reactivated = False
            if schedule.schedule_type == "once" and not schedule.is_active:
                schedule.is_active = True
                schedule.next_run_at = now
                schedule.last_status = "retry_due_to_stuck_audit"
                schedule.updated_date = now
                session.add(schedule)
                reactivated = True

            session.commit()
            try:
                from core.audit.aggregation.runtime_finish import after_terminal_persist

                after_terminal_persist(
                    audit,
                    event="terminal_failure_persisted",
                    status="FAILED",
                    error=fail_reason,
                    phase="schedule_stuck_recovery",
                )
            except Exception as writeback_exc:
                logger.debug(
                    "schedule stuck writeback skipped session=%s: %s",
                    session_id,
                    writeback_exc,
                )

            # Preserve once-schedule retry stamp if writeback clobbered last_status.
            if reactivated:
                try:
                    schedule.last_status = "retry_due_to_stuck_audit"
                    schedule.is_active = True
                    if schedule.next_run_at is None:
                        schedule.next_run_at = now
                    schedule.updated_date = now
                    session.add(schedule)
                    session.commit()
                except Exception as restore_exc:
                    logger.debug(
                        "schedule stuck retry stamp restore failed session=%s: %s",
                        session_id,
                        restore_exc,
                    )

            recovered.append(session_id)
            log_recovery_action(
                audit_session_id=session_id,
                action=ACTION_CANCEL,
                status="FAILED",
                schedule_id=schedule_id,
                audit_id=audit_id,
                reason=fail_reason,
                execution_source=execution_source,
                trigger=trigger or link_reason,
                extra={"age_s": int(age_s), "eligibility": link_reason},
            )
            log_recovery_action(
                audit_session_id=session_id,
                action=ACTION_TERMINAL_FAIL,
                status="FAILED",
                schedule_id=schedule_id,
                audit_id=audit_id,
                reason=fail_reason,
                execution_source=execution_source,
                trigger=trigger or link_reason,
            )
            if reactivated:
                log_recovery_action(
                    audit_session_id=session_id,
                    action=ACTION_REACTIVATE_SCHEDULE,
                    status="retry_due_to_stuck_audit",
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    reason="once_schedule_reactivate",
                    execution_source=execution_source,
                    trigger=trigger or link_reason,
                )
            log_recovery_exhausted(
                audit_session_id=session_id,
                error=fail_reason,
                result_id=audit_id,
                schedule_id=schedule_id,
                execution_source=execution_source,
                trigger=trigger or link_reason,
            )

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "recovered_count": len(recovered),
        "recovered": recovered,
        "skipped_count": len(skipped),
    }


def _is_retryable(exc: BaseException) -> bool:
    """Retry transient browser/CDP failures, including empty-message OSError."""
    # Connection*/BrokenPipeError are OSError subclasses on CPython.
    if isinstance(exc, (TimeoutError, OSError)):
        return True
    text = format_page_collection_error(exc).lower()
    retry_tokens = (
        "timeout",
        "temporar",
        "connection",
        "websocket",
        "browser",
        "lease",
        "pipe",
        "chrom",
        "nodriver",
        "page_collection_failed",
        "empty_message",
        "winerror",
    )
    if any(token in text for token in retry_tokens):
        return True
    # Empty ``str(exc)`` hid real OSError/pipe failures and skipped retries.
    return not str(exc).strip()


def _dispatch_aggregate_if_drained(
    audit_session_id: str,
    audit_id: int,
    *,
    task_id: Optional[str] = None,
    platforms: Optional[List[str]] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> bool:
    """Dispatch aggregate when the page ledger is drained (any scan_page exit).

    When the primary pass is empty but deferred pages remain, promote them and
    top-up ``scan_page`` tasks instead of aggregating early.
    """
    try:
        from core.jobs.audit_watchdog import maybe_dispatch_aggregate

        result = maybe_dispatch_aggregate(
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
        )
        if result.get("reason") == "promoted_deferred":
            _top_up_page_dispatches(audit_session_id, int(audit_id))
            return False
        dispatched = bool(result.get("dispatched"))
        if dispatched:
            from core.jobs.audit_worker_trace import log_task_finished_handoff

            log_task_finished_handoff(
                audit_session_id=audit_session_id,
                audit_id=int(audit_id),
                task_id=task_id,
                status="aggregating",
                platforms=platforms,
                meta=meta,
            )
        return dispatched
    except Exception as exc:
        logger.warning(
            "aggregate dispatch check failed session=%s: %s",
            audit_session_id,
            exc,
        )
        return False


def _defer_attempt_limit() -> int:
    """Max lease attempt that may still defer-to-end (Phase 5 / AUDIT_DEFER_MAX_ATTEMPTS)."""
    try:
        from core.jobs.audit_task_config import defer_max_attempts

        return max(1, int(defer_max_attempts()))
    except Exception:
        return 1


def _handle_collection_failure(
    *,
    self,
    ledger: Any,
    audit_session_id: str,
    audit_id: int,
    page_id: str,
    url: str,
    attempt: int,
    token: str,
    exc: BaseException,
    platforms: Optional[List[str]],
    interaction_scope: Optional[List[str]],
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Defer first-pass failures to end-of-queue; terminal-fail on retry wave."""
    from core.jobs.audit_worker_trace import log_page_event

    error_message = format_page_collection_error(exc)
    task_id = str(getattr(self.request, "id", "") or "")
    logger.warning(
        "scan_page collection failed url=%s attempt=%s: %s",
        url,
        attempt,
        error_message,
        exc_info=True,
    )
    log_page_event(
        "page_failed",
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        page_url=url,
        page_status="failed",
        platforms=platforms,
        error=error_message,
        meta=meta,
        level=logging.WARNING,
    )
    _persist_page_result_to_db(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        url=url,
        status="failed",
        error_message=error_message,
    )
    if int(attempt) <= _defer_attempt_limit() and hasattr(ledger, "defer_to_end"):
        deferred = ledger.defer_to_end(
            page_id,
            lease_token=token,
            reason=error_message or "collection_failed",
        )
        if deferred:
            _top_up_page_dispatches(
                audit_session_id,
                audit_id,
                platforms=platforms,
                interaction_scope=interaction_scope,
            )
            _dispatch_aggregate_if_drained(
                audit_session_id,
                audit_id,
                task_id=task_id,
                platforms=platforms,
                meta=meta,
            )
            return {
                "ok": False,
                "reason": "collection_deferred",
                "error": error_message,
                "page_id": page_id,
                "url": url,
                "attempt": attempt,
                "deferred": True,
                "dead_lettered": False,
            }

    ledger.fail(
        page_id,
        lease_token=token,
        reason=error_message or "collection_failed",
        requeue=False,
    )
    try:
        from core.jobs.audit_dead_letter import record_dead_letter

        record_dead_letter(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            page_id=str(page_id or ""),
            url=url,
            attempt=int(attempt or 0),
            reason="collection_failed_terminal",
            error=error_message,
            task_id=task_id,
        )
    except Exception as dlq_err:
        logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
    try:
        from core.jobs.audit_worker_trace import HOP_FAIL, log_pipeline_hop

        log_pipeline_hop(
            HOP_FAIL,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            task_id=task_id,
            platforms=platforms,
            page_url=url,
            page_status="failed",
            status="failed",
            error=error_message,
            meta=meta,
            extras={
                "page_id": str(page_id or ""),
                "attempt": int(attempt or 0),
                "reason": "collection_failed_terminal",
                "dead_lettered": True,
            },
            level=logging.WARNING,
        )
    except Exception:
        pass
    _dispatch_aggregate_if_drained(
        audit_session_id,
        audit_id,
        task_id=task_id,
        platforms=platforms,
        meta=meta,
    )
    return {
        "ok": False,
        "reason": "collection_failed",
        "error": error_message,
        "page_id": page_id,
        "url": url,
        "attempt": attempt,
        "deferred": False,
        "requeued": False,
        "dead_lettered": True,
    }


def _collection_is_page_budget_exceeded(collection: Dict[str, Any]) -> bool:
    """True when CDP slice hit the per-page wall-clock budget."""
    if str(collection.get("blocked_reason") or "") == "page_budget_exceeded":
        return True
    for scenario in collection.get("scenarios") or []:
        if not isinstance(scenario, dict):
            continue
        if str(scenario.get("blocked_reason") or "") == "page_budget_exceeded":
            return True
        if str(scenario.get("scenario_id") or "") == "page_budget_exceeded":
            return True
    return False


def _handle_page_budget_exceeded(
    *,
    self,
    ledger: Any,
    audit_session_id: str,
    audit_id: int,
    page_id: str,
    url: str,
    attempt: int,
    token: str,
    collection: Dict[str, Any],
    platforms: Optional[List[str]],
    interaction_scope: Optional[List[str]],
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Defer first-pass page_budget_exceeded; terminal-fail on retry wave.

    Partial scenarios are still persisted so evidence is not lost when the
    retry wave also times out.
    """
    from core.jobs.audit_worker_trace import log_page_event

    reason = "page_budget_exceeded"
    task_id = str(getattr(self.request, "id", "") or "")
    logger.warning(
        "scan_page page budget exceeded url=%s attempt=%s scenarios=%s",
        url,
        attempt,
        collection.get("scenario_count"),
    )
    log_page_event(
        "page_failed",
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        page_url=url,
        page_status="failed",
        platforms=platforms,
        error=reason,
        meta=meta,
        level=logging.WARNING,
    )
    # Keep partial evidence even when we defer or terminal-fail the page.
    try:
        _persist_page_collection_to_audit(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            url=url,
            scenarios=list(collection.get("scenarios") or []),
            inventory=list(collection.get("inventory") or []),
            ok=False,
        )
    except Exception as persist_exc:
        logger.warning(
            "Failed to persist budget-exceeded scenarios for %s: %s",
            url,
            persist_exc,
        )
    _persist_page_result_to_db(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        url=url,
        status="failed",
        error_message=reason,
    )

    if int(attempt) <= _defer_attempt_limit() and hasattr(ledger, "defer_to_end"):
        deferred = ledger.defer_to_end(
            page_id,
            lease_token=token,
            reason=reason,
        )
        if deferred:
            _top_up_page_dispatches(
                audit_session_id,
                audit_id,
                platforms=platforms,
                interaction_scope=interaction_scope,
            )
            _dispatch_aggregate_if_drained(
                audit_session_id,
                audit_id,
                task_id=task_id,
                platforms=platforms,
                meta=meta,
            )
            return {
                "ok": False,
                "reason": "page_budget_deferred",
                "error": reason,
                "page_id": page_id,
                "url": url,
                "attempt": attempt,
                "deferred": True,
                "dead_lettered": False,
                "blocked_reason": reason,
            }

    ledger.fail(
        page_id,
        lease_token=token,
        reason=reason,
        requeue=False,
    )
    try:
        from core.jobs.audit_dead_letter import record_dead_letter

        record_dead_letter(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            page_id=str(page_id or ""),
            url=url,
            attempt=int(attempt or 0),
            reason="page_budget_exceeded_terminal",
            error=reason,
            task_id=task_id,
        )
    except Exception as dlq_err:
        logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
    try:
        from core.jobs.audit_worker_trace import HOP_FAIL, log_pipeline_hop

        log_pipeline_hop(
            HOP_FAIL,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            task_id=task_id,
            platforms=platforms,
            page_url=url,
            page_status="failed",
            status="failed",
            error=reason,
            meta=meta,
            extras={
                "page_id": str(page_id or ""),
                "attempt": int(attempt or 0),
                "reason": "page_budget_exceeded_terminal",
                "dead_lettered": True,
            },
            level=logging.WARNING,
        )
    except Exception:
        pass
    _dispatch_aggregate_if_drained(
        audit_session_id,
        audit_id,
        task_id=task_id,
        platforms=platforms,
        meta=meta,
    )
    return {
        "ok": False,
        "reason": "page_budget_exceeded",
        "error": reason,
        "page_id": page_id,
        "url": url,
        "attempt": attempt,
        "deferred": False,
        "requeued": False,
        "dead_lettered": True,
        "blocked_reason": reason,
    }


def _top_up_page_dispatches(
    audit_session_id: str,
    audit_id: int,
    *,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
    max_new_tasks: Optional[int] = None,
    cooldown_s: Optional[float] = None,
) -> Dict[str, Any]:
    """Dispatch queued pages via shared redispatch helper."""
    return redispatch_queued_pages(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        interaction_scope=interaction_scope,
        cooldown_s=cooldown_s,
        max_new_tasks=max_new_tasks,
    )


@audit_celery_app.task(name="audit.watchdog", bind=True)
def watchdog_durable_audits_task(self) -> Dict[str, Any]:
    """Celery Beat guardian: redispatch queued pages, aggregate, enforce deadline."""
    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    from core.jobs.audit_watchdog import run_watchdog_once

    summary = run_watchdog_once()
    logger.info(
        "audit.watchdog audits=%s redispatched=%s aggregates=%s deadlines=%s",
        summary.get("audits"),
        summary.get("redispatched"),
        summary.get("aggregates"),
        summary.get("deadlines"),
    )
    return {"ok": True, "task_id": self.request.id, **summary}


@audit_celery_app.task(name="audit.sweep_due_schedules", bind=True)
def sweep_due_schedules_task(self) -> Dict[str, Any]:
    """Celery Beat entry: claim due ``AuditScheduleDB`` rows and start audits.

    Runs entirely in a worker — FastAPI does not need to be up. Durable Page/Deep
    scans enqueue further Celery tasks; Tag / non-durable paths start daemon threads.
    """
    from celery.exceptions import Ignore

    from core.jobs.audit_task_config import schedule_beat_enabled

    if not schedule_beat_enabled():
        # Local stale celerybeat-schedule.* OR a foreign Beat on shared Redis
        # can still enqueue this. Raise Ignore so Celery does not emit INFO
        # "succeeded … schedule_beat_disabled" every ~30s.
        logger.debug(
            "audit.sweep_due_schedules skipped (AUDIT_SCHEDULE_BEAT_ENABLED=0)"
        )
        raise Ignore()

    from core.audit.scheduler import process_due_schedules_once_sync

    result = process_due_schedules_once_sync()
    from core.jobs.audit_task_config import record_schedule_sweep_heartbeat

    record_schedule_sweep_heartbeat()
    stuck = recover_stuck_scheduled_audits_sync()
    from core.jobs.audit_stuck_recovery import recover_stuck_durable_audits_sync

    durable_stuck = recover_stuck_durable_audits_sync()
    from core.jobs.audit_enqueue_contract import (
        build_audit_trace_context,
        log_audit_trace,
    )

    log_audit_trace(
        "schedule_sweep",
        {
            **build_audit_trace_context(
                trigger="scheduled",
                execution_source="Celery",
                operation="read",
                status="ok",
                task_id=getattr(getattr(self, "request", None), "id", None),
            ),
            "due_count": result.get("due"),
            "triggered": result.get("triggered"),
            "failed": result.get("failed"),
            "skipped_inactive": result.get("skipped_inactive"),
            "skipped_claimed": result.get("skipped_claimed"),
        },
    )
    logger.info(
        "audit.sweep_due_schedules triggered=%s failed=%s inactive=%s claimed_skip=%s",
        result.get("triggered"),
        result.get("failed"),
        result.get("skipped_inactive"),
        result.get("skipped_claimed"),
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        **result,
        "stuck_recovery": stuck,
        "durable_stuck_recovery": durable_stuck,
    }


@audit_celery_app.task(name="audit.orchestrate_tag_scan", bind=True)
def orchestrate_tag_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
    entry_url: str,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
    project_id: Optional[int] = None,
    show_infrastructure_issues: bool = False,
) -> Dict[str, Any]:
    """Run Tag Scan on a worker (same crawl log folder as Manual Diagnose)."""
    from core.audit.deep_scan.durable_crawl_log import (
        log_durable_event,
        make_durable_audit_logger,
    )
    from core.audit.page_scan.cdp_runner import run_async_with_browser_loop
    from core.audit.scan_types import SCAN_TYPE_TAG
    from core.jobs.audit_worker_trace import (
        log_task_finished_handoff,
        log_task_started,
    )
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "audit_session_id": audit_session_id,
        }
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled", "audit_session_id": audit_session_id}

    platform = (platforms or ["launch"])[0]
    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = log_task_started(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id),
        task_id=task_id,
        platforms=platforms,
        scan_type=SCAN_TYPE_TAG,
    )
    crawl_log = make_durable_audit_logger(
        audit_session_id,
        platforms=platforms,
        project_id=project_id,
        audit_id=int(audit_id or 0),
        task_id=task_id,
    )
    log_durable_event(
        crawl_log,
        f"Tag Scan orchestrator started platform={platform} entry={entry_url}",
        data={
            "phase": "orchestrate_tag_scan",
            "audit_id": audit_id,
            "entry_url": entry_url,
            "platforms": list(platforms or []),
            "trigger": "manual_or_scheduled",
            "scan_type": SCAN_TYPE_TAG,
            "schedule_id": worker_meta.get("schedule_id"),
        },
        url=entry_url,
    )
    try:
        from core.audit.deep_scan.orchestrator import durable_progress_event

        publish_progress_event(
            audit_session_id,
            durable_progress_event(
                audit_session_id,
                event="tag_orchestrator_started",
                payload={
                    "audit_id": audit_id,
                    "entry_url": entry_url,
                    "scan_type": SCAN_TYPE_TAG,
                    "platforms": list(platforms or []),
                    "schedule_id": worker_meta.get("schedule_id"),
                    "task_id": task_id,
                },
            ),
        )
    except Exception as prog_exc:
        logger.debug("tag orchestrator progress skipped: %s", prog_exc)

    request = AnalyticsPresenceAuditRequest(
        project_id=int(project_id or worker_meta.get("project_id") or 0),
        url=entry_url,
        audit_type=platform,
        scan_type=SCAN_TYPE_TAG,
        interaction_scope=list(interaction_scope or []) or None,
        show_infrastructure_issues=bool(show_infrastructure_issues),
    )

    try:
        from core.audit.tag_scan.service import TagScanService

        run_async_with_browser_loop(
            TagScanService().run_tag_scan(
                request,
                audit_session_id,
                int(audit_id),
                interaction_scope=list(interaction_scope or []) or None,
                show_infrastructure_issues=bool(show_infrastructure_issues),
                crawl_log=crawl_log,
            )
        )
    except Exception as tag_exc:
        log_durable_event(
            crawl_log,
            f"Tag Scan orchestrator failed: {tag_exc}",
            level="error",
            data={
                "phase": "orchestrate_tag_scan_failed",
                "audit_id": audit_id,
                "error": str(tag_exc),
            },
            url=entry_url,
        )
        logger.exception(
            "audit.orchestrate_tag_scan failed session=%s: %s",
            audit_session_id,
            tag_exc,
        )
        log_task_finished_handoff(
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            task_id=task_id,
            status="failed",
            platforms=platforms,
            scan_type=SCAN_TYPE_TAG,
            error=str(tag_exc),
            meta=worker_meta,
        )
        try:
            from core.jobs.audit_watchdog import abort_durable_run

            abort_durable_run(
                audit_session_id=audit_session_id,
                audit_id=int(audit_id),
                reason=f"tag_scan_failed:{tag_exc}",
            )
        except Exception as abort_exc:
            logger.warning(
                "tag scan abort after failure skipped session=%s: %s",
                audit_session_id,
                abort_exc,
            )
        return {
            "ok": False,
            "reason": "tag_scan_failed",
            "task_id": self.request.id,
            "audit_session_id": audit_session_id,
            "error": str(tag_exc),
        }

    log_durable_event(
        crawl_log,
        "Tag Scan orchestrator completed",
        data={
            "phase": "orchestrate_tag_scan_completed",
            "audit_id": audit_id,
            "scan_type": SCAN_TYPE_TAG,
        },
        url=entry_url,
    )
    try:
        from core.audit.deep_scan.orchestrator import durable_progress_event

        publish_progress_event(
            audit_session_id,
            durable_progress_event(
                audit_session_id,
                event="tag_orchestrator_completed",
                payload={
                    "audit_id": audit_id,
                    "scan_type": SCAN_TYPE_TAG,
                },
            ),
        )
    except Exception as prog_exc:
        logger.debug("tag orchestrator completion progress skipped: %s", prog_exc)
    logger.info(
        "audit.orchestrate_tag_scan session=%s platform=%s ok=True",
        audit_session_id,
        platform,
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        "scan_type": SCAN_TYPE_TAG,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
    }


@audit_celery_app.task(name="audit.orchestrate_page_scan", bind=True)
def orchestrate_page_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
    urls: List[str],
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Durable Page Scan: seed ledger with 1–5 URLs (no BFS) and fan out scan_page."""
    from core.audit.deep_scan.orchestrator import durable_progress_event, prepare_durable_deep_scan
    from core.audit.scan_types import SCAN_TYPE_PAGE
    from core.jobs.audit_worker_trace import log_task_started

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "audit_session_id": audit_session_id,
        }
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled", "audit_session_id": audit_session_id}

    page_urls = [str(u).strip() for u in (urls or []) if str(u).strip()]
    if not page_urls:
        return {"ok": False, "reason": "no_urls", "audit_session_id": audit_session_id}
    if len(page_urls) > 5:
        page_urls = page_urls[:5]

    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = log_task_started(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id),
        task_id=task_id,
        platforms=platforms,
        scan_type=SCAN_TYPE_PAGE,
    )

    if platforms:
        # Persist platform for watchdog redispatches (launch | gtm | aep_websdk).
        try:
            from core.audit.deep_scan.request_meta import stamp_audit_platforms

            stamp_audit_platforms(
                audit_id=int(audit_id),
                audit_session_id=audit_session_id,
                platforms=platforms,
                audit_type=platforms[0],
            )
        except Exception as stamp_exc:
            logger.debug("page orchestrator platform stamp skipped: %s", stamp_exc)

    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=page_urls,
    )
    try:
        from core.audit.deep_scan.durable_crawl_log import (
            log_durable_event,
            make_durable_audit_logger,
        )

        crawl_log = make_durable_audit_logger(
            audit_session_id,
            platforms=platforms,
            audit_id=int(audit_id or 0),
            task_id=task_id,
        )
        log_durable_event(
            crawl_log,
            f"Page Scan orchestrator started pages={len(page_urls)} "
            f"platforms={list(platforms or [])}",
            data={
                "phase": "orchestrate_page_scan",
                "audit_id": audit_id,
                "page_count": len(page_urls),
                "platforms": list(platforms or []),
                "trigger": "manual_or_scheduled",
                "schedule_id": worker_meta.get("schedule_id"),
            },
            url=page_urls[0] if page_urls else None,
        )
    except Exception as crawl_exc:
        logger.debug("page orchestrator crawl log skipped: %s", crawl_exc)
    _top_up_page_dispatches(
        audit_session_id,
        audit_id,
        platforms=platforms,
        interaction_scope=interaction_scope,
        max_new_tasks=len(page_urls),
    )
    aborted = abort_if_no_page_worker(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id),
    )
    if aborted:
        return {
            "ok": False,
            "reason": "no_audit_page_worker",
            "audit_session_id": audit_session_id,
            "scan_type": "page_scan",
        }
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="page_orchestrator_started",
            payload={
                "audit_id": audit_id,
                "page_count": len(page_urls),
                "scan_type": "page_scan",
                "schedule_id": worker_meta.get("schedule_id"),
                "task_id": task_id,
            },
        ),
    )
    logger.info(
        "audit.orchestrate_page_scan session=%s pages=%s",
        audit_session_id,
        len(page_urls),
    )
    return {"ok": True, "task_id": self.request.id, "scan_type": "page_scan", **meta}


@audit_celery_app.task(name="audit.orchestrate_deep_scan", bind=True)
def orchestrate_deep_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
    entry_url: str,
    urls: Optional[List[str]] = None,
    inventory_seeds: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
    journeys: Optional[List[Dict[str, Any]]] = None,
    requested_page_target: Optional[int] = None,
) -> Dict[str, Any]:
    """Initialize durable state and dispatch discovery or page work."""
    from core.audit.deep_scan.orchestrator import durable_progress_event, prepare_durable_deep_scan
    from core.audit.scan_types import SCAN_TYPE_DEEP
    from core.jobs.audit_worker_trace import log_task_started

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "audit_session_id": audit_session_id,
        }
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled", "audit_session_id": audit_session_id}

    from core.audit.deep_scan.request_meta import (
        normalize_orchestrate_seed_urls,
        stamp_durable_deep_scan_request_meta,
    )

    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = log_task_started(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id),
        task_id=task_id,
        platforms=platforms,
        scan_type=SCAN_TYPE_DEEP,
    )

    seed_urls = normalize_orchestrate_seed_urls(urls, entry_url)
    stamp_durable_deep_scan_request_meta(
        audit_id=int(audit_id),
        audit_session_id=audit_session_id,
        entry_url=entry_url,
        journeys=journeys,
        inventory_seeds=inventory_seeds,
        platforms=platforms,
        audit_type=(platforms[0] if platforms else None),
        requested_page_target=requested_page_target,
    )
    # Only seed known URLs; when None, discover_urls owns CDP BFS (no double seed).
    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=seed_urls,
    )
    try:
        from core.audit.deep_scan.durable_crawl_log import (
            log_durable_event,
            make_durable_audit_logger,
        )

        crawl_log = make_durable_audit_logger(
            audit_session_id,
            platforms=platforms,
            audit_id=int(audit_id or 0),
            task_id=task_id,
        )
        log_durable_event(
            crawl_log,
            f"Deep Scan orchestrator started platform={list(platforms or [])} "
            f"entry={entry_url} deferred_discovery={seed_urls is None}",
            data={
                "phase": "orchestrate_deep_scan",
                "audit_id": audit_id,
                "entry_url": entry_url,
                "platforms": list(platforms or []),
                "discovery_deferred": seed_urls is None,
                "trigger": "manual_or_scheduled",
                "schedule_id": worker_meta.get("schedule_id"),
            },
            url=entry_url,
        )
    except Exception as crawl_exc:
        logger.debug("deep orchestrator crawl log skipped: %s", crawl_exc)
    if seed_urls:
        _top_up_page_dispatches(
            audit_session_id,
            audit_id,
            platforms=platforms,
            interaction_scope=interaction_scope,
            max_new_tasks=len(seed_urls),
        )
    else:
        discover_urls_task.delay(
            audit_session_id,
            entry_url,
            inventory_seeds=inventory_seeds,
            audit_id=audit_id,
            platforms=platforms,
            interaction_scope=interaction_scope,
            requested_page_target=requested_page_target,
        )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="orchestrator_started",
            payload={
                "audit_id": audit_id,
                "entry_url": entry_url,
                "journeys": len(journeys or []),
                "discovery_deferred": seed_urls is None,
                "schedule_id": worker_meta.get("schedule_id"),
                "task_id": task_id,
            },
        ),
    )
    logger.info(
        "audit.orchestrate_deep_scan session=%s state=%s pages=%s deferred_discovery=%s",
        audit_session_id,
        meta.get("state"),
        (meta.get("page_ledger") or {}).get("page_count"),
        seed_urls is None,
    )
    return {"ok": True, "task_id": self.request.id, **meta}


@audit_celery_app.task(name="audit.discover_urls", bind=True)
def discover_urls_task(
    self,
    audit_session_id: str,
    entry_url: str,
    inventory_seeds: Optional[List[str]] = None,
    audit_id: int = 0,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
    requested_page_target: Optional[int] = None,
    force_sitemap_fallback: bool = False,
) -> Dict[str, Any]:
    """Durable discovery task that seeds the page ledger and emits progress.

    Tries CDP Chrome discovery (Windows Proactor-safe); on failure falls back to
    sitemap/inventory seeds so Launch / GTM / AEP Deep Scans still multi-page.
    """
    from celery.exceptions import SoftTimeLimitExceeded

    from core.audit.deep_scan.discovery_batch import DiscoveryBatchPublisher
    from core.audit.deep_scan.discovery_runtime import discover_urls_with_chrome_or_fallback
    from core.audit.deep_scan.durable_crawl_log import (
        log_durable_event,
        make_durable_audit_logger,
    )
    from core.audit.deep_scan.inventory_reconciler import reconcile_inventory
    from core.audit.deep_scan.orchestrator import durable_progress_event
    from core.audit.deep_scan.page_ledger import get_page_ledger
    from core.audit.deep_scan.service import DeepScanService
    from core.audit.deep_scan.state_machine import (
        DISCOVERING,
        QUEUING_PAGES,
        SCANNING_PAGES,
        get_state_machine,
        persist_snapshot_to_redis,
    )
    from core.audit.depth_limits import effective_discovery_max_pages

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled"}

    from core.audit.scan_types import SCAN_TYPE_DEEP
    from core.jobs.audit_worker_trace import log_task_started

    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = log_task_started(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id or 0),
        task_id=task_id,
        platforms=platforms,
        scan_type=SCAN_TYPE_DEEP,
    )

    crawl_log = make_durable_audit_logger(
        audit_session_id,
        platforms=platforms,
        audit_id=int(audit_id or 0),
        task_id=task_id,
    )
    log_durable_event(
        crawl_log,
        f"audit.discover_urls started entry={entry_url} platforms={list(platforms or [])} "
        f"force_sitemap_fallback={bool(force_sitemap_fallback)}",
        data={
            "phase": "discover_urls",
            "entry_url": entry_url,
            "platforms": list(platforms or []),
            "audit_id": audit_id,
            "force_sitemap_fallback": bool(force_sitemap_fallback),
            "schedule_id": worker_meta.get("schedule_id"),
        },
        url=entry_url,
    )

    machine = get_state_machine(audit_session_id)
    if machine.state == "CREATED":
        persist_snapshot_to_redis(machine.transition(DISCOVERING, reason="discover_task"))
        try:
            from core.audit.deep_scan.request_meta import stamp_durable_phase

            stamp_durable_phase(
                audit_session_id=audit_session_id,
                phase=DISCOVERING,
                audit_id=int(audit_id) if audit_id else None,
            )
        except Exception:
            pass
    elif machine.state not in {DISCOVERING, QUEUING_PAGES, SCANNING_PAGES}:
        log_durable_event(
            crawl_log,
            f"discover_urls aborted invalid_state={machine.state}",
            level="warning",
            data={"state": machine.state},
            url=entry_url,
        )
        return {
            "ok": False,
            "reason": f"invalid_state:{machine.state}",
            "audit_session_id": audit_session_id,
        }

    limits = load_audit_task_limits()
    ledger = get_page_ledger(
        audit_session_id, lease_ttl_seconds=limits.visibility_timeout
    )
    if hasattr(ledger, "set_discovery_open"):
        ledger.set_discovery_open(True)

    batch_publisher = DiscoveryBatchPublisher(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id or 0),
        platforms=platforms,
        interaction_scope=interaction_scope,
    )

    try:
        try:
            discovered = discover_urls_with_chrome_or_fallback(
                audit_session_id=audit_session_id,
                entry_url=entry_url,
                inventory_seeds=inventory_seeds,
                platforms=platforms,
                requested_page_target=requested_page_target,
                audit_logger=crawl_log,
                force_sitemap_fallback=bool(force_sitemap_fallback),
                url_batch_callback=batch_publisher.offer,
            )
        except SoftTimeLimitExceeded:
            log_durable_event(
                crawl_log,
                "discover_urls soft time limit exceeded; falling back to sitemap seeds",
                level="warning",
                data={"phase": "discover_urls_soft_timeout"},
                url=entry_url,
            )
            discovered = discover_urls_with_chrome_or_fallback(
                audit_session_id=audit_session_id,
                entry_url=entry_url,
                inventory_seeds=inventory_seeds,
                platforms=platforms,
                requested_page_target=requested_page_target,
                audit_logger=crawl_log,
                force_sitemap_fallback=True,
                url_batch_callback=batch_publisher.offer,
            )
        seed_sources = discovered["seed_sources"]
        rendered_urls = list(discovered["rendered_urls"] or [])
        frontier_empty = bool(discovered["frontier_empty"])
        discovery_meta = dict(discovered.get("discovery_meta") or {})
        discovery_mode = str(discovered.get("discovery_mode") or "")

        reconciled = reconcile_inventory(
            entry_url=entry_url,
            rendered_urls=rendered_urls,
            inventory_seeds=seed_sources.get("inventory_seeds") or None,
            sitemap_urls=seed_sources.get("sitemap") or None,
            historical_urls=seed_sources.get("historical") or None,
            bfs_frontier_empty=frontier_empty,
            limit=int(
                effective_discovery_max_pages(
                    requested_page_target=requested_page_target
                )
            ),
        )
        reconciliation_meta = reconciled.as_metadata()
        reconciliation_meta.update(discovery_meta)
        page_cap = int(
            effective_discovery_max_pages(requested_page_target=requested_page_target)
        )
        reconciliation_meta["requested_page_target"] = page_cap
        reconciliation_meta["discovery_max_pages"] = page_cap
        reconciliation_meta["progressive_batch_flushed"] = int(
            batch_publisher.flushed_count
        )
        reconciliation_meta["progressive_batch_events"] = int(
            batch_publisher.flush_events
        )
        if audit_id:
            DeepScanService()._stamp_discovery_source(
                audit_id=int(audit_id),
                audit_session_id=audit_session_id,
                discovery_source=discovery_mode
                or (
                    "cdp_bfs"
                    if discovery_meta.get("discovery_engine") == "cdp_chrome"
                    else "seed_inventory"
                ),
                discovered_count=len(reconciled.urls),
                reconciliation_meta=reconciliation_meta,
            )

        # Final idempotent enqueue of reconciled inventory + leftover batch buffer.
        batch_publisher.offer(reconciled.urls)
        batch_publisher.flush_remaining()
        if machine.state == DISCOVERING:
            persist_snapshot_to_redis(
                machine.transition(
                    QUEUING_PAGES,
                    fencing_token=machine.fencing_token,
                    reason="discovery_urls_stable",
                )
            )
            try:
                from core.audit.deep_scan.request_meta import stamp_durable_phase

                stamp_durable_phase(
                    audit_session_id=audit_session_id,
                    phase=QUEUING_PAGES,
                    audit_id=int(audit_id) if audit_id else None,
                )
            except Exception:
                pass
        added = ledger.enqueue_urls(reconciled.urls)
        if machine.state != SCANNING_PAGES:
            persist_snapshot_to_redis(
                machine.transition(
                    SCANNING_PAGES,
                    fencing_token=machine.fencing_token,
                    reason="page_tasks_seeded",
                )
            )
            try:
                from core.audit.deep_scan.request_meta import stamp_durable_phase

                stamp_durable_phase(
                    audit_session_id=audit_session_id,
                    phase=SCANNING_PAGES,
                    audit_id=int(audit_id) if audit_id else None,
                )
            except Exception:
                pass
        _top_up_page_dispatches(
            audit_session_id,
            audit_id,
            platforms=platforms,
            interaction_scope=interaction_scope,
            max_new_tasks=max(len(reconciled.urls), 1),
        )
        publish_progress_event(
            audit_session_id,
            durable_progress_event(
                audit_session_id,
                event="discovery_completed",
                payload={
                    "source_counts": dict(reconciled.source_counts),
                    "orphan_candidates": list(reconciled.orphan_candidates),
                    "added_pages": added,
                    "progressive_batch_flushed": int(batch_publisher.flushed_count),
                    "progressive_batch_events": int(batch_publisher.flush_events),
                    "frontier_empty": bool(reconciled.bfs_frontier_empty),
                    "inventory_truncated": bool(
                        reconciliation_meta.get("inventory_truncated")
                    ),
                    "discovery_max_pages": reconciliation_meta.get("discovery_max_pages"),
                    "discovery_engine": discovery_mode,
                    "discovery_platform": discovered.get("platform"),
                },
            ),
        )
        logger.info(
            "discover_urls completed session=%s mode=%s platform=%s "
            "reconciled=%s enqueued=%s progressive_flushed=%s",
            audit_session_id,
            discovery_mode,
            discovered.get("platform"),
            len(reconciled.urls),
            added,
            batch_publisher.flushed_count,
        )
        log_durable_event(
            crawl_log,
            f"discover_urls completed mode={discovery_mode} "
            f"platform={discovered.get('platform')} reconciled={len(reconciled.urls)} "
            f"enqueued={added} progressive_flushed={batch_publisher.flushed_count}",
            data={
                "phase": "discovery_completed",
                "discovery_mode": discovery_mode,
                "platform": discovered.get("platform"),
                "reconciled": len(reconciled.urls),
                "enqueued": added,
                "progressive_batch_flushed": int(batch_publisher.flushed_count),
                "progressive_batch_events": int(batch_publisher.flush_events),
                "source_counts": dict(reconciled.source_counts),
            },
            url=entry_url,
        )
        return {
            "ok": True,
            "task_id": self.request.id,
            "audit_session_id": audit_session_id,
            "urls": list(reconciled.urls),
            "state": machine.state,
            "source_counts": dict(reconciled.source_counts),
            "orphan_candidates": list(reconciled.orphan_candidates),
            "frontier_empty": bool(reconciled.bfs_frontier_empty),
            "inventory_truncated": bool(reconciliation_meta.get("inventory_truncated")),
            "discovery_max_pages": reconciliation_meta.get("discovery_max_pages"),
            "discovery_engine": discovery_mode,
            "enqueued": added,
            "progressive_batch_flushed": int(batch_publisher.flushed_count),
            "progressive_batch_events": int(batch_publisher.flush_events),
        }
    finally:
        if hasattr(ledger, "set_discovery_open"):
            try:
                ledger.set_discovery_open(False)
            except Exception:
                pass
        try:
            batch_publisher.flush_remaining()
        except Exception:
            pass


@audit_celery_app.task(name="audit.scan_page", bind=True, max_retries=1)
def scan_page_task(
    self,
    audit_session_id: str,
    audit_id: int,
    page_id: str,
    url: str,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
    safety_policy_version: str = "",
    attempt: int = 1,
    lease_token: str = "",
) -> Dict[str, Any]:
    """Lease a page, run CDP collection, persist, and release durably."""
    from core.audit.deep_scan.durable_crawl_log import (
        log_durable_event,
        make_durable_audit_logger,
    )
    from core.audit.deep_scan.orchestrator import durable_progress_event
    from core.audit.deep_scan.page_ledger import get_page_ledger

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled", "audit_session_id": audit_session_id}

    from core.jobs.audit_worker_trace import (
        load_audit_worker_meta,
        log_page_event,
        log_platform_scan_result,
        resolve_platform,
        summarize_page_collection,
    )

    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = load_audit_worker_meta(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
    )

    crawl_log = make_durable_audit_logger(
        audit_session_id,
        platforms=platforms,
        audit_id=int(audit_id or 0),
        task_id=task_id,
    )

    from core.audit.deep_scan.durable_crawl_log import audit_type_for_platforms
    from core.interaction.detection_logger import (
        get_interaction_detection_run,
        start_interaction_detection_run,
    )

    run_log = get_interaction_detection_run(audit_session_id)
    if run_log is None:
        run_log = start_interaction_detection_run(
            audit_session_id,
            audit_type_for_platforms(platforms),
            project_id=getattr(crawl_log, "project_id", None),
            initial_url=url,
        )

    ledger = get_page_ledger(audit_session_id)
    snapshot = ledger.snapshot()
    for existing in snapshot.pages:
        if existing.url == url and existing.status == "completed":
            _dispatch_aggregate_if_drained(
                audit_session_id,
                audit_id,
                task_id=task_id,
                platforms=platforms,
                meta=worker_meta,
            )
            return {
                "ok": True,
                "task_id": self.request.id,
                "audit_session_id": audit_session_id,
                "audit_id": audit_id,
                "page_id": existing.page_id,
                "url": url,
                "attempt": existing.attempt,
                "status": "already_completed",
            }

    token = lease_token
    if not token:
        # Prefer exact page_id/url lease — FIFO lease_next mismatched dispatched URLs
        # and caused silent no_lease stalls until watchdog redispatch.
        leased = _acquire_scan_page_lease(
            ledger,
            page_id=str(page_id or ""),
            url=str(url or ""),
            worker_id=str(self.request.id or "eager"),
        )
        if leased is None:
            # Another worker may have finished the last page — don't wait on Beat.
            _dispatch_aggregate_if_drained(
                audit_session_id,
                audit_id,
                task_id=task_id,
                platforms=platforms,
                meta=worker_meta,
            )
            return {
                "ok": False,
                "reason": "no_lease",
                "audit_session_id": audit_session_id,
                "page_id": page_id,
                "url": url,
            }
        page_id = leased.page_id
        token = leased.lease_token
        attempt = leased.attempt
        url = leased.url

    try:
        from core.jobs.audit_worker_trace import HOP_LEASE, log_pipeline_hop

        log_pipeline_hop(
            HOP_LEASE,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            task_id=task_id,
            platforms=platforms,
            page_url=str(url or ""),
            page_status="leased",
            status="leased",
            meta=worker_meta,
            extras={
                "page_id": str(page_id or ""),
                "lease_token": str(token or "")[:16],
                "attempt": int(attempt or 0),
                "queue": "audit-page",
            },
        )
    except Exception:
        pass

    if is_cancel_requested(audit_session_id):
        ledger.fail(page_id, lease_token=token, reason="cancelled", requeue=False)
        _dispatch_aggregate_if_drained(
            audit_session_id,
            audit_id,
            task_id=task_id,
            platforms=platforms,
            meta=worker_meta,
        )
        return {
            "ok": False,
            "reason": "cancelled",
            "page_id": page_id,
            "url": url,
            "attempt": attempt,
        }

    limits = load_audit_task_limits()
    gate = get_domain_concurrency_gate()
    acquired = gate.acquire(url, timeout_s=min(30.0, float(limits.page_soft)))
    if not acquired:
        # Phase 13.2: keep the lease and return the task to the queue via Celery
        # retry — do not fail(requeue=True) without a replacement dispatch.
        from core.jobs.audit_task_config import (
            audit_run_deadline_seconds,
            domain_busy_retry_countdown_seconds,
        )

        countdown = domain_busy_retry_countdown_seconds()
        # Bound retries loosely by run deadline / page soft limit.
        max_retries = max(
            20,
            int(audit_run_deadline_seconds(page_count=1) / max(1.0, countdown)),
        )
        logger.info(
            "domain concurrency busy url=%s; celery retry in %.2ss",
            url,
            countdown,
        )
        raise self.retry(
            countdown=countdown,
            max_retries=max_retries,
            exc=RuntimeError("domain_concurrency_busy"),
            args=(audit_session_id, audit_id, page_id, url),
            kwargs={
                "platforms": platforms,
                "interaction_scope": interaction_scope,
                "safety_policy_version": safety_policy_version,
                "attempt": attempt,
                "lease_token": token,
            },
        )

    log_page_event(
        "page_started",
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        task_id=task_id,
        page_url=url,
        page_status="started",
        platforms=platforms,
        meta=worker_meta,
    )
    log_durable_event(
        crawl_log,
        f"scan_page started page_id={page_id} attempt={attempt} "
        f"platforms={list(platforms or [])}",
        data={
            "phase": "scan_page",
            "page_id": page_id,
            "attempt": attempt,
            "platforms": list(platforms or []),
            "audit_id": audit_id,
            "schedule_id": worker_meta.get("schedule_id"),
            "task_id": task_id,
        },
        url=url,
    )

    collection: Dict[str, Any] = {}
    try:
        try:
            live_snap = ledger.snapshot()
            from core.audit.coverage.progress import ScanProgressTracker

            page_progress = ScanProgressTracker(
                audit_id=int(audit_id or 0),
                audit_session_id=audit_session_id,
                total_pages=max(1, int(live_snap.page_count or 1)),
                scan_type=str(worker_meta.get("scan_type") or "") or None,
            )
            page_progress.completed_pages = max(0, int(live_snap.completed_count or 0))
            collection = execute_page_collection(
                url,
                platforms=platforms,
                interaction_scope=interaction_scope,
                audit_logger=crawl_log,
                on_progress=page_progress.callback_for_page(
                    url, int(live_snap.completed_count or 0) + 1
                ),
            )
            page_progress.complete_page(
                url,
                scenario_count=int(collection.get("scenario_count") or 0),
                passed_count=int(collection.get("passed_count") or 0),
                failed_count=int(collection.get("failed_count") or 0),
                increment_completed=False,
            )
        except Exception as exc:
            log_durable_event(
                crawl_log,
                f"scan_page collection failed attempt={attempt}: "
                f"{format_page_collection_error(exc)}",
                level="warning",
                data={
                    "phase": "scan_page_failed",
                    "page_id": page_id,
                    "attempt": attempt,
                    "error": format_page_collection_error(exc),
                },
                url=url,
            )
            return _handle_collection_failure(
                self=self,
                ledger=ledger,
                audit_session_id=audit_session_id,
                audit_id=audit_id,
                page_id=page_id,
                url=url,
                attempt=attempt,
                token=token,
                exc=exc,
                platforms=platforms,
                interaction_scope=interaction_scope,
                meta=worker_meta,
            )

        # Phase 3: soft page-budget timeout — defer first pass, fail on retry.
        if _collection_is_page_budget_exceeded(collection):
            log_durable_event(
                crawl_log,
                f"scan_page page_budget_exceeded attempt={attempt}",
                level="warning",
                data={
                    "phase": "scan_page_budget_exceeded",
                    "page_id": page_id,
                    "attempt": attempt,
                    "scenario_count": collection.get("scenario_count"),
                },
                url=url,
            )
            return _handle_page_budget_exceeded(
                self=self,
                ledger=ledger,
                audit_session_id=audit_session_id,
                audit_id=audit_id,
                page_id=page_id,
                url=url,
                attempt=attempt,
                token=token,
                collection=collection,
                platforms=platforms,
                interaction_scope=interaction_scope,
                meta=worker_meta,
            )

        platform_id = resolve_platform(platforms, worker_meta) or "launch"
        log_platform_scan_result(
            platform=platform_id,
            status="ok" if bool(collection.get("ok", True)) else "failed",
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            task_id=task_id,
            scan_type=worker_meta.get("scan_type"),
            summary=summarize_page_collection(collection),
            meta=worker_meta,
        )

        # Persist before ledger.complete so a DB failure leaves the page
        # retryable (Phase 12 — do not mark drained without durable rows).
        collection_ok = bool(collection.get("ok", True))
        _persist_page_result_to_db(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            url=url,
            status="completed" if collection_ok else "failed",
            error_message="" if collection_ok else str(
                collection.get("error") or "scenario_failures"
            ),
        )
        if not collection_ok:
            log_page_event(
                "page_failed",
                audit_session_id=audit_session_id,
                audit_id=audit_id,
                task_id=task_id,
                page_url=url,
                page_status="failed",
                platforms=platforms,
                error=str(collection.get("error") or "scenario_failures"),
                meta=worker_meta,
                level=logging.WARNING,
            )
            # Soft-fail: collection returned without raising but marked not-ok.
            try:
                from core.jobs.audit_dead_letter import record_dead_letter

                record_dead_letter(
                    audit_session_id=audit_session_id,
                    audit_id=audit_id,
                    page_id=str(page_id or ""),
                    url=url,
                    attempt=int(attempt or 0),
                    reason="collection_soft_fail",
                    error=str(collection.get("error") or "scenario_failures"),
                    task_id=task_id,
                )
            except Exception as dlq_err:
                logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
        try:
            from core.audit.coverage.interaction_recorder import persist_slice_interactions_to_db

            persist_slice_interactions_to_db(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                page_url=url,
                inventory=list(collection.get("inventory") or []),
                scenarios=list(collection.get("scenarios") or []),
            )
        except Exception as interaction_err:
            logger.warning(
                "Failed to persist interaction ledger for %s: %s",
                url,
                interaction_err,
            )
        _persist_page_collection_to_audit(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            url=url,
            scenarios=list(collection.get("scenarios") or []),
            inventory=list(collection.get("inventory") or []),
            ok=bool(collection.get("ok", True)),
        )
        live_snap = ledger.snapshot()
        if run_log is not None:
            try:
                run_log.url_start(
                    url,
                    url_index=int(live_snap.completed_count) + 1,
                    total_urls=max(1, int(live_snap.page_count)),
                    engine_label="durable_page_scan",
                )
                run_log.stage(url, "cdp_collect", "completed" if collection_ok else "failed")
                run_log.page_interaction_rollup(
                    url,
                    inventory=list(collection.get("inventory") or []),
                    scenarios=list(collection.get("scenarios") or []),
                )
            except Exception as rollup_err:
                logger.debug(
                    "interaction detection rollup skipped url=%s: %s",
                    url,
                    rollup_err,
                )
        persist_one_url_live(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            source_url=url,
            scenarios=list(collection.get("scenarios") or []),
            completed_urls=int(live_snap.completed_count) + 1,
            total_urls=max(1, int(live_snap.page_count)),
        )

        ok = ledger.complete(page_id, lease_token=token)
        if not ok:
            ledger.fail(page_id, lease_token=token, reason="lease_mismatch", requeue=False)
            try:
                from core.jobs.audit_dead_letter import record_dead_letter

                record_dead_letter(
                    audit_session_id=audit_session_id,
                    audit_id=audit_id,
                    page_id=str(page_id or ""),
                    url=url,
                    attempt=int(attempt or 0),
                    reason="lease_mismatch",
                    error="lease_mismatch",
                    task_id=task_id,
                )
            except Exception as dlq_err:
                logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
            try:
                from core.jobs.audit_worker_trace import HOP_FAIL, log_pipeline_hop

                log_pipeline_hop(
                    HOP_FAIL,
                    audit_session_id=audit_session_id,
                    audit_id=int(audit_id),
                    task_id=task_id,
                    platforms=platforms,
                    page_url=url,
                    page_status="failed",
                    status="failed",
                    error="lease_mismatch",
                    meta=worker_meta,
                    extras={
                        "page_id": str(page_id or ""),
                        "attempt": int(attempt or 0),
                        "reason": "lease_mismatch",
                        "dead_lettered": True,
                    },
                    level=logging.WARNING,
                )
            except Exception:
                pass
            _dispatch_aggregate_if_drained(
                audit_session_id,
                audit_id,
                task_id=task_id,
                platforms=platforms,
                meta=worker_meta,
            )
            return {
                "ok": False,
                "reason": "lease_mismatch",
                "page_id": page_id,
                "url": url,
                "attempt": attempt,
                "dead_lettered": True,
            }

        try:
            from core.jobs.audit_worker_trace import HOP_COMPLETE, log_pipeline_hop

            log_pipeline_hop(
                HOP_COMPLETE,
                audit_session_id=audit_session_id,
                audit_id=int(audit_id),
                task_id=task_id,
                platforms=platforms,
                page_url=url,
                page_status="completed",
                status="completed",
                meta=worker_meta,
                extras={
                    "page_id": str(page_id or ""),
                    "attempt": int(attempt or 0),
                    "collection_ok": bool(collection_ok),
                },
            )
        except Exception:
            pass

        publish_progress_event(
            audit_session_id,
            durable_progress_event(
                audit_session_id,
                event="page_completed",
                payload={
                    "audit_id": audit_id,
                    "page_id": page_id,
                    "url": url,
                    "attempt": attempt,
                    "platforms": list(platforms or []),
                    "interaction_scope": list(interaction_scope or []),
                    "safety_policy_version": safety_policy_version,
                    "collection_mode": collection.get("mode"),
                    "scenario_count": collection.get("scenario_count"),
                    "schedule_id": worker_meta.get("schedule_id"),
                    "task_id": task_id,
                },
            ),
        )
        page_status = "passed" if collection_ok else "failed"
        log_page_event(
            "page_completed",
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            task_id=task_id,
            page_url=url,
            page_status=page_status,
            platforms=platforms,
            meta=worker_meta,
            level=logging.WARNING if not collection_ok else logging.INFO,
        )
        log_durable_event(
            crawl_log,
            f"scan_page completed mode={collection.get('mode')} "
            f"scenarios={collection.get('scenario_count')} "
            f"failed={collection.get('failed_count', 0)} "
            f"passed={collection.get('passed_count', 0)}",
            data={
                "phase": "scan_page_completed",
                "page_id": page_id,
                "attempt": attempt,
                "mode": collection.get("mode"),
                "scenario_count": collection.get("scenario_count"),
                "failed_count": collection.get("failed_count", 0),
                "passed_count": collection.get("passed_count", 0),
                "ok": collection_ok,
            },
            url=url,
        )
        _dispatch_aggregate_if_drained(
            audit_session_id,
            audit_id,
            task_id=task_id,
            platforms=platforms,
            meta=worker_meta,
        )
        return {
            "ok": True,
            "task_id": self.request.id,
            "audit_session_id": audit_session_id,
            "audit_id": audit_id,
            "page_id": page_id,
            "url": url,
            "attempt": attempt,
            "status": "completed",
            "collection": {
                "mode": collection.get("mode"),
                "scenario_count": collection.get("scenario_count"),
                "failed_count": collection.get("failed_count", 0),
            },
        }
    finally:
        gate.release(url)


def _log_aggregate_started(
    *,
    audit_session_id: str,
    audit_id: int,
    task_id: str,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Emit Phase 07 ``aggregate_started`` with correlation fields."""
    from datetime import datetime, timezone

    from core.jobs.audit_enqueue_contract import (
        build_audit_trace_context,
        log_audit_trace,
    )
    from core.jobs.audit_worker_trace import load_audit_worker_meta

    worker_meta = meta if meta is not None else load_audit_worker_meta(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
    )
    log_audit_trace(
        "aggregate_started",
        build_audit_trace_context(
            project_id=worker_meta.get("project_id"),
            schedule_id=worker_meta.get("schedule_id"),
            audit_session_id=audit_session_id,
            audit_id=int(audit_id or 0),
            task_id=task_id or None,
            platform=worker_meta.get("platform"),
            scan_type=worker_meta.get("scan_type"),
            trigger=worker_meta.get("trigger"),
            execution_source="Celery",
            operation="update",
            status="aggregating",
            result_id=int(audit_id or 0),
            started_at=datetime.now(timezone.utc).isoformat(),
        ),
    )
    try:
        from core.jobs.audit_worker_trace import HOP_AGGREGATE, log_pipeline_hop

        log_pipeline_hop(
            HOP_AGGREGATE,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id or 0),
            task_id=task_id or None,
            status="aggregating",
            meta=worker_meta,
            extras={"queue": "audit-aggregate"},
        )
    except Exception:
        pass
    return worker_meta


def _fail_closed_aggregate_terminal(
    *,
    audit_session_id: str,
    audit_id: int,
    finish_scan_type: str,
    verification: Any,
    schedule_id: Optional[int] = None,
) -> Dict[str, Any]:
    """If finish/fallback did not persist, write terminal FAIL (Phase 07)."""
    if isinstance(verification, dict) and verification.get("ok"):
        return verification
    fail_reason = ""
    if isinstance(verification, dict):
        fail_reason = str(
            verification.get("reason") or verification.get("error") or ""
        )
    if not fail_reason:
        fail_reason = "aggregate_finish_unavailable"
    try:
        from core.audit.aggregation.runtime_finish import (
            persist_terminal_audit_failure,
        )

        persisted = persist_terminal_audit_failure(
            audit_id=int(audit_id or 0),
            audit_session_id=audit_session_id,
            reason=fail_reason[:1000],
            phase="aggregate_scan",
            scan_type=finish_scan_type,
            schedule_id=schedule_id,
            scheduled=True if schedule_id is not None else None,
            recommendations=[
                f"Audit failed during result aggregation: {fail_reason[:500]}"
            ],
        )
        out = dict(verification) if isinstance(verification, dict) else {}
        out.update(
            {
                "ok": False,
                "reason": fail_reason,
                "terminal_failure_persisted": bool(persisted),
                "overall_status": "FAILED" if persisted else out.get("overall_status"),
            }
        )
        return out
    except Exception as terminal_err:
        logger.warning(
            "Aggregate terminal FAIL persist failed session=%s: %s",
            audit_session_id,
            terminal_err,
        )
        return verification if isinstance(verification, dict) else {
            "ok": False,
            "reason": fail_reason,
        }


@audit_celery_app.task(name="audit.aggregate_scan", bind=True)
def aggregate_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
) -> Dict[str, Any]:
    """Mark the durable scan finished only after the ledger is drained."""
    from core.audit.deep_scan.orchestrator import (
        durable_progress_event,
        mark_durable_scan_finished,
    )
    from core.audit.deep_scan.page_ledger import get_page_ledger
    from core.audit.deep_scan.state_machine import (
        AGGREGATING,
        COMPLETED,
        FAILED,
        PARTIAL,
        SCANNING_PAGES,
        get_state_machine,
        persist_snapshot_to_redis,
    )

    task_id = str(getattr(self.request, "id", "") or "")
    worker_meta = _log_aggregate_started(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id or 0),
        task_id=task_id,
    )

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled"}

    ledger = get_page_ledger(audit_session_id)
    ledger.reconcile_stale_leases()
    snap = ledger.snapshot()
    if not ledger.is_drain_complete():
        return {
            "ok": False,
            "reason": "ledger_not_drained",
            "audit_session_id": audit_session_id,
            "audit_id": audit_id,
            "ledger": snap.as_dict(),
        }

    machine = get_state_machine(audit_session_id)
    if machine.state in {COMPLETED, PARTIAL, FAILED}:
        return {
            "ok": True,
            "task_id": self.request.id,
            "audit_session_id": audit_session_id,
            "audit_id": audit_id,
            "ledger": snap.as_dict(),
            "state": machine.snapshot().as_dict(),
        }
    if machine.state == SCANNING_PAGES:
        persist_snapshot_to_redis(
            machine.transition(
                AGGREGATING,
                fencing_token=machine.fencing_token,
                reason="ledger_drained",
            )
        )

    # Phase 5: execute stamped journeys after durable page drain.
    try:
        import asyncio

        from sqlmodel import select

        from core.audit.deep_scan.journey_executor import execute_journeys_for_scan
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        journeys = []
        entry_url = ""
        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is not None:
                technical = dict(audit.technical_details or {})
                journeys = list(technical.get("journeys") or [])
                entry_url = str(
                    technical.get("initial_url")
                    or technical.get("entry_url")
                    or (snap.pages[0].url if snap.pages else "")
                )
        pending = [
            j
            for j in journeys
            if isinstance(j, dict) and not j.get("executed")
        ]
        if pending:
            asyncio.run(
                execute_journeys_for_scan(
                    journeys=pending,
                    entry_url=entry_url,
                    audit_id=audit_id,
                    audit_session_id=audit_session_id,
                )
            )
    except Exception as journey_err:
        logger.warning(
            "Durable journey execution failed session=%s: %s",
            audit_session_id,
            journey_err,
        )

    # Phase 6: aggregator → ExactValidation → gate → persist → audit_completed WS.
    from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE

    verification: Dict[str, Any] = {}
    finish_scan_type = SCAN_TYPE_DEEP
    try:
        from sqlmodel import select

        from core.audit.aggregation.runtime_finish import run_finish_runtime_verification
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        project_id = 0
        frontier_empty = True
        inventory_truncated = False
        discovery_max_pages = None
        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is not None:
                project_id = int(getattr(audit, "project_id", 0) or 0)
                evidence = dict(getattr(audit, "evidence_summary", None) or {})
                technical = dict(getattr(audit, "technical_details", None) or {})
                recon = dict(technical.get("inventory_reconciliation") or {})
                inventory_truncated = bool(
                    evidence.get("inventory_truncated")
                    or technical.get("inventory_truncated")
                    or recon.get("inventory_truncated")
                )
                frontier_empty = not inventory_truncated and bool(
                    evidence.get("bfs_frontier_empty", True)
                )
                discovery_max_pages = (
                    evidence.get("discovery_max_pages")
                    or technical.get("discovery_max_pages")
                    or recon.get("discovery_max_pages")
                )
                persisted_scan = str(
                    technical.get("scan_type") or evidence.get("scan_type") or ""
                ).strip().lower()
                if persisted_scan == SCAN_TYPE_PAGE:
                    finish_scan_type = SCAN_TYPE_PAGE

        verification = run_finish_runtime_verification(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=finish_scan_type,
            project_id=project_id,
            run_ev=True,
            emit_websocket=True,
            frontier_empty=frontier_empty,
            inventory_truncated=inventory_truncated,
            discovery_max_pages=discovery_max_pages,
        )
    except Exception as verify_err:
        logger.warning(
            "Durable verification spine failed session=%s: %s",
            audit_session_id,
            verify_err,
        )
        verification = {"ok": False, "reason": str(verify_err)}
        try:
            from core.audit.aggregation.runtime_finish import (
                persist_best_effort_terminal_result,
            )

            verification = persist_best_effort_terminal_result(
                audit_id=int(audit_id),
                audit_session_id=audit_session_id,
                scan_type=finish_scan_type,
                failure_reason=str(verify_err),
            ) or verification
        except Exception as fallback_err:
            logger.warning(
                "Best-effort terminal persist failed session=%s: %s",
                audit_session_id,
                fallback_err,
            )
            verification = {
                "ok": False,
                "reason": f"finish_and_fallback_failed: {fallback_err}",
            }

    verification = _fail_closed_aggregate_terminal(
        audit_session_id=audit_session_id,
        audit_id=int(audit_id or 0),
        finish_scan_type=finish_scan_type,
        verification=verification,
        schedule_id=worker_meta.get("schedule_id"),
    )
    try:
        from core.audit.aggregation.runtime_finish import log_partial_failure_summary

        log_partial_failure_summary(
            audit_id=int(audit_id or 0),
            audit_session_id=audit_session_id,
            failed_page_count=int(getattr(snap, "failed_count", 0) or 0),
            schedule_id=worker_meta.get("schedule_id"),
            continued=True,
        )
    except Exception:
        pass

    gate_status = str(
        (verification.get("completeness_status") if isinstance(verification, dict) else None)
        or ""
    ).lower()

    from core.audit.deep_scan.durable_status import (
        apply_deep_scan_outcome_report,
        build_deep_scan_outcome_report,
        discovery_meta_from_audit_maps,
        resolve_durable_finish_outcome,
    )
    from core.audit.deep_scan.request_meta import stamp_durable_phase

    outcome_report: Dict[str, Any] = {}
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is not None:
                evidence = dict(getattr(audit, "evidence_summary", None) or {})
                technical = dict(getattr(audit, "technical_details", None) or {})
                discovery_meta = discovery_meta_from_audit_maps(evidence, technical)
                outcome_report = build_deep_scan_outcome_report(
                    ledger_snap=snap,
                    discovery_meta=discovery_meta,
                    completeness_status=gate_status
                    or str(evidence.get("completeness_status") or ""),
                )
                if not gate_status:
                    gate_status = str(
                        outcome_report.get("completeness_status") or ""
                    ).lower()
                evidence_out, technical_out = apply_deep_scan_outcome_report(
                    evidence, technical, outcome_report
                )
                audit.evidence_summary = evidence_out
                audit.technical_details = technical_out
                flag_modified(audit, "evidence_summary")
                flag_modified(audit, "technical_details")
                session.add(audit)
                session.commit()
    except Exception as outcome_err:
        logger.warning(
            "Deep Scan PARTIAL outcome stamp failed session=%s: %s",
            audit_session_id,
            outcome_err,
        )
        outcome_report = build_deep_scan_outcome_report(
            ledger_snap=snap,
            completeness_status=gate_status,
        )

    durable_outcome = resolve_durable_finish_outcome(
        completeness_status=gate_status,
        outcome_report=outcome_report,
    )
    if (
        isinstance(verification, dict)
        and verification.get("terminal_failure_persisted")
        and not verification.get("ok")
    ):
        durable_outcome = FAILED
    success = durable_outcome != FAILED
    finished = mark_durable_scan_finished(
        audit_session_id=audit_session_id,
        success=durable_outcome == COMPLETED,
        partial=durable_outcome == PARTIAL,
        outcome=durable_outcome,
        reason="aggregate_complete",
    )
    try:
        stamp_durable_phase(
            audit_session_id=audit_session_id,
            phase=durable_outcome,
            audit_id=int(audit_id),
        )
    except Exception:
        pass
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="aggregate_completed",
            payload={
                "audit_id": audit_id,
                "success": success,
                "partial": durable_outcome == PARTIAL,
                "durable_outcome": durable_outcome,
                "completeness_status": verification.get("completeness_status")
                if isinstance(verification, dict)
                else outcome_report.get("completeness_status"),
                "validation_status": verification.get("validation_status")
                if isinstance(verification, dict)
                else None,
                "deep_scan_outcome": outcome_report,
            },
        ),
    )
    try:
        from core.audit.deep_scan.durable_crawl_log import (
            log_durable_event,
            make_durable_audit_logger,
        )

        platforms: List[str] = []
        try:
            from sqlmodel import select

            from database import get_db_session
            from models import AnalyticsPresenceAuditDB

            with get_db_session() as session:
                audit = session.get(AnalyticsPresenceAuditDB, audit_id)
                if audit is None:
                    audit = session.exec(
                        select(AnalyticsPresenceAuditDB).where(
                            AnalyticsPresenceAuditDB.audit_session_id
                            == audit_session_id
                        )
                    ).first()
                if audit is not None:
                    technical = dict(getattr(audit, "technical_details", None) or {})
                    raw = technical.get("platforms") or []
                    if isinstance(raw, list):
                        platforms = [str(p) for p in raw if str(p).strip()]
                    audit_type = str(
                        technical.get("audit_type")
                        or getattr(audit, "audit_type", "")
                        or ""
                    ).strip()
                    if not platforms and audit_type:
                        platforms = [audit_type]
        except Exception:
            platforms = []
        crawl_log = make_durable_audit_logger(
            audit_session_id,
            platforms=platforms or None,
            audit_id=int(audit_id or 0),
            task_id=str(getattr(self.request, "id", "") or ""),
        )
        log_durable_event(
            crawl_log,
            f"aggregate_scan completed success={success} "
            f"outcome={durable_outcome} "
            f"pages={snap.page_count} completed={snap.completed_count} "
            f"failed={snap.failed_count}",
            data={
                "phase": "aggregate_completed",
                "success": success,
                "durable_outcome": durable_outcome,
                "page_count": snap.page_count,
                "completed_count": snap.completed_count,
                "failed_count": snap.failed_count,
                "completeness_status": verification.get("completeness_status")
                if isinstance(verification, dict)
                else outcome_report.get("completeness_status"),
                "deep_scan_outcome": outcome_report,
            },
        )
    except Exception as crawl_exc:
        logger.debug("aggregate crawl log skipped: %s", crawl_exc)
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "ledger": snap.as_dict(),
        "state": finished,
        "verification": verification,
        "deep_scan_outcome": outcome_report,
        "durable_outcome": durable_outcome,
    }
