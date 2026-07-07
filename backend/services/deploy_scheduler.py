"""Scheduled post-deploy re-check (WBS 3.6).

Reuses the 3.3 re-check path (``deploy_recheck_runner.run_recheck_for_request``)
to re-validate approved deploys on a schedule. The "which requests are due"
logic is pure/unit-testable; ``run_scheduled_rechecks`` drives the batch over a
DB session. ``execute_scheduled_recheck_run`` is the entrypoint the Celery task
calls — gated default-OFF and with an injectable session factory + scanner so
it's testable without a broker, a real DB, or a live scan.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from sqlmodel import Session, desc, select

from env_defaults import (
    env_scheduled_recheck_enabled,
    env_scheduled_recheck_interval_seconds,
)
from models import DeployRequestDB, DeployRequestRecheckDB
from services.deploy_recheck_runner import NoDeployUrlError, run_recheck_for_request
from services.deploy_request_queue import APPROVED, normalize_status

logger = logging.getLogger(__name__)


def _coerce_compare(now: datetime, other: datetime):
    """Make two datetimes comparable (handle tz-aware vs naive from SQLite)."""
    if other.tzinfo is None and now.tzinfo is not None:
        other = other.replace(tzinfo=now.tzinfo)
    elif other.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=other.tzinfo)
    return now, other


def is_recheck_due(
    *,
    status: Optional[str],
    last_recheck_at: Optional[datetime],
    now: datetime,
    interval_seconds: int,
) -> bool:
    """A request is due for a scheduled re-check when it is approved AND either
    never re-checked or its last re-check is older than ``interval_seconds``."""
    if normalize_status(status) != APPROVED:
        return False
    if last_recheck_at is None:
        return True
    now2, last2 = _coerce_compare(now, last_recheck_at)
    return (now2 - last2).total_seconds() >= interval_seconds


def find_due_recheck_requests(
    db: Session,
    *,
    now: datetime,
    interval_seconds: int,
    limit: int = 50,
) -> List[DeployRequestDB]:
    """Approved requests that are due for a re-check (capped at ``limit``)."""
    approved = db.exec(
        select(DeployRequestDB)
        .where(DeployRequestDB.status == APPROVED)
        .order_by(DeployRequestDB.updated_at)
    ).all()
    due: List[DeployRequestDB] = []
    for req in approved:
        last = db.exec(
            select(DeployRequestRecheckDB)
            .where(DeployRequestRecheckDB.deploy_request_id == req.id)
            .order_by(desc(DeployRequestRecheckDB.created_at))
        ).first()
        last_at = last.created_at if last else None
        if is_recheck_due(
            status=req.status, last_recheck_at=last_at, now=now, interval_seconds=interval_seconds
        ):
            due.append(req)
        if len(due) >= limit:
            break
    return due


def _maybe_run_aep_heal_proof(db: Session, req: Any, *, page_factory: Optional[Callable[[], Any]]) -> Optional[Dict[str, Any]]:
    """AEP Web SDK heal runtime-proof branch for the re-check.

    Returns ``None`` (so the caller falls through to the normal Analytics/Launch scan re-check)
    UNLESS ``AEP_HEAL_RECHECK_ENABLED`` is on AND this request's linked config is an AEP heal
    (``completion_details['flow'] == 'aep_websdk_heal'``). When it runs, it does a READ-ONLY proof
    (no Reactor writes), persists ``recheck_proof`` onto the config, and returns the proof dict.
    """
    from env_defaults import env_aep_heal_recheck_enabled

    if not env_aep_heal_recheck_enabled():
        return None
    from models import AutotagConfigureDB

    config = db.get(AutotagConfigureDB, getattr(req, "config_id", None))
    cd = (getattr(config, "completion_details", None) or {}) if config else {}
    if cd.get("flow") != "aep_websdk_heal":
        return None

    import asyncio

    from services.aep_heal_proof_service import real_audit_page_factory, run_aep_heal_proof_for_config

    factory = page_factory or real_audit_page_factory
    # Called from the sync scheduler/Celery thread (no running loop) -> asyncio.run is safe.
    proof = asyncio.run(run_aep_heal_proof_for_config(cd, page_factory=factory))
    new_cd = dict(cd)
    new_cd["recheck_proof"] = proof
    config.completion_details = new_cd
    db.add(config)
    db.commit()
    return proof


def run_scheduled_rechecks(
    db: Session,
    *,
    scan_runner: Callable[[str, Optional[str]], Dict[str, Any]],
    now: datetime,
    interval_seconds: int,
    limit: int = 50,
    page_factory: Optional[Callable[[], Any]] = None,
) -> List[DeployRequestRecheckDB]:
    """Run a re-check for every due approved request (best-effort per request)."""
    due = find_due_recheck_requests(db, now=now, interval_seconds=interval_seconds, limit=limit)
    results: List[DeployRequestRecheckDB] = []
    for req in due:
        try:
            # ADDITIVE: AEP heal runtime-proof branch (dark unless AEP_HEAL_RECHECK_ENABLED + an
            # AEP-heal config). When it handles the request, skip the Analytics scan re-check.
            if _maybe_run_aep_heal_proof(db, req, page_factory=page_factory) is not None:
                continue
            results.append(run_recheck_for_request(db, req, scan_runner=scan_runner))
        except NoDeployUrlError:
            logger.info("[scheduled-recheck] request %s skipped: no deployed URL", req.id)
        except Exception as exc:  # noqa: BLE001 - one bad request must not stop the batch
            logger.warning("[scheduled-recheck] request %s failed: %s", req.id, exc)
    return results


def execute_scheduled_recheck_run(
    *,
    db_factory: Optional[Callable[[], Any]] = None,
    scan_runner: Optional[Callable[[str, Optional[str]], Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
    interval_seconds: Optional[int] = None,
    limit: int = 50,
    page_factory: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    """Entrypoint for the Celery task. Gated default-OFF; injectable for tests."""
    if not env_scheduled_recheck_enabled():
        logger.debug("[scheduled-recheck] disabled (SCHEDULED_RECHECK_ENABLED off); skipping")
        return {"enabled": False, "rechecked": 0, "statuses": []}

    # Lazy defaults so importing this module never needs a DB or a browser.
    if db_factory is None:
        from database import get_db_session

        db_factory = get_db_session
    if scan_runner is None:
        from services.quick_scan.runner import run_quick_scan_in_thread

        scan_runner = run_quick_scan_in_thread
    if interval_seconds is None:
        interval_seconds = env_scheduled_recheck_interval_seconds()
    if now is None:
        now = datetime.now(timezone.utc)

    with db_factory() as db:
        results = run_scheduled_rechecks(
            db, scan_runner=scan_runner, now=now, interval_seconds=interval_seconds,
            limit=limit, page_factory=page_factory,
        )
        statuses = [r.status for r in results]
    return {"enabled": True, "rechecked": len(statuses), "statuses": statuses}
