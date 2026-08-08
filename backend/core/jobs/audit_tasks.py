"""Celery tasks for durable Deep Scan (Phase 4 / E4-S1–S5).

Task graph: orchestrate → discover (optional) → scan_page* → aggregate.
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
from core.jobs.audit_watchdog import redispatch_queued_pages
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
    """Best-effort recovery for stuck scheduled audits.

    If a scheduled audit is still ``RUNNING`` but has ``total_scenarios=0``
    long enough to indicate it never progressed, we cancel it and (for
    ``schedule_type='once'``) re-activate the schedule exactly once.
    """

    import os

    from sqlmodel import Session, select

    from database import engine
    from models import AnalyticsPresenceAuditDB, AuditScheduleDB, utc_now

    from core.jobs.audit_stuck_recovery import utc_age_seconds
    from core.jobs.audit_task_config import set_cancel_requested

    threshold_s = int(os.getenv("AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS", "420"))
    max_recoveries = int(os.getenv("AUDIT_SCHEDULE_STUCK_AUDIT_MAX_RECOVERIES", "3"))

    now = utc_now()
    recovered: List[str] = []
    skipped: List[str] = []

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

        for audit in candidates:
            if len(recovered) >= max_recoveries:
                break

            tech = dict(audit.technical_details or {})
            if not tech.get("scheduled"):
                skipped.append(audit.audit_session_id)
                continue

            schedule_id = tech.get("schedule_id")
            if not schedule_id:
                skipped.append(audit.audit_session_id)
                continue

            schedule = session.get(AuditScheduleDB, int(schedule_id))
            if schedule is None:
                skipped.append(audit.audit_session_id)
                continue

            # Prevent infinite retry loops: only allow one "stuck retry" per schedule.
            last_status = str(getattr(schedule, "last_status", None) or "")
            if "retry_due_to_stuck_audit" in last_status:
                skipped.append(audit.audit_session_id)
                continue

            created = getattr(audit, "created_date", None)
            age_s = utc_age_seconds(created, now)
            if age_s is None or age_s < threshold_s:
                # Fresh scheduled runs are RUNNING with 0 scenarios briefly — do not
                # set cancel flags until they exceed the stuck threshold.
                skipped.append(audit.audit_session_id)
                continue

            # Cancel/mark failed the stuck audit, then retry the schedule once.
            try:
                set_cancel_requested(audit.audit_session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "stuck recovery cancel key failed session=%s: %s",
                    audit.audit_session_id,
                    cancel_exc,
                )

            tech["stuck_recovered"] = True
            tech["stuck_age_seconds"] = int(age_s)
            tech["stuck_recovery_reason"] = "running_zero_scenarios_timeout"
            audit.technical_details = tech
            audit.overall_status = "FAIL"

            session.add(audit)

            if schedule.schedule_type == "once" and not schedule.is_active:
                schedule.is_active = True
                schedule.next_run_at = now
                schedule.last_status = "retry_due_to_stuck_audit"
                schedule.updated_date = now
                session.add(schedule)

            session.commit()
            recovered.append(audit.audit_session_id)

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


def _dispatch_aggregate_if_drained(audit_session_id: str, audit_id: int) -> bool:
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
        return bool(result.get("dispatched"))
    except Exception as exc:
        logger.warning(
            "aggregate dispatch check failed session=%s: %s",
            audit_session_id,
            exc,
        )
        return False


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
) -> Dict[str, Any]:
    """Defer first-pass failures to end-of-queue; terminal-fail on retry wave."""
    error_message = format_page_collection_error(exc)
    logger.warning(
        "scan_page collection failed url=%s attempt=%s: %s",
        url,
        attempt,
        error_message,
        exc_info=True,
    )
    _persist_page_result_to_db(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        url=url,
        status="failed",
        error_message=error_message,
    )
    if int(attempt) <= 1 and hasattr(ledger, "defer_to_end"):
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
            _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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
            task_id=str(getattr(self.request, "id", "") or ""),
        )
    except Exception as dlq_err:
        logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
    _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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
    from core.jobs.audit_task_config import schedule_beat_enabled

    if not schedule_beat_enabled():
        return {"ok": False, "reason": "schedule_beat_disabled"}

    from core.audit.scheduler import process_due_schedules_once_sync

    result = process_due_schedules_once_sync()
    from core.jobs.audit_task_config import record_schedule_sweep_heartbeat

    record_schedule_sweep_heartbeat()
    stuck = recover_stuck_scheduled_audits_sync()
    from core.jobs.audit_stuck_recovery import recover_stuck_durable_audits_sync

    durable_stuck = recover_stuck_durable_audits_sync()
    logger.info(
        "audit.sweep_due_schedules triggered=%s failed=%s inactive=%s",
        result.get("triggered"),
        result.get("failed"),
        result.get("skipped_inactive"),
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        **result,
        "stuck_recovery": stuck,
        "durable_stuck_recovery": durable_stuck,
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

    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=page_urls,
    )
    _top_up_page_dispatches(
        audit_session_id,
        audit_id,
        platforms=platforms,
        interaction_scope=interaction_scope,
        max_new_tasks=len(page_urls),
    )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="page_orchestrator_started",
            payload={
                "audit_id": audit_id,
                "page_count": len(page_urls),
                "scan_type": "page_scan",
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

    seed_urls = normalize_orchestrate_seed_urls(urls, entry_url)
    stamp_durable_deep_scan_request_meta(
        audit_id=int(audit_id),
        audit_session_id=audit_session_id,
        entry_url=entry_url,
        journeys=journeys,
        inventory_seeds=inventory_seeds,
    )
    # Only seed known URLs; when None, discover_urls owns CDP BFS (no double seed).
    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=seed_urls,
    )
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
) -> Dict[str, Any]:
    """Durable discovery task that seeds the page ledger and emits progress."""
    from core.audit.deep_scan.cdp_bfs_crawler import (
        cdp_deep_discovery_enabled,
        run_cdp_bfs_discovery,
    )
    from core.audit.deep_scan.inventory_reconciler import (
        collect_seed_inventory,
        reconcile_inventory,
    )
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
    from core.browser.nodriver_pool import nodriver_enabled

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled"}

    machine = get_state_machine(audit_session_id)
    if machine.state == "CREATED":
        persist_snapshot_to_redis(machine.transition(DISCOVERING, reason="discover_task"))
    elif machine.state not in {DISCOVERING, QUEUING_PAGES, SCANNING_PAGES}:
        return {
            "ok": False,
            "reason": f"invalid_state:{machine.state}",
            "audit_session_id": audit_session_id,
        }

    import asyncio

    seed_sources = asyncio.run(
        collect_seed_inventory(
            entry_url=entry_url,
            inventory_seeds=inventory_seeds,
        )
    )
    rendered_urls: List[str] = list(seed_sources.get("entry") or [])
    frontier_empty = True
    discovery_meta: Dict[str, Any] = {}
    if cdp_deep_discovery_enabled() and nodriver_enabled():
        frontier_seeds: List[str] = []
        for group in ("inventory_seeds", "sitemap", "historical"):
            frontier_seeds.extend(seed_sources.get(group) or [])
        discovery = asyncio.run(
            run_cdp_bfs_discovery(
                entry_url,
                audit_session_id=audit_session_id,
                seed_urls=frontier_seeds or None,
                requested_page_target=requested_page_target,
            )
        )
        rendered_urls = list(discovery.urls or rendered_urls)
        frontier_empty = bool(discovery.frontier_empty)
        discovery_meta = discovery.as_metadata()

    reconciled = reconcile_inventory(
        entry_url=entry_url,
        rendered_urls=rendered_urls,
        inventory_seeds=seed_sources.get("inventory_seeds") or None,
        sitemap_urls=seed_sources.get("sitemap") or None,
        historical_urls=seed_sources.get("historical") or None,
        bfs_frontier_empty=frontier_empty,
    )
    reconciliation_meta = reconciled.as_metadata()
    reconciliation_meta.update(discovery_meta)
    if requested_page_target is not None:
        reconciliation_meta["requested_page_target"] = int(requested_page_target)
    if audit_id:
        DeepScanService()._stamp_discovery_source(
            audit_id=int(audit_id),
            audit_session_id=audit_session_id,
            discovery_source="cdp_bfs" if discovery_meta else "seed_inventory",
            discovered_count=len(reconciled.urls),
            reconciliation_meta=reconciliation_meta,
        )
    ledger = get_page_ledger(
        audit_session_id, lease_ttl_seconds=load_audit_task_limits().visibility_timeout
    )
    if machine.state == DISCOVERING:
        persist_snapshot_to_redis(
            machine.transition(
                QUEUING_PAGES,
                fencing_token=machine.fencing_token,
                reason="discovery_urls_stable",
            )
        )
    added = ledger.enqueue_urls(reconciled.urls)
    persist_snapshot_to_redis(
        machine.transition(
            SCANNING_PAGES,
            fencing_token=machine.fencing_token,
            reason="page_tasks_seeded",
        )
    )
    _top_up_page_dispatches(
        audit_session_id,
        audit_id,
        platforms=platforms,
        interaction_scope=interaction_scope,
        max_new_tasks=len(reconciled.urls),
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
                "frontier_empty": bool(reconciled.bfs_frontier_empty),
                "inventory_truncated": bool(
                    reconciliation_meta.get("inventory_truncated")
                ),
                "discovery_max_pages": reconciliation_meta.get("discovery_max_pages"),
            },
        ),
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
        "enqueued": added,
    }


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
    from core.audit.deep_scan.orchestrator import durable_progress_event
    from core.audit.deep_scan.page_ledger import get_page_ledger

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}
    if is_cancel_requested(audit_session_id):
        return {"ok": False, "reason": "cancelled", "audit_session_id": audit_session_id}

    ledger = get_page_ledger(audit_session_id)
    snapshot = ledger.snapshot()
    for existing in snapshot.pages:
        if existing.url == url and existing.status == "completed":
            _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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
            _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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

    if is_cancel_requested(audit_session_id):
        ledger.fail(page_id, lease_token=token, reason="cancelled", requeue=False)
        _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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

    collection: Dict[str, Any] = {}
    try:
        try:
            collection = execute_page_collection(
                url,
                platforms=platforms,
                interaction_scope=interaction_scope,
            )
        except Exception as exc:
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
                    task_id=str(getattr(self.request, "id", "") or ""),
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
                    task_id=str(getattr(self.request, "id", "") or ""),
                )
            except Exception as dlq_err:
                logger.warning(MSG_FAILED_TO_RECORD_DLQ_ENTRY_S, dlq_err)
            _dispatch_aggregate_if_drained(audit_session_id, audit_id)
            return {
                "ok": False,
                "reason": "lease_mismatch",
                "page_id": page_id,
                "url": url,
                "attempt": attempt,
                "dead_lettered": True,
            }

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
                },
            ),
        )
        _dispatch_aggregate_if_drained(audit_session_id, audit_id)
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
    verification: Dict[str, Any] = {}
    try:
        from sqlmodel import select

        from core.audit.aggregation.runtime_finish import run_finish_runtime_verification
        from core.audit.scan_types import SCAN_TYPE_DEEP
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

        verification = run_finish_runtime_verification(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_DEEP,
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

    gate_status = str(
        (verification.get("completeness_status") if isinstance(verification, dict) else None)
        or ""
    ).lower()
    success = snap.failed_count == 0 and gate_status in {"complete", "partial", ""}
    finished = mark_durable_scan_finished(
        audit_session_id=audit_session_id,
        success=success and gate_status != "failed",
        reason="aggregate_complete",
    )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="aggregate_completed",
            payload={
                "audit_id": audit_id,
                "success": success,
                "completeness_status": verification.get("completeness_status")
                if isinstance(verification, dict)
                else None,
                "validation_status": verification.get("validation_status")
                if isinstance(verification, dict)
                else None,
            },
        ),
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "ledger": snap.as_dict(),
        "state": finished,
        "verification": verification,
    }
