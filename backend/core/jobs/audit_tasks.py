"""Celery tasks for durable Deep Scan (Phase 4 / E4-S1–S5).

Task graph: orchestrate → discover (optional) → scan_page* → aggregate.
``scan_page`` performs real CDP page collection when nodriver is enabled;
falls back to a lightweight no-browser completion for eager/unit tests.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from core.jobs.audit_celery_app import audit_celery_app
from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    is_cancel_requested,
    load_audit_task_limits,
)
from core.jobs.domain_concurrency import get_domain_concurrency_gate
from core.realtime.audit_progress_bridge import publish_progress_event

logger = logging.getLogger(__name__)


def _persist_page_result_to_db(
    *,
    audit_id: int,
    audit_session_id: str,
    url: str,
    status: str,
    error_message: str = "",
    discovery_source: str = "durable_page_task",
) -> None:
    if not audit_id:
        return
    try:
        from database import get_db_session
        from core.audit.coverage.ledger_repository import LedgerRepository

        repo = LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
        with get_db_session() as db:
            repo.persist_url_discovered(
                db,
                normalized_url=url,
                discovery_sources=[discovery_source],
            )
            state = "audited" if status == "completed" else "failed"
            repo.persist_page_result(
                db,
                normalized_url=url,
                state=state,
                error_code=None if status == "completed" else "page_task_failed",
                error_message=error_message or None,
            )
    except Exception as exc:
        logger.debug("page result DB persist skipped: %s", exc)


def _persist_page_collection_to_audit(
    *,
    audit_id: int,
    audit_session_id: str,
    url: str,
    scenarios: List[Dict[str, Any]],
    inventory: List[Dict[str, Any]],
    ok: bool = True,
) -> None:
    """Stash page scenarios/inventory on technical_details for Phase 6 EV."""
    if not audit_id:
        return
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
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return
            technical = dict(audit.technical_details or {})
            collections = dict(technical.get("page_collections") or {})
            collections[url] = {
                "url": url,
                "scenarios": list(scenarios or []),
                "inventory": list(inventory or []),
                "ok": bool(ok),
            }
            technical["page_collections"] = collections
            requested = list(technical.get("requested_urls") or [])
            if url not in requested:
                requested.append(url)
            technical["requested_urls"] = requested
            if ok:
                successful = list(technical.get("successful_urls") or [])
                if url not in successful:
                    successful.append(url)
                technical["successful_urls"] = successful
            else:
                failed = list(technical.get("failed_urls") or [])
                if url not in failed:
                    failed.append(url)
                technical["failed_urls"] = failed
            # Flatten inventory for aggregator convenience.
            all_inventory: List[Dict[str, Any]] = []
            for entry in collections.values():
                if isinstance(entry, dict):
                    all_inventory.extend(list(entry.get("inventory") or []))
            technical["discovered_interactions"] = all_inventory
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.debug("page collection audit persist skipped: %s", exc)


def execute_page_collection(
    url: str,
    *,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run CDP page collection for one URL. Isolated for unit tests to patch."""
    from core.browser.nodriver_pool import nodriver_enabled

    platform = "launch"
    if platforms:
        platform = str(platforms[0] or "launch").strip().lower() or "launch"

    if not nodriver_enabled():
        return {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 0,
            "scenarios": [],
            "inventory": [],
        }

    import asyncio

    from core.audit.cdp_slice.runner import run_cdp_interaction_slice

    inventory: List[Dict[str, Any]] = []
    scenarios = asyncio.run(
        run_cdp_interaction_slice(
            url,
            platform,
            interaction_scope=interaction_scope,
            inventory_sink=inventory,
        )
    )
    failed = [s for s in (scenarios or []) if str(s.get("status") or "").upper() == "FAIL"]
    return {
        "ok": len(failed) == 0,
        "mode": "cdp_slice",
        "url": url,
        "scenario_count": len(scenarios or []),
        "failed_count": len(failed),
        "scenarios": list(scenarios or []),
        "inventory": list(inventory),
    }


def _is_retryable(exc: BaseException) -> bool:
    text = str(exc).lower()
    retry_tokens = ("timeout", "temporar", "connection", "websocket", "browser", "lease")
    return any(token in text for token in retry_tokens)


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

    meta = prepare_durable_deep_scan(
        audit_session_id=audit_session_id,
        urls=urls or ([entry_url] if entry_url else None),
    )
    if urls:
        for page in urls:
            scan_page_task.delay(
                audit_session_id,
                audit_id,
                "",
                page,
                platforms=platforms,
                interaction_scope=interaction_scope,
            )
    else:
        discover_urls_task.delay(
            audit_session_id,
            entry_url,
            inventory_seeds=inventory_seeds,
            audit_id=audit_id,
            platforms=platforms,
            interaction_scope=interaction_scope,
        )
    publish_progress_event(
        audit_session_id,
        durable_progress_event(
            audit_session_id,
            event="orchestrator_started",
            payload={"audit_id": audit_id, "entry_url": entry_url, "journeys": len(journeys or [])},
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
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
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
    if cdp_deep_discovery_enabled() and nodriver_enabled():
        frontier_seeds: List[str] = []
        for group in ("inventory_seeds", "sitemap", "historical"):
            frontier_seeds.extend(seed_sources.get(group) or [])
        discovery = asyncio.run(
            run_cdp_bfs_discovery(
                entry_url,
                audit_session_id=audit_session_id,
                seed_urls=frontier_seeds or None,
            )
        )
        rendered_urls = list(discovery.urls or rendered_urls)
        frontier_empty = bool(discovery.frontier_empty)

    reconciled = reconcile_inventory(
        entry_url=entry_url,
        rendered_urls=rendered_urls,
        inventory_seeds=seed_sources.get("inventory_seeds") or None,
        sitemap_urls=seed_sources.get("sitemap") or None,
        historical_urls=seed_sources.get("historical") or None,
        bfs_frontier_empty=frontier_empty,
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
            reason="page_tasks_enqueued",
        )
    )
    for url in reconciled.urls:
        if is_cancel_requested(audit_session_id):
            break
        scan_page_task.delay(
            audit_session_id,
            audit_id,
            "",
            url,
            platforms=platforms,
            interaction_scope=interaction_scope,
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
        leased = ledger.lease_next(worker_id=str(self.request.id or "eager"))
        if leased is None or leased.url != url:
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

    limits = load_audit_task_limits()
    gate = get_domain_concurrency_gate()
    acquired = gate.acquire(url, timeout_s=min(30.0, float(limits.page_soft)))
    if not acquired:
        ledger.fail(
            page_id,
            lease_token=token,
            reason="domain_concurrency_busy",
            requeue=True,
        )
        return {
            "ok": False,
            "reason": "domain_concurrency_busy",
            "page_id": page_id,
            "url": url,
            "domain": urlparse(url).hostname,
            "attempt": attempt,
        }

    collection: Dict[str, Any] = {}
    try:
        try:
            collection = execute_page_collection(
                url,
                platforms=platforms,
                interaction_scope=interaction_scope,
            )
        except Exception as exc:
            logger.warning("scan_page collection failed url=%s: %s", url, exc)
            requeue = _is_retryable(exc) and int(attempt) <= int(limits.page_max_retries)
            ledger.fail(
                page_id,
                lease_token=token,
                reason=str(exc),
                requeue=requeue,
            )
            _persist_page_result_to_db(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                url=url,
                status="failed",
                error_message=str(exc),
            )
            if requeue:
                try:
                    raise self.retry(exc=exc, countdown=2)
                except Exception:
                    pass
            return {
                "ok": False,
                "reason": "collection_failed",
                "error": str(exc),
                "page_id": page_id,
                "url": url,
                "attempt": attempt,
                "requeued": requeue,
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

        _persist_page_result_to_db(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            url=url,
            status="completed" if collection.get("ok", True) else "failed",
            error_message="" if collection.get("ok", True) else "scenario_failures",
        )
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

        verification = run_finish_runtime_verification(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_DEEP,
            project_id=project_id,
            run_ev=True,
            emit_websocket=True,
            frontier_empty=True,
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
