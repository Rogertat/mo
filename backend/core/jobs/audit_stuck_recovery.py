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


def _discovery_heartbeat_fresh(session_id: str, *, max_age_s: float = 120.0) -> bool:
    """True when Redis discovery heartbeat was updated recently (crawl still alive)."""
    try:
        from core.jobs.audit_task_config import make_redis_client

        client = make_redis_client()
        if client is None:
            return False
        raw = client.get(f"xdr:deep_discovery_hb:{session_id}")
        if not raw:
            return False
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        ts = float(str(text).split(":", 1)[0])
        import time as _time

        return (_time.time() - ts) <= float(max_age_s)
    except Exception:
        return False


def _stamp_discovery_redispatch(audit: Any, *, count: int) -> None:
    tech = dict(audit.technical_details or {})
    tech["discovery_redispatch_count"] = int(count)
    tech["discovery_redispatch_at"] = datetime.now(timezone.utc).isoformat()
    audit.technical_details = tech


def recover_stuck_discovering_audits_sync() -> Dict[str, Any]:
    """Redispatch or fail durable audits stuck in discovery with an empty ledger.

    First recovery: re-queue ``audit.discover_urls`` with ``force_sitemap_fallback``.
    Second pass past threshold: fail-loud (same as zero-scenario stuck recovery).
    """
    from sqlmodel import Session, select

    from core.audit.deep_scan.page_ledger import get_page_ledger
    from core.jobs.audit_task_config import (
        discovering_stuck_threshold_seconds,
        durable_orchestration_enabled,
        set_cancel_requested,
    )
    from database import engine
    from models import AnalyticsPresenceAuditDB, utc_now

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "redispatched_count": 0,
            "failed_count": 0,
            "skipped_count": 0,
        }

    threshold_s = discovering_stuck_threshold_seconds()
    max_actions = int(os.getenv("AUDIT_DISCOVERING_STUCK_MAX_RECOVERIES", "5"))
    now = utc_now()
    redispatched: List[str] = []
    failed: List[str] = []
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
            if len(redispatched) + len(failed) >= max_actions:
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
                ledger = get_page_ledger(session_id)
                if int(ledger.snapshot().page_count or 0) > 0:
                    skipped.append(session_id)
                    continue
            except Exception:
                pass

            if _discovery_heartbeat_fresh(session_id, max_age_s=180.0):
                skipped.append(session_id)
                continue

            prior = int(tech.get("discovery_redispatch_count") or 0)
            entry_url = str(
                tech.get("entry_url") or tech.get("initial_url") or ""
            ).strip()
            if prior < 1 and entry_url:
                try:
                    from core.jobs.audit_celery_app import audit_celery_app
                    from core.platform.ids import coerce_canonical_platforms

                    platforms = coerce_canonical_platforms(
                        tech.get("platforms"),
                        audit_type=tech.get("audit_type"),
                    )
                    scope = tech.get("interaction_scope")
                    if not isinstance(scope, list):
                        scope = None
                    seeds = tech.get("inventory_seeds") or None
                    target = tech.get("requested_page_target")
                    audit_celery_app.send_task(
                        "audit.discover_urls",
                        args=[session_id, entry_url],
                        kwargs={
                            "inventory_seeds": list(seeds)
                            if isinstance(seeds, list)
                            else None,
                            "audit_id": int(getattr(audit, "id", 0) or 0),
                            "platforms": platforms or None,
                            "interaction_scope": scope,
                            "requested_page_target": int(target)
                            if target is not None
                            else None,
                            "force_sitemap_fallback": True,
                        },
                        queue="audit-discovery",
                    )
                    _stamp_discovery_redispatch(audit, count=prior + 1)
                    session.add(audit)
                    session.commit()
                    redispatched.append(session_id)
                    logger.warning(
                        "discovering stuck recovery redispatched sitemap fallback "
                        "session=%s age_s=%s",
                        session_id,
                        int(age_s),
                    )
                    continue
                except Exception as redispatch_exc:
                    logger.warning(
                        "discovering stuck redispatch failed session=%s: %s",
                        session_id,
                        redispatch_exc,
                    )

            try:
                set_cancel_requested(session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "discovering stuck cancel key failed session=%s: %s",
                    session_id,
                    cancel_exc,
                )
            _mark_durable_stuck_failed(
                audit,
                age_s=age_s,
                reason="discovering_zero_pages_timeout",
            )
            session.add(audit)
            session.commit()
            failed.append(session_id)
            logger.warning(
                "discovering stuck recovery failed-loud session=%s age_s=%s",
                session_id,
                int(age_s),
            )

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "redispatched_count": len(redispatched),
        "redispatched": redispatched,
        "failed_count": len(failed),
        "failed": failed,
        "skipped_count": len(skipped),
    }
