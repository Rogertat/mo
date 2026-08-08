"""Phase 13.5 — startup reaper for orphaned RUNNING audits."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _as_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _heartbeat_at(audit: Any) -> Optional[datetime]:
    last = _as_aware(getattr(audit, "last_progress_at", None))
    if last is not None:
        return last
    return _as_aware(getattr(audit, "created_date", None))


def reap_orphaned_running_audits(
    *,
    stale_after_s: Optional[int] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Fail RUNNING audits with a stale heartbeat.

    Durable sessions are left RUNNING but stamped for the watchdog; in-process
    sessions are marked FAILED with ``orphaned_by_restart``.
    """
    from sqlalchemy.orm.attributes import flag_modified
    from sqlmodel import select

    from core.jobs.audit_task_config import audit_orphan_reaper_stale_seconds
    from core.jobs.audit_watchdog import is_durable_audit_row
    from database import get_db_session
    from models import AnalyticsPresenceAuditDB
    from models.base import utc_now

    threshold = int(
        stale_after_s
        if stale_after_s is not None
        else audit_orphan_reaper_stale_seconds()
    )
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(seconds=threshold)

    failed: List[str] = []
    handed_to_watchdog: List[str] = []
    skipped: List[str] = []

    with get_db_session() as session:
        rows = list(
            session.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.overall_status == "RUNNING"
                )
            ).all()
        )
        for audit in rows:
            session_id = str(audit.audit_session_id or "")
            beat = _heartbeat_at(audit)
            if beat is None or beat > cutoff:
                skipped.append(session_id)
                continue
            technical = dict(audit.technical_details or {})
            if is_durable_audit_row(audit):
                technical["orphan_reaper"] = {
                    "action": "hand_to_watchdog",
                    "stale_after_s": threshold,
                    "at": current.isoformat(),
                }
                audit.technical_details = technical
                flag_modified(audit, "technical_details")
                if hasattr(audit, "last_progress_at"):
                    # Keep RUNNING; nudge heartbeat so we don't re-stamp every boot
                    # while still letting watchdog drive redispatch/deadline.
                    audit.last_progress_at = utc_now()
                session.add(audit)
                handed_to_watchdog.append(session_id)
                continue

            technical["failure_reason"] = "orphaned_by_restart"
            technical["orphan_reaper"] = {
                "action": "failed",
                "stale_after_s": threshold,
                "at": current.isoformat(),
            }
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            audit.overall_status = "FAILED"
            if hasattr(audit, "last_progress_at"):
                audit.last_progress_at = utc_now()
            session.add(audit)
            failed.append(session_id)
        session.commit()

    logger.info(
        "orphan reaper: failed=%s handed_to_watchdog=%s skipped=%s",
        len(failed),
        len(handed_to_watchdog),
        len(skipped),
    )
    return {
        "ok": True,
        "failed": failed,
        "handed_to_watchdog": handed_to_watchdog,
        "skipped": skipped,
        "stale_after_s": threshold,
    }
