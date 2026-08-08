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
) -> bool:
    """Write journeys + entry URL into technical_details for aggregate_scan.

    Scheduled durable runs never go through RuntimeScanSession; this stamp is
    the durable source of truth for journey execution after page drain.
    """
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
                return False

            technical = dict(audit.technical_details or {})
            url = str(entry_url or "").strip()
            if url:
                technical["entry_url"] = url
                technical["initial_url"] = url
            if journeys is not None:
                technical["journeys"] = [dict(j) for j in journeys if isinstance(j, dict)]
            if inventory_seeds is not None:
                technical["inventory_seeds"] = [
                    str(s).strip() for s in inventory_seeds if str(s).strip()
                ]
            technical["durable_orchestration"] = True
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


def normalize_orchestrate_seed_urls(
    urls: Optional[List[str]], entry_url: str
) -> Optional[List[str]]:
    """URLs to seed the ledger before page fan-out.

    When ``urls`` is empty/None, return None so discovery runs in Celery without
    pre-seeding the entry URL (avoids duplicate discovery work).
    """
    cleaned = [str(u).strip() for u in (urls or []) if str(u).strip()]
    return cleaned or None
