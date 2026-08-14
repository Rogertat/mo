"""Query helpers for scan execution ledger tables."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlmodel import Session, select

from models.scan_execution import (
    AuditScanAttemptDB,
    AuditScanInteractionDB,
    AuditScanJourneyDB,
    AuditScanPageDB,
)

# Default TTL for age-based ledger retention (overridable via env).
DEFAULT_LEDGER_RETENTION_DAYS = 90


def ledger_retention_days() -> int:
    """Return configured retention window in days (minimum 1)."""
    raw = os.getenv("AUDIT_SCAN_LEDGER_RETENTION_DAYS", "").strip()
    if not raw:
        return DEFAULT_LEDGER_RETENTION_DAYS
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_LEDGER_RETENTION_DAYS


def retention_cutoff(*, older_than_days: Optional[int] = None) -> datetime:
    """UTC cutoff for age-based cleanup (rows with created_at strictly older)."""
    days = older_than_days if older_than_days is not None else ledger_retention_days()
    days = max(1, int(days))
    return datetime.now(timezone.utc) - timedelta(days=days)


def get_page_by_hash(db: Session, *, audit_id: int, url_hash: str) -> Optional[AuditScanPageDB]:
    statement = select(AuditScanPageDB).where(
        AuditScanPageDB.audit_id == audit_id,
        AuditScanPageDB.url_hash == url_hash,
    )
    return db.exec(statement).first()


def create_or_get_page(
    db: Session,
    *,
    audit_id: int,
    audit_session_id: str,
    normalized_url: str,
    url_hash: str,
    discovery_sources: Optional[list] = None,
) -> AuditScanPageDB:
    page = get_page_by_hash(db, audit_id=audit_id, url_hash=url_hash)
    if page is not None:
        return page
    page = AuditScanPageDB(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        normalized_url=normalized_url,
        url_hash=url_hash,
        discovery_sources=list(discovery_sources or []),
    )
    db.add(page)
    db.commit()
    db.refresh(page)
    return page


def create_or_get_interaction(
    db: Session,
    *,
    audit_id: int,
    audit_session_id: str,
    page_id: int,
    interaction_filter_key: str,
    locator_fingerprint: str,
    safety_classification: Optional[str] = None,
) -> AuditScanInteractionDB:
    statement = select(AuditScanInteractionDB).where(
        AuditScanInteractionDB.page_id == page_id,
        AuditScanInteractionDB.interaction_filter_key == interaction_filter_key,
        AuditScanInteractionDB.locator_fingerprint == locator_fingerprint,
    )
    row = db.exec(statement).first()
    if row is not None:
        if safety_classification and not row.safety_classification:
            row.safety_classification = safety_classification
            db.add(row)
            db.commit()
            db.refresh(row)
        return row
    row = AuditScanInteractionDB(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        page_id=page_id,
        interaction_filter_key=interaction_filter_key,
        locator_fingerprint=locator_fingerprint,
        safety_classification=safety_classification,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_interaction_result(
    db: Session,
    row: AuditScanInteractionDB,
    *,
    state: str,
    safety_classification: Optional[str] = None,
    skip_reason: Optional[str] = None,
    failure_reason: Optional[str] = None,
    attempted: Optional[bool] = None,
    executed: Optional[bool] = None,
    observed: Optional[bool] = None,
    eligible: Optional[bool] = None,
    correlated_beacon_ids: Optional[list] = None,
) -> AuditScanInteractionDB:
    """Persist terminal interaction disposition (Phase 5 / E5-S2)."""
    row.state = state
    if safety_classification is not None:
        row.safety_classification = safety_classification
    if skip_reason is not None:
        row.skip_reason = skip_reason
    if failure_reason is not None:
        row.failure_reason = failure_reason
    if attempted is not None:
        row.attempted = bool(attempted)
    if executed is not None:
        row.executed = bool(executed)
    if observed is not None:
        row.observed = bool(observed)
    if eligible is not None:
        row.eligible = bool(eligible)
    if correlated_beacon_ids is not None:
        row.correlated_beacon_ids = list(correlated_beacon_ids)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_page_state(
    db: Session,
    page: AuditScanPageDB,
    *,
    state: str,
    attempt_count: Optional[int] = None,
    error_code: Optional[str] = None,
    error_message: Optional[str] = None,
) -> AuditScanPageDB:
    page.state = state
    if attempt_count is not None:
        page.attempt_count = attempt_count
    if error_code is not None:
        page.error_code = error_code
    if error_message is not None:
        page.error_message = error_message
    db.add(page)
    db.commit()
    db.refresh(page)
    return page


def cleanup_scan_execution_older_than(
    db: Session,
    *,
    older_than_days: Optional[int] = None,
    cutoff: Optional[datetime] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Delete ledger rows older than the retention cutoff (TTL/age-based).

    Order: interactions → attempts → journeys → pages (children before parents).
    Returns counts per table; when ``dry_run`` is True, no rows are deleted.
    """
    threshold = cutoff or retention_cutoff(older_than_days=older_than_days)
    # Normalize naive datetimes to UTC for SQLite/MySQL mixed comparisons.
    if threshold.tzinfo is None:
        threshold = threshold.replace(tzinfo=timezone.utc)

    def _fetch(model, *, time_field: str = "created_at"):
        column = getattr(model, time_field)
        return list(db.exec(select(model).where(column < threshold)).all())

    interactions = _fetch(AuditScanInteractionDB)
    # Attempts use started_at (no created_at column).
    attempts = _fetch(AuditScanAttemptDB, time_field="started_at")
    journeys = _fetch(AuditScanJourneyDB)
    pages = _fetch(AuditScanPageDB)

    counts: Dict[str, int] = {
        "interactions": len(interactions),
        "attempts": len(attempts),
        "journeys": len(journeys),
        "pages": len(pages),
    }

    if dry_run:
        return {
            "cutoff": threshold.isoformat(),
            "deleted": False,
            "counts": counts,
        }

    for row in (*interactions, *attempts, *journeys, *pages):
        db.delete(row)
    db.commit()
    return {
        "cutoff": threshold.isoformat(),
        "deleted": True,
        "counts": counts,
    }


__all__ = [
    "AuditScanAttemptDB",
    "AuditScanInteractionDB",
    "AuditScanJourneyDB",
    "AuditScanPageDB",
    "DEFAULT_LEDGER_RETENTION_DAYS",
    "cleanup_scan_execution_older_than",
    "create_or_get_interaction",
    "create_or_get_page",
    "get_page_by_hash",
    "ledger_retention_days",
    "retention_cutoff",
    "update_interaction_result",
    "update_page_state",
]
