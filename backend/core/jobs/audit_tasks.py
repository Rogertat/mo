"""Celery tasks for durable Deep Scan (Phase 4 / E4-S1–S3 stubs).

These tasks are IDs-only (no browser objects). Full page collection cutover
remains behind ``AUDIT_DEEP_DURABLE_ORCHESTRATION`` and later Phase 4/5 work.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.jobs.audit_celery_app import audit_celery_app
from core.jobs.audit_task_config import durable_orchestration_enabled

logger = logging.getLogger(__name__)


@audit_celery_app.task(name="audit.orchestrate_deep_scan", bind=True)
def orchestrate_deep_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
    entry_url: str,
    urls: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Orchestrator task: initialize durable state and queue pages."""
    from core.audit.deep_scan.orchestrator import prepare_durable_deep_scan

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
) -> Dict[str, Any]:
    """Discovery task stub — records DISCOVERING and returns seed inventory.

    Live CDP BFS remains available via DeepScanService; this task is the durable
    enqueue point for Phase 4 workers.
    """
    from core.audit.deep_scan.state_machine import DISCOVERING, get_state_machine
    from core.audit.deep_scan.url_policy import DEFAULT_URL_POLICY

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}

    machine = get_state_machine(audit_session_id)
    if machine.state == "CREATED":
        machine.transition(DISCOVERING, reason="discover_task")

    seed = DEFAULT_URL_POLICY.normalize(entry_url)
    urls = [seed] if seed else []
    if inventory_seeds:
        urls = DEFAULT_URL_POLICY.filter_urls(
            [seed] + list(inventory_seeds),
            entry_url=seed or entry_url,
        )
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "urls": urls,
        "state": machine.state,
    }


@audit_celery_app.task(name="audit.scan_page", bind=True, max_retries=1)
def scan_page_task(
    self,
    audit_session_id: str,
    audit_id: int,
    page_id: str,
    url: str,
    attempt: int = 1,
    lease_token: str = "",
) -> Dict[str, Any]:
    """Per-page task stub — leases/completes ledger rows without browser work yet."""
    from core.audit.deep_scan.page_ledger import get_page_ledger

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}

    ledger = get_page_ledger(audit_session_id)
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

    # Placeholder success — real CDP page collection lands in later Phase 4/5.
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
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "page_id": page_id,
        "url": url,
        "attempt": attempt,
        "status": "completed_stub",
    }


@audit_celery_app.task(name="audit.aggregate_scan", bind=True)
def aggregate_scan_task(
    self,
    audit_session_id: str,
    audit_id: int,
) -> Dict[str, Any]:
    """Aggregator stub — marks durable scan finished when ledger is drained."""
    from core.audit.deep_scan.orchestrator import mark_durable_scan_finished
    from core.audit.deep_scan.page_ledger import get_page_ledger

    if not durable_orchestration_enabled():
        return {"ok": False, "reason": "durable_orchestration_disabled"}

    ledger = get_page_ledger(audit_session_id)
    snap = ledger.snapshot()
    finished = mark_durable_scan_finished(
        audit_session_id=audit_session_id,
        success=snap.failed_count == 0,
        reason="aggregate_stub",
    )
    return {
        "ok": True,
        "task_id": self.request.id,
        "audit_session_id": audit_session_id,
        "audit_id": audit_id,
        "ledger": snap.as_dict(),
        "state": finished,
    }
