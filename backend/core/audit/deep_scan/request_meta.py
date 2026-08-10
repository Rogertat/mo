"""Persist durable Deep Scan request metadata for aggregate / journeys."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)


def stamp_durable_deep_scan_request_meta(
    *,
    audit_id: int,
    audit_session_id: str,
    entry_url: str,
    journeys: Optional[Sequence[Dict[str, Any]]] = None,
    inventory_seeds: Optional[Sequence[str]] = None,
    platforms: Optional[Sequence[str]] = None,
    audit_type: Optional[str] = None,
    requested_page_target: Optional[int] = None,
) -> bool:
    """Write journeys + entry URL into technical_details for aggregate_scan.

    Scheduled durable runs never go through RuntimeScanSession; this stamp is
    the durable source of truth for journey execution after page drain.
    Also persists ``audit_type`` / ``platforms`` (launch | gtm | aep_websdk) so
    watchdog redispatches and CDP collection keep the selected platform.
    """
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from core.platform.ids import coerce_canonical_platforms
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is None:
                return False

            technical = dict(audit.technical_details or {})
            url = str(entry_url or "").strip()
            if url:
                technical["entry_url"] = url
                technical["initial_url"] = url
            if journeys is not None:
                technical["journeys"] = [
                    dict(j) for j in journeys if isinstance(j, dict)
                ]
            if inventory_seeds is not None:
                technical["inventory_seeds"] = [
                    str(s).strip() for s in inventory_seeds if str(s).strip()
                ]
            canonical = coerce_canonical_platforms(
                platforms, audit_type=audit_type
            )
            if canonical:
                technical["audit_type"] = canonical[0]
                technical["platforms"] = canonical
            if requested_page_target is not None:
                technical["requested_page_target"] = int(requested_page_target)
            technical["durable_orchestration"] = True
            technical["scan_type"] = (
                technical.get("scan_type") or "deep_scan"
            )
            technical["durable_phase"] = (
                technical.get("durable_phase") or "DISCOVERING"
            )
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
            return True
    except Exception as exc:
        logger.warning(
            "Failed to stamp durable deep scan request meta session=%s: %s",
            audit_session_id,
            exc,
        )
        return False


def stamp_durable_phase(
    *,
    audit_session_id: str,
    phase: str,
    audit_id: Optional[int] = None,
) -> bool:
    """Persist current Deep Scan phase for phase-aware stuck recovery."""
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        state = str(phase or "").strip().upper()
        if not state:
            return False

        with get_db_session() as session:
            audit = None
            if audit_id is not None:
                audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is None:
                return False
            previous = dict(audit.technical_details or {})
            technical = dict(previous)
            evidence = dict(audit.evidence_summary or {})
            technical["durable_phase"] = state
            technical["scan_type"] = (
                technical.get("scan_type") or "deep_scan"
            )
            evidence["durable_phase"] = state
            if state == "DISCOVERING":
                technical["discovery_in_progress"] = True
                evidence["discovery_in_progress"] = True
            elif state in {
                "QUEUING_PAGES",
                "SCANNING_PAGES",
                "AGGREGATING",
                "VERIFYING",
                "COMPLETED",
                "PARTIAL",
                "FAILED",
                "CANCELLED",
            }:
                technical["discovery_in_progress"] = False
                evidence.pop("discovery_in_progress", None)
                technical["discovery_completed"] = True
            from core.jobs.audit_worker_trace import preserve_correlation_keys

            technical = preserve_correlation_keys(technical, previous)
            audit.technical_details = technical
            audit.evidence_summary = evidence
            flag_modified(audit, "technical_details")
            flag_modified(audit, "evidence_summary")
            session.add(audit)
            session.commit()
            return True
    except Exception as exc:
        logger.warning(
            "Failed to stamp durable phase session=%s phase=%s: %s",
            audit_session_id,
            phase,
            exc,
        )
        return False


def stamp_audit_platforms(
    *,
    audit_id: int,
    audit_session_id: str,
    platforms: Optional[Sequence[str]] = None,
    audit_type: Optional[str] = None,
) -> bool:
    """Persist canonical ``audit_type`` / ``platforms`` on the audit row only."""
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from core.platform.ids import coerce_canonical_platforms
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        canonical = coerce_canonical_platforms(platforms, audit_type=audit_type)
        if not canonical:
            return False

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id
                        == audit_session_id
                    )
                ).first()
            if audit is None:
                return False
            previous = dict(audit.technical_details or {})
            technical = dict(previous)
            technical["audit_type"] = canonical[0]
            technical["platforms"] = canonical
            from core.jobs.audit_worker_trace import preserve_correlation_keys

            technical = preserve_correlation_keys(technical, previous)
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
            return True
    except Exception as exc:
        logger.warning(
            "Failed to stamp audit platforms session=%s: %s",
            audit_session_id,
            exc,
        )
        return False


def normalize_orchestrate_seed_urls(
    urls: Optional[List[str]], entry_url: str
) -> Optional[List[str]]:
    """URLs to seed the ledger before page fan-out.

    When ``urls`` is empty/None, return None so discovery runs in Celery
    without pre-seeding the entry URL (avoids duplicate discovery work).
    """
    _ = entry_url
    cleaned = [str(u).strip() for u in (urls or []) if str(u).strip()]
    return cleaned or None
