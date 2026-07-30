"""Celery tasks for durable Deep Scan (Phase 4 / E4-S1–S5).

The runtime stays conservative: page collection remains lightweight here, but
the task graph, ledger/state transitions, progress publication, cancellation,
and idempotent completion behavior are now durable-path aware.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.jobs.audit_celery_app import audit_celery_app
from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    is_cancel_requested,
    load_audit_task_limits,
)
from core.realtime.audit_progress_bridge import publish_progress_event

logger = logging.getLogger(__name__)


@audit_celery_app.task(name="audit.orchestrate_deep_scan", bind=True)
def orchestrate_deep_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
    entry_url: str,
    urls: Optional[List[str]] = None,
    inventory_seeds: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Initialize durable state and dispatch discovery or page work."""
    from core.audit.deep_scan.orchestrator import durable_progress_event, prepare_durable_deep_scan

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "audit_session_id": audit_session_id,
        }

    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=urls or ([entry_url] if entry_url else None),
    )
    if urls:
        for page in urls:
            scan_page_task.delay(audit_session_id, audit_id, "", page)
    else:
        discover_urls_task.delay(
            audit_session_id,
            entry_url,
            inventory_seeds=inventory_seeds,
            audit_id=audit_id,
        )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="orchestrator_started",
            payload={"audit_id": audit_id, "entry_url": entry_url},
        ),
    )
    logger.info(
        "audit.orchestrate_deep_scan session=%s state=%s pages=%s",
        audit_session_id,
        meta.get("state"),
        (meta.get("page_ledger") or {}).get("page_count"),
    )
    return {"ok": True, "task_id": self.request.id, **meta}


@audit_celery_app.task(name="audit.discover_urls", bind=True)
def discover_urls_task(
    self,
    audit_session_id: str,
    entry_url: str,
    inventory_seeds: Optional[List[str]] = None,
    audit_id: int = 0,
) -> Dict[str, Any]:
    """Durable discovery task that seeds the page ledger and emits progress."""
    from core.audit.deep_scan.inventory_reconciler import (
        collect_seed_inventory,
        reconcile_inventory,
    )
    from core.audit.deep_scan.orchestrator import durable_progress_event
    from core.audit.deep_scan.page_ledger import get_page_ledger
    from core.audit.deep_scan.state_machine import (
        DISCOVERING,
        QUEUING_PAGES,
        SCANNING_PAGES,
        get_state_machine,
        persist_snapshot_to_redis,
    )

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
    reconciled = reconcile_inventory(
        entry_url=entry_url,
        rendered_urls=seed_sources.get("entry") or [],
        inventory_seeds=seed_sources.get("inventory_seeds") or None,
        sitemap_urls=seed_sources.get("sitemap") or None,
        historical_urls=seed_sources.get("historical") or None,
        bfs_frontier_empty=True,
    )
    ledger = get_page_ledger(audit_session_id, lease_ttl_seconds=load_audit_task_limits().visibility_timeout)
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
            reason="page_tasks_enqueued",
        )
    )
    for url in reconciled.urls:
        scan_page_task.delay(audit_session_id, audit_id, "", url)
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
    """Lease a page, perform lightweight work, and release durably."""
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
    # If caller already leased, honor token; otherwise lease by matching url.
    token = lease_token
    if not token:
        leased = ledger.lease_next(worker_id=str(self.request.id or "eager"))
        if leased is None or leased.url != url:
            # Fall back: find by enqueue + lease cycle already happened elsewhere.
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

    if is_cancel_requested(audit_session_id):
        ledger.fail(page_id, lease_token=token, reason="cancelled", requeue=False)
        return {
            "ok": False,
            "reason": "cancelled",
            "page_id": page_id,
            "url": url,
            "attempt": attempt,
        }

    ok = ledger.complete(page_id, lease_token=token)
    if not ok:
        ledger.fail(page_id, lease_token=token, reason="lease_mismatch", requeue=False)
        return {
            "ok": False,
            "reason": "lease_mismatch",
            "page_id": page_id,
            "url": url,
            "attempt": attempt,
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
            },
        ),
    )
    if ledger.is_drain_complete():
        aggregate_scan_task.delay(audit_session_id, audit_id)
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "page_id": page_id,
        "url": url,
        "attempt": attempt,
        "status": "completed",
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
    finished = mark_durable_scan_finished(
        audit_session_id=audit_session_id,
        success=snap.failed_count == 0,
        reason="aggregate_complete",
    )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="aggregate_completed",
            payload={"audit_id": audit_id, "success": snap.failed_count == 0},
        ),
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "ledger": snap.as_dict(),
        "state": finished,
    }
