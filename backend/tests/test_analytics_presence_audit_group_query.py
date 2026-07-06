"""Tests for lean analytics_presence_audits group lookup queries."""

from __future__ import annotations

from sqlalchemy.dialects import mysql
from sqlmodel import select

from models import AnalyticsPresenceAuditDB
from services.analytics_presence_audit_queries import (
    GROUP_LOOKUP_ROW_LIMIT,
    analytics_presence_audit_group_lookup_options,
    audit_group_id_match_clause,
)


def test_group_lookup_query_uses_narrow_columns_and_limit():
    group_key = "d79ef108ff28400b85cb6c8363ca2122"
    statement = (
        select(AnalyticsPresenceAuditDB)
        .options(analytics_presence_audit_group_lookup_options())
        .where(audit_group_id_match_clause(group_key))
        .order_by(AnalyticsPresenceAuditDB.created_date.asc())
        .limit(GROUP_LOOKUP_ROW_LIMIT)
    )

    compiled = str(
        statement.compile(
            dialect=mysql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "evidence_summary" not in compiled
    assert "performance_metrics" not in compiled
    assert "recommendations" not in compiled
    assert "interaction_scope" not in compiled
    assert "audit_group_id" in compiled
    assert "created_date" in compiled
    assert f"LIMIT {GROUP_LOOKUP_ROW_LIMIT}" in compiled
    assert "JSON_EXTRACT" in compiled.upper()
    assert group_key in compiled


def test_group_lookup_row_limit_is_small():
    assert GROUP_LOOKUP_ROW_LIMIT <= 20
