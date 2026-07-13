"""Startup reconciliation of interrupted deploy runs (roles & approval gate).

The backend is single-process with no auto-reload: a restart kills every
background heal task. Without a sweep, configs stay 'implementing' and
consumed deploy requests stay 'running' forever — the UI renders a spinner
that never resolves and P4's "Failed — re-request needed" can never appear.

A fresh process provably has no live background work, so anything still
marked running at startup is dead and is recorded as failed.
"""

from __future__ import annotations

import json
import logging
from typing import Dict

from sqlalchemy import or_
from sqlmodel import Session, select

from models import AutotagConfigureDB, DeployRequestDB
from models.base import utc_now
from core.governance.deploy_authz import RUN_FAILED, RUN_RUNNING

logger = logging.getLogger(__name__)

_RESTART_NOTE = "Backend restarted before this run finished — submit a new request."


def reconcile_interrupted_deploy_runs(db: Session) -> Dict[str, int]:
    """Mark provably-dead runs failed. Returns counts for logging/tests."""
    configs_failed = 0
    for config in db.exec(
        select(AutotagConfigureDB).where(AutotagConfigureDB.auto_tag_status == "implementing")
    ).all():
        config.auto_tag_status = "failed"
        if not config.error_details:
            config.error_details = json.dumps({"error": _RESTART_NOTE})
        config.updated_at = utc_now()
        db.add(config)
        configs_failed += 1

    requests_failed = 0
    for req in db.exec(
        select(DeployRequestDB)
        .where(DeployRequestDB.implementation_id.is_not(None))
        .where(DeployRequestDB.implementation_id != "")
        .where(
            or_(
                DeployRequestDB.run_status.is_(None),
                DeployRequestDB.run_status == RUN_RUNNING,
            )
        )
    ).all():
        req.run_status = RUN_FAILED
        req.run_error = _RESTART_NOTE
        req.run_completed_at = utc_now()
        req.updated_at = utc_now()
        db.add(req)
        requests_failed += 1

    if configs_failed or requests_failed:
        db.commit()
    return {"configs_failed": configs_failed, "requests_failed": requests_failed}


def run_startup_deploy_reconciliation() -> None:
    """Best-effort startup entrypoint (never blocks boot)."""
    try:
        from database import get_db_session

        with get_db_session() as db:
            counts = reconcile_interrupted_deploy_runs(db)
        if counts["configs_failed"] or counts["requests_failed"]:
            logger.info(
                "[deploy-reconcile] marked %s stuck config(s) and %s consumed request(s) failed after restart",
                counts["configs_failed"],
                counts["requests_failed"],
            )
    except Exception as exc:  # noqa: BLE001 - reconciliation must never block startup
        logger.warning("[deploy-reconcile] startup sweep failed: %s", exc)
