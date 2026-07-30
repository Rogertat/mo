"""Query helpers for scan execution ledger tables."""

from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from models.scan_execution import (
    AuditScanAttemptDB,
    AuditScanInteractionDB,
    AuditScanJourneyDB,
    AuditScanPageDB,
)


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


__all__ = [
    "AuditScanAttemptDB",
    "AuditScanInteractionDB",
    "AuditScanJourneyDB",
    "AuditScanPageDB",
    "create_or_get_interaction",
    "create_or_get_page",
    "get_page_by_hash",
    "update_interaction_result",
    "update_page_state",
]
