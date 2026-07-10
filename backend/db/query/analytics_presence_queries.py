"""Lean queries for analytics_presence_audits list and group lookup."""

from __future__ import annotations

from typing import List

from sqlalchemy import func, or_
from sqlalchemy.orm import load_only
from sqlmodel import Session, select

from models import AnalyticsPresenceAuditDB

# Max platform slots per grouped audit run (launch + gtm + aep + buffer).
GROUP_LOOKUP_ROW_LIMIT = 20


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
