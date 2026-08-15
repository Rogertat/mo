"""Lean queries for analytics_presence_audits list and group lookup."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import load_only
from sqlmodel import Session, select

from models import AnalyticsPresenceAuditDB


STATUS_YET_TO_START = "Yet to start"

# Max platform slots per grouped audit run (launch + gtm + aep + buffer).
GROUP_LOOKUP_ROW_LIMIT = 20

# Dashboard status labels (mirrors frontend getCleanStatus / base_controller cleaner).
_COMPLETED_STATUSES = {
    "COMPLETED",
    "UNKNOWN",
    "FAIL",
    "WARN",
    "PASS",
    "POOR",
    "EXCELLENT",
    "GOOD",
    "FAIR",
    "CRITICAL",
}
_CANCELLED_STATUSES = {"CANCELLED", "CANCELED"}
_IN_PROGRESS_STATUSES = {"RUNNING", "IN_PROGRESS"}


def clean_audit_dashboard_status(overall_status: Optional[str]) -> str:
    """Map DB overall_status to dashboard UI labels."""
    if not overall_status:
        return STATUS_YET_TO_START
    status = str(overall_status).upper().replace("-", "_")
    if status in _COMPLETED_STATUSES:
        return "Completed"
    if status in _CANCELLED_STATUSES:
        return "Cancelled"
    if status == "FAILED":
        return "Failed"
    if status in _IN_PROGRESS_STATUSES:
        return "In Progress"
    spaced = str(overall_status).upper().replace("-", " ")
    if spaced in {"IN PROGRESS"}:
        return "In Progress"
    return STATUS_YET_TO_START


def resolve_dashboard_row_status(
    overall_status: Optional[str],
    audit_session_id: Optional[str],
    *,
    has_audit: bool,
) -> str:
    """
    Status used for dashboard cards/rows.

    Matches base_controller enrichment: unrecognized non-empty status with a
    session id is treated as Completed.
    """
    if not has_audit:
        return STATUS_YET_TO_START
    clean = clean_audit_dashboard_status(overall_status)
    if clean == STATUS_YET_TO_START and audit_session_id:
        raw = str(overall_status or "").strip()
        if raw and clean_audit_dashboard_status(raw) == STATUS_YET_TO_START:
            return "Completed"
    return clean


def fetch_latest_audit_meta_for_project_statement(
    db: Session,
    project_statement,
) -> List[Tuple[Any, ...]]:
    """
    One round-trip: filtered projects + latest audit meta only.

    Returns tuples of:
      (project_id, project_created_date, overall_status, health_score, audit_session_id)
    Missing audits yield NULL status/score/session.
    """
    filtered_projects = project_statement.order_by(None).subquery()
    projects_sq = select(
        filtered_projects.c.id.label("id"),
        filtered_projects.c.created_date.label("created_date"),
    ).subquery()

    max_created = (
        select(
            AnalyticsPresenceAuditDB.project_id.label("project_id"),
            func.max(AnalyticsPresenceAuditDB.created_date).label("max_created"),
        )
        .where(AnalyticsPresenceAuditDB.project_id.in_(select(projects_sq.c.id)))
        .group_by(AnalyticsPresenceAuditDB.project_id)
        .subquery()
    )
    max_id = (
        select(
            AnalyticsPresenceAuditDB.project_id.label("project_id"),
            func.max(AnalyticsPresenceAuditDB.id).label("max_id"),
        )
        .select_from(AnalyticsPresenceAuditDB)
        .join(
            max_created,
            and_(
                AnalyticsPresenceAuditDB.project_id == max_created.c.project_id,
                AnalyticsPresenceAuditDB.created_date == max_created.c.max_created,
            ),
        )
        .group_by(AnalyticsPresenceAuditDB.project_id)
        .subquery()
    )

    stmt = (
        select(
            projects_sq.c.id,
            projects_sq.c.created_date,
            AnalyticsPresenceAuditDB.overall_status,
            AnalyticsPresenceAuditDB.health_score,
            AnalyticsPresenceAuditDB.audit_session_id,
        )
        .select_from(projects_sq)
        .outerjoin(max_id, projects_sq.c.id == max_id.c.project_id)
        .outerjoin(
            AnalyticsPresenceAuditDB,
            AnalyticsPresenceAuditDB.id == max_id.c.max_id,
        )
    )
    return list(db.exec(stmt).all())


def aggregate_dashboard_summary_from_meta(
    rows: Sequence[Tuple[Any, ...]],
    *,
    row_count: int,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Build summary card counts from lightweight (project, latest-audit) rows."""
    clock = now or datetime.utcnow()
    month_start = datetime(clock.year, clock.month, 1)
    quarter_month = ((clock.month - 1) // 3) * 3 + 1
    quarter_start = datetime(clock.year, quarter_month, 1)

    completed = 0
    completed_this_month = 0
    yet_to_start = 0
    cancelled = 0
    cancelled_this_quarter = 0
    action_needed = 0

    for row in rows:
        project_created = row[1]
        overall_status = row[2]
        health_score = row[3]
        audit_session_id = row[4]
        has_audit = not (
            overall_status is None
            and health_score is None
            and audit_session_id is None
        )

        status = resolve_dashboard_row_status(
            overall_status,
            audit_session_id,
            has_audit=has_audit,
        )

        created = project_created
        if isinstance(created, datetime) and created.tzinfo is not None:
            created = created.replace(tzinfo=None)

        if status == "Completed":
            completed += 1
            if created and created >= month_start:
                completed_this_month += 1
            if health_score is not None:
                try:
                    if float(health_score) < 60:
                        action_needed += 1
                except (TypeError, ValueError):
                    pass
        elif status == STATUS_YET_TO_START:
            yet_to_start += 1
        elif status == "Cancelled":
            cancelled += 1
            if created and created >= quarter_start:
                cancelled_this_quarter += 1

    return {
        "completed": completed,
        "completed_this_month": completed_this_month,
        "yet_to_start": yet_to_start,
        "cancelled": cancelled,
        "cancelled_this_quarter": cancelled_this_quarter,
        "action_needed": action_needed,
        "project_count": len(rows),
        "row_count": row_count,
    }


def compute_analytics_presence_dashboard_summary(
    db: Session,
    project_statement,
    *,
    row_count: int,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Summary cards without loading full Project ORM rows or chunked UNION audits.

    Uses one SQL statement: filtered projects LEFT JOIN latest audit meta.
    """
    rows = fetch_latest_audit_meta_for_project_statement(db, project_statement)
    return aggregate_dashboard_summary_from_meta(rows, row_count=row_count, now=now)


def analytics_presence_audit_group_lookup_options():
    """
    Columns for GET /api/analytics-presence-audit/by-group/{id}.

    Omits evidence_summary and performance_metrics so MySQL ORDER BY
    created_date does not exhaust sort buffer memory.
    """
    return load_only(
        AnalyticsPresenceAuditDB.id,
        AnalyticsPresenceAuditDB.project_id,
        AnalyticsPresenceAuditDB.audit_session_id,
        AnalyticsPresenceAuditDB.url,
        AnalyticsPresenceAuditDB.overall_status,
        AnalyticsPresenceAuditDB.audit_group_id,
        AnalyticsPresenceAuditDB.created_date,
        AnalyticsPresenceAuditDB.technical_details,
    )


def audit_group_id_match_clause(group_key: str):
    """Match column audit_group_id or legacy JSON in technical_details."""
    column_match = AnalyticsPresenceAuditDB.audit_group_id == group_key
    json_match = (
        func.json_unquote(
            func.json_extract(
                AnalyticsPresenceAuditDB.technical_details,
                "$.audit_group_id",
            )
        )
        == group_key
    )
    return or_(column_match, json_match)


def fetch_analytics_presence_audits_by_group(
    db: Session,
    group_key: str,
    *,
    limit: int = GROUP_LOOKUP_ROW_LIMIT,
) -> List[AnalyticsPresenceAuditDB]:
    """Return grouped audit rows with a narrow SELECT and stable ordering."""
    statement = (
        select(AnalyticsPresenceAuditDB)
        .options(analytics_presence_audit_group_lookup_options())
        .where(audit_group_id_match_clause(group_key))
        .order_by(AnalyticsPresenceAuditDB.created_date.asc())
        .limit(limit)
    )
    return list(db.exec(statement).all())
