"""Durable Deep Scan orchestrator helpers (Phase 4 / E4-S2).

When ``AUDIT_DEEP_DURABLE_ORCHESTRATION=1``, Deep Scan records state-machine
transitions and a page ledger. Actual page collection still uses the existing
``AuditOrchestrator`` path until Phase 4 page tasks are fully cut over.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

from core.audit.deep_scan.page_ledger import get_page_ledger
from core.audit.deep_scan.state_machine import (
    AGGREGATING,
    COMPLETED,
    DISCOVERING,
    FAILED,
    PARTIAL,
    QUEUING_PAGES,
    SCANNING_PAGES,
    VERIFYING,
    get_state_machine,
    persist_snapshot_to_redis,
)
from core.jobs.audit_task_config import durable_orchestration_enabled, load_audit_task_limits

logger = logging.getLogger(__name__)


def prepare_durable_deep_scan(
    *,
    audit_session_id: str,
    urls: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Initialize state + page ledger for a durable Deep Scan session.

    Returns metadata suitable for technical_details stamping. No-op metadata
    when the durable flag is off.
    """
    if not durable_orchestration_enabled():
        return {"durable_orchestration": False}

    machine = get_state_machine(audit_session_id)
    snap = machine.transition(DISCOVERING, reason="durable_start")
    persist_snapshot_to_redis(snap)
    try:
        from core.audit.deep_scan.request_meta import stamp_durable_phase

        stamp_durable_phase(
            audit_session_id=audit_session_id,
            phase=DISCOVERING,
        )
    except Exception as stamp_exc:
        logger.debug("durable phase stamp skipped: %s", stamp_exc)

    limits = load_audit_task_limits()
    ledger = get_page_ledger(
        audit_session_id, lease_ttl_seconds=limits.visibility_timeout
    )
    added = 0
    if urls:
        machine.transition(
            QUEUING_PAGES,
            fencing_token=machine.fencing_token,
            reason="queue_discovered_urls",
        )
        added = ledger.enqueue_urls(list(urls))
        machine.transition(
            SCANNING_PAGES,
            fencing_token=machine.fencing_token,
            reason="pages_queued",
        )
        persist_snapshot_to_redis(machine.snapshot())

    ledger_snap = ledger.snapshot()
    return {
        "durable_orchestration": True,
        "state": machine.state,
        "fencing_token": machine.fencing_token,
        "page_ledger": {
            "queued": ledger_snap.queued_count,
            "leased": ledger_snap.leased_count,
            "completed": ledger_snap.completed_count,
            "failed": ledger_snap.failed_count,
            "enqueued": added,
            "page_count": ledger_snap.page_count,
        },
    }


def mark_durable_scan_finished(
    *,
    audit_session_id: str,
    success: bool = True,
    partial: bool = False,
    reason: str = "",
    outcome: Optional[str] = None,
) -> Dict[str, Any]:
    """Advance durable state to a terminal COMPLETED / PARTIAL / FAILED.

    Prefer ``outcome`` when provided (``completed`` | ``partial`` | ``failed``).
    Otherwise ``partial=True`` wins over ``success``.
    """
    if not durable_orchestration_enabled():
        return {"durable_orchestration": False}

    normalized = str(outcome or "").strip().upper()
    if normalized in {COMPLETED, PARTIAL, FAILED}:
        target = normalized
    elif partial:
        target = PARTIAL
    elif success:
        target = COMPLETED
    else:
        target = FAILED

    if target == COMPLETED:
        finish_reason = reason or "completed"
    elif target == PARTIAL:
        finish_reason = reason or "partial"
    else:
        finish_reason = reason or "failed"

    machine = get_state_machine(audit_session_id)
    try:
        # Advance through remaining non-terminal states for the in-process cutover path.
        if machine.state == DISCOVERING:
            machine.transition(
                QUEUING_PAGES,
                fencing_token=machine.fencing_token,
                reason="legacy_discover_done",
            )
        if machine.state == QUEUING_PAGES:
            machine.transition(
                SCANNING_PAGES,
                fencing_token=machine.fencing_token,
                reason="legacy_queue_done",
            )
        if machine.state == SCANNING_PAGES:
            machine.transition(
                AGGREGATING,
                fencing_token=machine.fencing_token,
                reason="scan_pages_done",
            )
        if machine.state == AGGREGATING:
            machine.transition(
                VERIFYING,
                fencing_token=machine.fencing_token,
                reason="aggregate_done",
            )
        if machine.state == VERIFYING:
            machine.transition(
                target,
                fencing_token=machine.fencing_token,
                reason=finish_reason,
            )
        elif machine.state not in (COMPLETED, PARTIAL, FAILED):
            machine.transition(target, reason=finish_reason, force=True)
    except Exception as exc:
        logger.warning("Durable state finish transition failed: %s", exc)
        try:
            machine.transition(FAILED, reason=str(exc), force=True)
        except Exception:
            pass

    snap = machine.snapshot()
    persist_snapshot_to_redis(snap)
    return snap.as_dict()


def cancel_durable_scan(audit_session_id: str, *, reason: str = "cancelled") -> Dict[str, Any]:
    """Cancel across Redis + state machine so workers stop leasing new pages."""
    from core.audit.deep_scan.state_machine import get_state_machine, persist_snapshot_to_redis
    from core.jobs.audit_task_config import set_cancel_requested

    set_cancel_requested(audit_session_id)
    machine = get_state_machine(audit_session_id)
    snap = machine.cancel(reason=reason)
    persist_snapshot_to_redis(snap)
    return snap.as_dict()


def durable_progress_event(
    audit_session_id: str,
    *,
    event: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a progress event dict for the Redis bridge (E4-S5)."""
    machine = get_state_machine(audit_session_id)
    ledger = get_page_ledger(audit_session_id)
    snap = ledger.snapshot()
    return {
        "audit_session_id": audit_session_id,
        "event": event,
        "state": machine.state,
        "fencing_token": machine.fencing_token,
        "page_ledger": {
            "queued": snap.queued_count,
            "leased": snap.leased_count,
            "completed": snap.completed_count,
            "failed": snap.failed_count,
            "page_count": snap.page_count,
        },
        "payload": dict(payload or {}),
    }
