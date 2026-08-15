"""Phase 13 durable watchdog helpers — redispatch, aggregate, run deadline."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from functools import partial
from typing import Any, Dict, List, Optional, Sequence

from core.audit.deep_scan.page_ledger import (
    PAGE_QUEUED,
    REDISPATCH_COOLDOWN_S,
    get_page_ledger,
)
from core.jobs.audit_task_config import is_cancel_requested, load_audit_task_limits

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_durable_audit_row(audit: Any) -> bool:
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        return False
    if technical.get("durable_orchestration") in (True, 1, "1", "true"):
        return True
    durable = technical.get("durable_orchestration")
    if isinstance(durable, dict) and durable.get("durable_orchestration"):
        return True
    if technical.get("durable_progress"):
        return True
    evidence = getattr(audit, "evidence_summary", None) or {}
    if isinstance(evidence, dict) and evidence.get("durable_orchestration"):
        return True
    return False


def _platforms_from_audit(audit: Any) -> List[str]:
    from core.platform.ids import coerce_canonical_platforms

    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        return []
    platforms = technical.get("platforms") or technical.get("audit_type")
    if isinstance(platforms, list):
        coerced = coerce_canonical_platforms(platforms)
        if coerced:
            return coerced
    if isinstance(platforms, str) and platforms.strip():
        coerced = coerce_canonical_platforms(audit_type=platforms)
        if coerced:
            return coerced
    progress = technical.get("durable_progress") or {}
    payload = progress.get("payload") if isinstance(progress, dict) else {}
    if isinstance(payload, dict):
        plat = payload.get("platforms") or payload.get("audit_type")
        if isinstance(plat, list):
            coerced = coerce_canonical_platforms(plat)
            if coerced:
                return coerced
        if isinstance(plat, str) and plat.strip():
            coerced = coerce_canonical_platforms(audit_type=plat)
            if coerced:
                return coerced
    return []


def _interaction_scope_from_audit(audit: Any) -> Optional[List[str]]:
    scope = getattr(audit, "interaction_scope", None)
    if isinstance(scope, list) and scope:
        return [str(s) for s in scope]
    technical = getattr(audit, "technical_details", None) or {}
    if isinstance(technical, dict):
        scope2 = technical.get("interaction_scope")
        if isinstance(scope2, list) and scope2:
            return [str(s) for s in scope2]
    return None


def list_running_durable_audits(session) -> List[Any]:
    from sqlmodel import select

    from models import AnalyticsPresenceAuditDB

    rows = list(
        session.exec(
            select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.overall_status == "RUNNING"
            )
        ).all()
    )
    return [r for r in rows if is_durable_audit_row(r)]


def _snapshot_audit_for_watchdog(audit: Any) -> Any:
    """Copy session-bound audit fields into a detached plain object.

    ``run_watchdog_once`` closes the DB session before Redis/Celery work; accessing
    ORM attributes after close raises DetachedInstanceError under expire-on-close.
    """
    from types import SimpleNamespace

    technical = getattr(audit, "technical_details", None)
    evidence = getattr(audit, "evidence_summary", None)
    scope = getattr(audit, "interaction_scope", None)
    return SimpleNamespace(
        id=getattr(audit, "id", None),
        audit_session_id=getattr(audit, "audit_session_id", None),
        created_date=getattr(audit, "created_date", None),
        overall_status=getattr(audit, "overall_status", None),
        technical_details=dict(technical) if isinstance(technical, dict) else technical,
        evidence_summary=dict(evidence) if isinstance(evidence, dict) else evidence,
        interaction_scope=list(scope) if isinstance(scope, list) else scope,
    )


def abort_if_no_page_worker(
    *,
    audit_session_id: str,
    audit_id: int,
    require_queued_pages: bool = True,
) -> Optional[Dict[str, Any]]:
    """Fail-loud when queued pages cannot be consumed (Launch/GTM/AEP).

    Returns the abort result dict, or None when the run should continue.
    """
    from core.jobs.audit_worker_health import (
        NO_PAGE_WORKER_REASON,
        page_workers_available,
        require_page_worker_on_enqueue,
    )

    if not require_page_worker_on_enqueue():
        return None
    try:
        avail = page_workers_available()
    except Exception as inspect_exc:
        logger.debug("page-worker inspect skipped: %s", inspect_exc)
        return None
    if not avail.get("inspect_ok") or avail.get("has_page_worker"):
        return None
    if require_queued_pages:
        try:
            snap = get_page_ledger(audit_session_id).snapshot()
            queued = int(getattr(snap, "queued_count", 0) or 0)
            leased = int(getattr(snap, "leased_count", 0) or 0)
            if queued <= 0 and leased <= 0:
                return None
        except Exception as ledger_exc:
            logger.debug("page-worker ledger check skipped: %s", ledger_exc)
            return None
    logger.error(
        "Aborting durable run session=%s audit_id=%s: %s",
        audit_session_id,
        audit_id,
        NO_PAGE_WORKER_REASON,
    )
    return abort_durable_run(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        reason=NO_PAGE_WORKER_REASON,
    )


def abort_durable_run(
    *,
    audit_session_id: str,
    audit_id: Optional[int] = None,
    reason: str,
) -> Dict[str, Any]:
    """Mark a durable audit FAILED and finish the state machine."""
    from core.audit.aggregation.runtime_finish import persist_terminal_audit_failure
    from core.audit.deep_scan.orchestrator import mark_durable_scan_finished
    from core.jobs.audit_dead_letter import record_dead_letter

    finished = mark_durable_scan_finished(
        audit_session_id=audit_session_id,
        success=False,
        reason=reason,
    )
    try:
        from core.audit.deep_scan.page_ledger import get_page_ledger

        ledger = get_page_ledger(audit_session_id, require_redis=False)
        snap = ledger.snapshot()
        for page in snap.pages:
            if page.status in {"queued", "leased"}:
                try:
                    record_dead_letter(
                        audit_session_id=audit_session_id,
                        audit_id=int(audit_id or 0),
                        page_id=page.page_id,
                        url=page.url,
                        attempt=page.attempt,
                        reason=reason,
                        error=reason,
                    )
                except Exception:
                    pass
    except Exception as dlq_err:
        logger.warning("watchdog DLQ remaining pages failed: %s", dlq_err)

    persist_terminal_audit_failure(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
        reason=str(reason or "durable_aborted")[:1000],
        phase="durable_abort",
        extra_technical={
            "failure_reason": reason,
            "durable_aborted": True,
        },
        recommendations=[f"Audit aborted: {str(reason)[:500]}"],
    )

    return {"ok": True, "reason": reason, "state": finished}


def _default_scan_page_dispatch(
    page: Any,
    *,
    audit_session_id: str,
    audit_id: int,
    platforms: Optional[Sequence[str]],
    interaction_scope: Optional[Sequence[str]],
) -> str:
    from core.jobs.audit_tasks import scan_page_task

    async_result = scan_page_task.delay(
        audit_session_id,
        audit_id,
        page.page_id,
        page.url,
        platforms=list(platforms or []),
        interaction_scope=list(interaction_scope or [])
        if interaction_scope is not None
        else None,
    )
    return getattr(async_result, "id", "") or ""


def redispatch_queued_pages(
    *,
    audit_session_id: str,
    audit_id: int,
    platforms: Optional[Sequence[str]] = None,
    interaction_scope: Optional[Sequence[str]] = None,
    cooldown_s: Optional[float] = None,
    max_new_tasks: Optional[int] = None,
    dispatch_fn=None,
) -> Dict[str, Any]:
    """Shared queued-page dispatch (top-up, watchdog, retry)."""
    empty = {
        "recovered_leases": 0,
        "dispatched": 0,
        "queued_considered": 0,
        "inflight": 0,
        "max_inflight": 0,
    }
    if is_cancel_requested(audit_session_id):
        return {**empty, "reason": "audit_cancelled"}

    cooldown = float(REDISPATCH_COOLDOWN_S if cooldown_s is None else cooldown_s)
    limits = load_audit_task_limits()
    max_inflight = int(limits.max_inflight_pages_per_audit)
    if max_inflight <= 0:
        return {**empty, "reason": "max_inflight<=0", "max_inflight": max_inflight}

    ledger = get_page_ledger(audit_session_id)
    recovered = ledger.reconcile_stale_leases()
    pending = ledger.queued_for_redispatch(cooldown_s=cooldown)
    if not pending:
        snap_pre = ledger.snapshot()
        deferred = int(getattr(snap_pre, "deferred_count", 0) or 0)
        if (
            snap_pre.queued_count == 0
            and snap_pre.leased_count == 0
            and deferred > 0
            and hasattr(ledger, "promote_deferred_pages")
        ):
            ledger.promote_deferred_pages()
            pending = ledger.queued_for_redispatch(cooldown_s=cooldown)
    if dispatch_fn is None:
        dispatch_fn = partial(
            _default_scan_page_dispatch,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platforms=platforms,
            interaction_scope=interaction_scope,
        )

    now = time.time()
    snap = ledger.snapshot()
    leased_count = int(snap.leased_count)
    dispatched_recent = sum(
        1
        for p in snap.pages
        if p.status == PAGE_QUEUED
        and bool(getattr(p, "celery_task_id", "") or "")
        and getattr(p, "last_dispatch_at", 0.0)
        and (now - float(getattr(p, "last_dispatch_at", 0.0))) < cooldown
    )
    inflight = leased_count + dispatched_recent
    available = max(0, max_inflight - inflight)
    if max_new_tasks is not None:
        available = min(available, max(0, int(max_new_tasks)))
    pending_considered = len(pending)

    if available <= 0:
        return {
            "recovered_leases": recovered,
            "dispatched": 0,
            "queued_considered": pending_considered,
            "inflight": inflight,
            "max_inflight": max_inflight,
            "reason": "cap_reached",
        }

    dispatched = 0
    for page in pending[:available]:
        if is_cancel_requested(audit_session_id):
            break
        try:
            task_id = dispatch_fn(page)
            ledger.record_dispatched_task(
                page.page_id, str(task_id or ""), url=page.url
            )
            dispatched += 1
        except Exception as exc:
            logger.error(
                "watchdog redispatch failed session=%s url=%s: %s",
                audit_session_id,
                page.url,
                exc,
            )
    return {
        "recovered_leases": recovered,
        "dispatched": dispatched,
        "queued_considered": pending_considered,
        "requested": min(available, pending_considered),
        "inflight": inflight,
        "max_inflight": max_inflight,
    }


def maybe_dispatch_aggregate(
    *,
    audit_session_id: str,
    audit_id: int,
    dispatch_fn=None,
    force: bool = False,
) -> Dict[str, Any]:
    from core.audit.deep_scan.page_ledger import get_page_ledger

    ledger = get_page_ledger(audit_session_id)
    if hasattr(ledger, "is_discovery_open") and ledger.is_discovery_open():
        return {"dispatched": False, "reason": "discovery_open"}
    snap = ledger.snapshot()
    deferred = int(getattr(snap, "deferred_count", 0) or 0)
    if snap.queued_count == 0 and snap.leased_count == 0 and deferred > 0:
        promoted = ledger.promote_deferred_pages()
        if promoted:
            return {
                "dispatched": False,
                "reason": "promoted_deferred",
                "promoted": len(promoted),
            }
    if not ledger.is_drain_complete():
        return {"dispatched": False, "reason": "not_drained"}
    already = getattr(ledger, "is_aggregate_dispatched", lambda: False)()
    if already and not force:
        return {"dispatched": False, "reason": "already_dispatched"}
    if force and already and hasattr(ledger, "clear_aggregate_dispatched"):
        ledger.clear_aggregate_dispatched()
    if dispatch_fn is None:
        from core.jobs.audit_tasks import aggregate_scan_task

        def dispatch_fn():
            return aggregate_scan_task.delay(audit_session_id, audit_id)

    dispatch_fn()
    if hasattr(ledger, "mark_aggregate_dispatched"):
        ledger.mark_aggregate_dispatched()
    try:
        from core.jobs.audit_worker_trace import HOP_AGGREGATE_DISPATCH, log_pipeline_hop

        log_pipeline_hop(
            HOP_AGGREGATE_DISPATCH,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            status="dispatched",
            extras={
                "queue": "audit-aggregate",
                "forced": bool(force and already),
                "completed_count": int(getattr(snap, "completed_count", 0) or 0),
                "failed_count": int(getattr(snap, "failed_count", 0) or 0),
                "page_count": int(getattr(snap, "page_count", 0) or 0),
            },
        )
    except Exception:
        pass
    return {"dispatched": True, "forced": bool(force and already)}


def enforce_run_deadline(
    *,
    audit: Any,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    from core.jobs.audit_task_config import audit_run_deadline_seconds

    created = _as_aware(getattr(audit, "created_date", None))
    if created is None:
        return {"enforced": False, "reason": "no_created_date"}
    page_count = 0
    try:
        from core.audit.deep_scan.page_ledger import get_page_ledger

        page_count = get_page_ledger(audit.audit_session_id).snapshot().page_count
    except Exception as exc:
        logger.warning(
            "watchdog deadline ledger read failed session=%s: %s",
            getattr(audit, "audit_session_id", None),
            exc,
        )
        technical = getattr(audit, "technical_details", None) or {}
        if isinstance(technical, dict):
            page_count = int(
                technical.get("total_urls_analyzed")
                or len(technical.get("requested_urls") or [])
                or 0
            )
    deadline_s = audit_run_deadline_seconds(page_count=page_count)
    current = now or _utcnow()
    age_s = (current - created).total_seconds()
    if age_s <= deadline_s:
        return {
            "enforced": False,
            "age_s": age_s,
            "deadline_s": deadline_s,
            "page_count": page_count,
        }
    abort_durable_run(
        audit_session_id=str(audit.audit_session_id),
        audit_id=getattr(audit, "id", None),
        reason="run_deadline_exceeded",
    )
    return {
        "enforced": True,
        "age_s": age_s,
        "deadline_s": deadline_s,
        "page_count": page_count,
        "reason": "run_deadline_exceeded",
    }


def _orchestrate_celery_task_id(audit: Any) -> Optional[str]:
    technical = getattr(audit, "technical_details", None) or {}
    if not isinstance(technical, dict):
        return None
    task_id = technical.get("celery_task_id")
    if task_id:
        return str(task_id)
    durable = technical.get("durable_orchestration")
    if isinstance(durable, dict) and durable.get("celery_task_id"):
        return str(durable.get("celery_task_id"))
    return None


def _format_celery_failure_reason(result: Any) -> str:
    info = getattr(result, "info", None)
    if info is None:
        return "orchestrate_task_failed"
    text = str(info).strip() or type(info).__name__
    if len(text) > 500:
        text = text[:497] + "..."
    return f"orchestrate_task_failed: {text}"


def check_orchestrate_task_failure(
    *,
    audit: Any,
    result_factory=None,
) -> Dict[str, Any]:
    """Abort RUNNING durable audits whose orchestrate Celery task already FAILED.

    Covers fire-and-forget enqueue where a stale/misconfigured worker fails the
    task (e.g. signature skew) and nothing else updates overall_status.
    """
    task_id = _orchestrate_celery_task_id(audit)
    if not task_id:
        return {"aborted": False, "reason": "no_celery_task_id"}

    if result_factory is None:
        from celery.result import AsyncResult

        from core.jobs.audit_celery_app import audit_celery_app

        def result_factory(tid: str):
            return AsyncResult(tid, app=audit_celery_app)

    try:
        result = result_factory(task_id)
        state = str(getattr(result, "state", "") or "")
    except Exception as exc:
        logger.warning(
            "watchdog orchestrate result lookup failed session=%s task=%s: %s",
            getattr(audit, "audit_session_id", None),
            task_id,
            exc,
        )
        return {"aborted": False, "reason": "result_lookup_failed", "error": str(exc)}

    if state != "FAILURE":
        return {"aborted": False, "reason": f"state:{state or 'unknown'}", "task_id": task_id}

    abort_reason = _format_celery_failure_reason(result)
    abort_durable_run(
        audit_session_id=str(audit.audit_session_id),
        audit_id=getattr(audit, "id", None),
        reason=abort_reason,
    )
    logger.error(
        "watchdog aborted durable audit after orchestrate FAILURE session=%s task=%s reason=%s",
        getattr(audit, "audit_session_id", None),
        task_id,
        abort_reason,
    )
    return {
        "aborted": True,
        "reason": abort_reason,
        "task_id": task_id,
        "celery_state": state,
    }


def run_watchdog_once(*, cooldown_s: Optional[float] = None) -> Dict[str, Any]:
    """Process all RUNNING durable audits once (Celery Beat entrypoint)."""
    from database import get_db_session

    summary: Dict[str, Any] = {
        "audits": 0,
        "redispatched": 0,
        "aggregates": 0,
        "deadlines": 0,
        "orchestrate_failures": 0,
        "stuck_recovered": 0,
        "discovering_redispatched": 0,
        "discovering_failed": 0,
        "aggregate_redispatched": 0,
        "aggregate_terminal_failed": 0,
        "page_worker_missing": 0,
        "errors": [],
    }
    try:
        from core.jobs.audit_stuck_recovery import (
            recover_stuck_awaiting_aggregate_sync,
            recover_stuck_discovering_audits_sync,
            recover_stuck_durable_audits_sync,
        )

        stuck = recover_stuck_durable_audits_sync()
        summary["stuck_recovered"] = int(stuck.get("recovered_count") or 0)
        discovering = recover_stuck_discovering_audits_sync()
        summary["discovering_redispatched"] = int(
            discovering.get("redispatched_count") or 0
        )
        summary["discovering_failed"] = int(discovering.get("failed_count") or 0)
        awaiting_agg = recover_stuck_awaiting_aggregate_sync()
        summary["aggregate_redispatched"] = int(
            awaiting_agg.get("redispatched_count") or 0
        )
        summary["aggregate_terminal_failed"] = int(awaiting_agg.get("failed_count") or 0)
    except Exception as stuck_exc:
        logger.warning("watchdog durable stuck recovery failed: %s", stuck_exc)
        summary["errors"].append({"error": f"stuck_recovery:{stuck_exc}"})

    with get_db_session() as session:
        # Snapshot before session close — do not retain bound ORM instances.
        audits = [
            _snapshot_audit_for_watchdog(row)
            for row in list_running_durable_audits(session)
        ]
    summary["audits"] = len(audits)
    for audit in audits:
        session_id = str(audit.audit_session_id or "")
        audit_id = int(audit.id or 0)
        try:
            orchestrate = check_orchestrate_task_failure(audit=audit)
            if orchestrate.get("aborted"):
                summary["orchestrate_failures"] += 1
                continue
            deadline = enforce_run_deadline(audit=audit)
            if deadline.get("enforced"):
                summary["deadlines"] += 1
                continue
            missing_page = abort_if_no_page_worker(
                audit_session_id=session_id,
                audit_id=audit_id,
            )
            if missing_page:
                summary["page_worker_missing"] += 1
                continue
            platforms = _platforms_from_audit(audit)
            scope = _interaction_scope_from_audit(audit)
            redispatched = redispatch_queued_pages(
                audit_session_id=session_id,
                audit_id=audit_id,
                platforms=platforms,
                interaction_scope=scope,
                cooldown_s=cooldown_s,
            )
            summary["redispatched"] += int(redispatched.get("dispatched") or 0)
            agg = maybe_dispatch_aggregate(
                audit_session_id=session_id,
                audit_id=audit_id,
            )
            if agg.get("dispatched"):
                summary["aggregates"] += 1
        except Exception as exc:
            logger.error("watchdog failed for %s: %s", session_id, exc)
            summary["errors"].append({"audit_session_id": session_id, "error": str(exc)})
            try:
                from core.audit.deep_scan.page_ledger import DurableRedisUnavailable

                if isinstance(exc, DurableRedisUnavailable):
                    abort_durable_run(
                        audit_session_id=session_id,
                        audit_id=audit_id,
                        reason="redis_unavailable",
                    )
            except Exception as abort_exc:
                logger.warning(
                    "watchdog redis abort failed session=%s: %s",
                    session_id,
                    abort_exc,
                )
    return summary
