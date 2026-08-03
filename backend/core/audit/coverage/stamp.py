"""Stamp additive scan_type + coverage fields onto finished Page/Deep audits.

Does not change ``overall_status`` or scenario rows — only evidence/technical JSON.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from core.audit.coverage.completeness import build_runtime_coverage_summary

logger = logging.getLogger(__name__)


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def coverage_counts_from_audit(audit: Any) -> tuple[int, int, int, int]:
    """Derive (declared, checked, failed, skipped) from an audit ORM row."""
    evidence = dict(getattr(audit, "evidence_summary", None) or {})
    technical = dict(getattr(audit, "technical_details", None) or {})

    requested = technical.get("requested_urls") or []
    successful = technical.get("successful_urls") or []
    failed = technical.get("failed_urls") or []

    declared = len(requested) if isinstance(requested, list) and requested else 0
    if declared <= 0:
        declared = _as_int(
            evidence.get("requested_pages") or evidence.get("total_pages_scanned"),
            0,
        )
    if declared <= 0:
        coverage = evidence.get("coverage_summary") or technical.get("coverage_summary") or {}
        if isinstance(coverage, dict):
            declared = _as_int(coverage.get("urls_declared"), 0)
    if declared <= 0:
        declared = 1  # single-page fallback

    checked = len(successful) if isinstance(successful, list) and successful else 0
    if checked <= 0:
        checked = _as_int(evidence.get("successfully_analyzed_pages"), 0)

    failed_count = len(failed) if isinstance(failed, list) and failed else 0
    if failed_count <= 0:
        failed_count = _as_int(evidence.get("failed_pages"), 0)

    # If we only know declared and failed, infer checked.
    if checked <= 0 and declared > 0 and failed_count < declared:
        checked = max(0, declared - failed_count)

    skipped = max(0, declared - checked - failed_count)
    return declared, checked, failed_count, skipped


def apply_classic_page_count_fields(
    evidence: dict[str, Any],
    *,
    declared: int,
    checked: Optional[int] = None,
    failed: Optional[int] = None,
) -> dict[str, Any]:
    """Mirror URL coverage counts into classic evidence page-count fields.

    CDP Page/Deep finish historically only wrote ``coverage_summary.urls_*``.
    Results UI and exports still read ``requested_pages`` / ``total_pages_scanned``.
    """
    declared_n = max(0, _as_int(declared, 0))
    if declared_n > 0:
        evidence["requested_pages"] = declared_n
        evidence["total_pages_scanned"] = declared_n
    if checked is not None:
        evidence["successfully_analyzed_pages"] = max(0, _as_int(checked, 0))
    if failed is not None:
        evidence["failed_pages"] = max(0, _as_int(failed, 0))
    return evidence


def stamp_runtime_scan_metadata(
    *,
    audit_id: Optional[int],
    audit_session_id: str,
    scan_type: str,
) -> None:
    """Write scan_type, coverage_summary, and gate-driven completeness_status onto the audit row."""
    if scan_type not in {"page_scan", "deep_scan"}:
        _stamp_runtime_scan_metadata_legacy(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=scan_type,
        )
        return

    from core.audit.coverage.runtime_session import RuntimeScanSession

    session = RuntimeScanSession(
        audit_id=int(audit_id or 0),
        audit_session_id=audit_session_id,
        scan_type=scan_type,
        persist_db=bool(audit_id),
    )
    session.finish()


def _stamp_runtime_scan_metadata_legacy(
    *,
    audit_id: Optional[int],
    audit_session_id: str,
    scan_type: str,
) -> None:
    """Legacy URL-count stamp for non runtime scan types."""
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = None
            if audit_id:
                audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None and audit_session_id:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return

            cancelled = str(getattr(audit, "overall_status", "") or "").upper() == "CANCELLED"
            declared, checked, failed_count, skipped = coverage_counts_from_audit(audit)

            coverage = build_runtime_coverage_summary(
                scan_type=scan_type,
                total_urls=declared,
                completed_urls=checked,
                failed_urls=failed_count,
                skipped_urls=skipped,
            )
            if cancelled:
                coverage["completeness_status"] = "failed"
                coverage["cancelled"] = True

            technical_details = dict(audit.technical_details or {})
            technical_details["scan_type"] = scan_type
            technical_details["coverage_summary"] = coverage
            audit.technical_details = technical_details
            flag_modified(audit, "technical_details")

            evidence_summary = dict(audit.evidence_summary or {})
            evidence_summary["scan_type"] = scan_type
            evidence_summary["coverage_summary"] = coverage
            evidence_summary["completeness_status"] = coverage["completeness_status"]
            apply_classic_page_count_fields(
                evidence_summary,
                declared=declared,
                checked=checked,
                failed=failed_count,
            )
            evidence_summary.pop("live_partial", None)
            audit.evidence_summary = evidence_summary
            flag_modified(audit, "evidence_summary")

            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.warning(
            "Failed to stamp runtime scan metadata for session=%s: %s",
            audit_session_id,
            exc,
        )
