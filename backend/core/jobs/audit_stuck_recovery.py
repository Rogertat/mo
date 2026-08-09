"""Stuck-audit recovery for durable Deep/Page scans (manual + scheduled).

Scheduled zero-progress recovery remains in ``audit_tasks`` for schedule
reactivation. This module fails-loud durable runs that never progressed
(e.g. Redis accepts enqueue but no workers consume).
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Longer than schedule stuck (420s): durable discovery may legitimately take longer.
_DEFAULT_DURABLE_STUCK_S = 1800


def utc_age_seconds(created: Any, now: datetime) -> Optional[float]:
    """Return age in seconds for a created_date, or None if unusable."""
    if created is None:
        return None
    try:
        if getattr(created, "tzinfo", None) is None:
            created_utc = created.replace(tzinfo=timezone.utc)
        else:
            created_utc = created.astimezone(timezone.utc)
        return max(0.0, (now - created_utc).total_seconds())
    except Exception:
        return None


def durable_stuck_threshold_seconds() -> int:
    return int(
        os.getenv(
            "AUDIT_DURABLE_STUCK_AUDIT_SECONDS",
            str(_DEFAULT_DURABLE_STUCK_S),
        )
    )


def _is_durable_tech(tech: Dict[str, Any]) -> bool:
    return bool(tech.get("durable_orchestration"))


def _already_recovered(tech: Dict[str, Any]) -> bool:
    return bool(tech.get("stuck_recovered"))


def _mark_durable_stuck_failed(
    audit: Any, *, age_s: float, reason: str
) -> None:
    """Mutate audit row to terminal FAILED with operator-visible error."""
    tech = dict(audit.technical_details or {})
    tech["stuck_recovered"] = True
    tech["stuck_age_seconds"] = int(age_s)
    tech["stuck_recovery_reason"] = reason
    tech["error_message"] = (
        "Durable audit stuck with no progress — check Celery workers and Redis "
        f"broker (age={int(age_s)}s, reason={reason})"
    )
    audit.technical_details = tech
    audit.overall_status = "FAILED"
    evidence = dict(audit.evidence_summary or {})
    evidence["current_activity"] = "Audit failed — stuck with no progress"
    evidence["stuck_recovered"] = True
    audit.evidence_summary = evidence


def recover_stuck_durable_audits_sync() -> Dict[str, Any]:
    """Fail durable RUNNING audits that never produced scenarios past threshold.

    Targets manual durable Deep/Page scans (and any durable run) when workers
    are down or the wrong Redis DB is used. Skips audits already recovered.
    """
    from sqlmodel import Session, select

    from database import engine
    from models import AnalyticsPresenceAuditDB, utc_now
    from core.jobs.audit_task_config import (
        durable_orchestration_enabled,
        set_cancel_requested,
    )

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "recovered_count": 0,
            "recovered": [],
            "skipped_count": 0,
        }

    threshold_s = durable_stuck_threshold_seconds()
    max_recoveries = int(os.getenv("AUDIT_DURABLE_STUCK_AUDIT_MAX_RECOVERIES", "5"))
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
            .limit(30)
        )
        candidates = session.exec(stmt).all()

        for audit in candidates:
            if len(recovered) >= max_recoveries:
                break

            session_id = str(audit.audit_session_id or "")
            tech = dict(audit.technical_details or {})
            if not _is_durable_tech(tech):
                skipped.append(session_id)
                continue
            if _already_recovered(tech):
                skipped.append(session_id)
                continue

            age_s = utc_age_seconds(getattr(audit, "created_date", None), now)
            if age_s is None or age_s < threshold_s:
                skipped.append(session_id)
                continue

            try:
                set_cancel_requested(session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "durable stuck recovery cancel key failed session=%s: %s",
                    session_id,
                    cancel_exc,
                )

            _mark_durable_stuck_failed(
                audit,
                age_s=age_s,
                reason="durable_running_zero_scenarios_timeout",
            )
            session.add(audit)
            session.commit()
            recovered.append(session_id)
            logger.warning(
                "durable stuck recovery failed-loud session=%s age_s=%s",
                session_id,
                int(age_s),
            )

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "recovered_count": len(recovered),
        "recovered": recovered,
        "skipped_count": len(skipped),
    }
