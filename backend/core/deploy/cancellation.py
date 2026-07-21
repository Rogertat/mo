"""Durable cooperative cancellation for Auto Heal deployments.

Cancellation state is stored in ``AutotagConfigureDB.implementation_results`` so
API and worker processes observe the same request. Workers stop between remote
operations; the publish gate makes cancellation and publishing mutually
exclusive.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import HTTPException
from sqlmodel import Session, select

from models import AutotagConfigureDB


TERMINAL_IMPLEMENTATION_STATUSES = {
    "cancelled",
    "completed",
    "error",
    "failed",
}


class ImplementationCancellationRequested(Exception):
    """Raised in a worker after a cancellation request is durably acknowledged."""


def load_implementation_results(config: AutotagConfigureDB) -> Dict[str, Any]:
    try:
        value = json.loads(config.implementation_results or "{}")
    except (json.JSONDecodeError, TypeError):
        value = {}
    return value if isinstance(value, dict) else {}


def lock_implementation_config(
    db: Session,
    implementation_id: str,
) -> AutotagConfigureDB | None:
    statement = (
        select(AutotagConfigureDB)
        .where(AutotagConfigureDB.implementation_id == implementation_id)
        .with_for_update()
    )
    return db.exec(statement).first()


def mark_implementation_cancelled(
    config: AutotagConfigureDB,
    results: Dict[str, Any],
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    results["status"] = "cancelled"
    results["cancel_requested"] = True
    results["cancellable"] = False
    results["implementation_finalized"] = True
    results["cancelled_at"] = now
    results.pop("error", None)

    for step in results.get("steps") or []:
        if isinstance(step, dict) and step.get("status") == "running":
            step["status"] = "cancelled"
            step["completed_at"] = now

    config.auto_tag_status = "cancelled"
    config.error_details = None
    config.implementation_results = json.dumps(results, default=str)
    config.updated_at = datetime.now(timezone.utc)


def request_implementation_cancellation(
    db: Session,
    implementation_id: str,
) -> Dict[str, Any]:
    """Atomically request cancellation unless publishing has already started."""

    config = lock_implementation_config(db, implementation_id)
    if not config:
        raise HTTPException(status_code=404, detail="Implementation not found")

    results = load_implementation_results(config)
    stored_id = str(results.get("implementation_id") or "").strip()
    if stored_id and stored_id != implementation_id:
        # AEP/Launch may stamp the new run id on the config just before the worker
        # initializes its step payload. Do not let the previous run's terminal
        # payload prevent cancelling this newly dispatched implementation.
        results = {
            "implementation_id": implementation_id,
            "status": "pending",
            "current_step": 0,
            "total_steps": 1,
            "steps": [],
            "results": {},
            "implementation_finalized": False,
        }

    status = str(results.get("status") or config.auto_tag_status or "").lower()
    if status == "cancelled":
        return {
            "implementation_id": implementation_id,
            "status": "cancelled",
            "message": "Auto Heal is already cancelled.",
        }
    if status in TERMINAL_IMPLEMENTATION_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Auto Heal cannot be cancelled because it is already {status}.",
        )
    if results.get("publish_started"):
        raise HTTPException(
            status_code=409,
            detail=(
                "Auto Heal is already publishing and can no longer be safely cancelled. "
                "Wait for completion, then use Rollback if needed."
            ),
        )

    results["implementation_id"] = implementation_id
    results["cancel_requested"] = True
    results["cancellable"] = True
    results["cancel_requested_at"] = datetime.now(timezone.utc).isoformat()
    config.implementation_results = json.dumps(results, default=str)
    config.updated_at = datetime.now(timezone.utc)
    db.add(config)
    db.commit()

    return {
        "implementation_id": implementation_id,
        "status": "cancel_requested",
        "message": "Cancellation requested. Auto Heal will stop at the next safe checkpoint.",
    }
