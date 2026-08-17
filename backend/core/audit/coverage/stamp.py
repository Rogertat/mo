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


def stamp_live_progress_counters(
    *,
    audit_id: Optional[int],
    audit_session_id: str,
    total_urls: int,
    completed_urls: int = 0,
    current_activity: Optional[str] = None,
    scan_type: Optional[str] = None,
    discovery_in_progress: bool = False,
    discovered_urls: Optional[list[str]] = None,
    discovery_source: Optional[str] = None,
    current_url_index: Optional[int] = None,
    current_page_total_interactions: Optional[int] = None,
    current_page_completed_interactions: Optional[int] = None,
    total_scenarios: Optional[int] = None,
    passed_scenarios: Optional[int] = None,
    failed_scenarios: Optional[int] = None,
    progress_percentage: Optional[int] = None,
) -> bool:
    """Persist mid-run counters the status/live UI reads from the audit row.

    Deep Scan discovery historically left ``evidence_summary`` empty until the
    orchestrator seeded URLs after crawl completion — scheduled runs looked
    frozen at 0 / "Resolving unique page count". Call this during discovery
    (and early Page Scan start) so polls see ``total_urls`` / ``completed_urls``.
    """
    if not audit_session_id and not audit_id:
        return False
    total_n = max(0, _as_int(total_urls, 0))
    completed_n = max(0, _as_int(completed_urls, 0))
    if total_n <= 0 and not discovery_in_progress:
        return False
    # Always expose at least the seed page while discovery is starting.
    if total_n <= 0:
        total_n = 1
    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = None
            if audit_id:
                audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
            if audit is None and audit_session_id:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return False
            if str(getattr(audit, "overall_status", "") or "").upper() == "CANCELLED":
                return False

            evidence = dict(audit.evidence_summary or {})
            # Never shrink a larger total already seeded by the orchestrator.
            prev_total = _as_int(evidence.get("total_urls"), 0)
            if prev_total > total_n and not discovery_in_progress:
                total_n = prev_total
            elif discovery_in_progress and prev_total > total_n:
                # Discovery may still grow; keep the max seen so far.
                total_n = max(prev_total, total_n)

            prev_completed = _as_int(evidence.get("completed_urls"), 0)
            if not discovery_in_progress:
                completed_n = max(prev_completed, completed_n)
            # During discovery, completed_urls stays at diagnosis progress (usually 0).

            evidence["total_urls"] = total_n
            evidence["completed_urls"] = completed_n
            evidence["pages_completed"] = completed_n
            evidence["live_partial"] = True
            evidence["urls_discovered"] = total_n
            evidence["discovered_urls"] = total_n
            if current_activity:
                evidence["current_activity"] = current_activity
            if current_url_index is not None:
                evidence["current_url_index"] = max(0, _as_int(current_url_index, 0))
            if current_page_total_interactions is not None:
                evidence["current_page_total_interactions"] = max(
                    0, _as_int(current_page_total_interactions, 0)
                )
            if current_page_completed_interactions is not None:
                evidence["current_page_completed_interactions"] = max(
                    0, _as_int(current_page_completed_interactions, 0)
                )
            if total_scenarios is not None:
                evidence["total_scenarios"] = max(0, _as_int(total_scenarios, 0))
            if passed_scenarios is not None:
                evidence["passed_scenarios"] = max(0, _as_int(passed_scenarios, 0))
            if failed_scenarios is not None:
                evidence["failed_scenarios"] = max(0, _as_int(failed_scenarios, 0))
            if progress_percentage is None:
                from core.audit.coverage.progress import calculate_scan_progress_percentage

                progress_percentage = calculate_scan_progress_percentage(
                    total_pages=total_n,
                    completed_pages=completed_n,
                    current_page_total_interactions=_as_int(
                        evidence.get("current_page_total_interactions"), 0
                    ),
                    current_page_completed_interactions=_as_int(
                        evidence.get("current_page_completed_interactions"), 0
                    ),
                )
            evidence["progress_percentage"] = max(0, min(100, _as_int(progress_percentage, 0)))
            if scan_type:
                evidence["scan_type"] = scan_type
            if discovery_source:
                evidence["discovery_source"] = discovery_source
            if discovery_in_progress:
                evidence["discovery_in_progress"] = True
            else:
                evidence.pop("discovery_in_progress", None)
            apply_classic_page_count_fields(
                evidence,
                declared=total_n,
                checked=completed_n if not discovery_in_progress else None,
            )
            audit.evidence_summary = evidence
            flag_modified(audit, "evidence_summary")

            technical = dict(audit.technical_details or {})
            technical["live_partial"] = True
            if scan_type:
                technical["scan_type"] = scan_type
            if discovery_source:
                technical["discovery_source"] = discovery_source
            technical["discovery_in_progress"] = bool(discovery_in_progress)
            if discovered_urls:
                ordered: list[str] = []
                seen: set[str] = set()
                for raw in discovered_urls:
                    url = str(raw or "").strip()
                    if not url or url in seen:
                        continue
                    seen.add(url)
                    ordered.append(url)
                    if len(ordered) >= 500:
                        break
                if ordered:
                    technical["requested_urls"] = ordered
                    technical["multi_url_analysis"] = len(ordered) > 1
            audit.technical_details = technical
            flag_modified(audit, "technical_details")

            # Clear scheduler placeholder once real progress is flowing.
            recs = list(getattr(audit, "recommendations", None) or [])
            if recs == ["Scheduled audit in progress..."]:
                audit.recommendations = [
                    current_activity or "Discovering pages for scheduled audit..."
                ]

            session.add(audit)
            session.commit()
            return True
    except Exception as exc:
        logger.warning(
            "Failed to stamp live progress counters for session=%s: %s",
            audit_session_id,
            exc,
        )
        return False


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
            technical_details.pop("live_partial", None)
            audit.evidence_summary = evidence_summary
            flag_modified(audit, "evidence_summary")
            audit.technical_details = technical_details
            flag_modified(audit, "technical_details")

            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.warning(
            "Failed to stamp runtime scan metadata for session=%s: %s",
            audit_session_id,
            exc,
        )
