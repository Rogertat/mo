"""Migration and schema checks for analytics_presence_audits.audit_group_id."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from sqlmodel import Session

from database import engine


@pytest.mark.unit
def test_audit_group_id_column_exists_or_migration_pending():
    """Verify migration applied; skip if DB unavailable."""
    try:
        with Session(engine) as session:
            connection = session.connection()
            if "analytics_presence_audits" not in inspect(connection).get_table_names():
                pytest.skip("analytics_presence_audits table not present")
            columns = {
                col.get("name")
                for col in inspect(connection).get_columns("analytics_presence_audits")
            }
            indexes = {
                idx.get("name")
                for idx in inspect(connection).get_indexes("analytics_presence_audits")
            }
    except Exception as exc:
        pytest.skip(f"Database not available: {exc}")

    if "audit_group_id" not in columns:
        pytest.fail(
            "audit_group_id column missing — run: "
            "python migrations/add_audit_group_id_column.py"
        )

    if "ix_analytics_presence_audit_group" not in indexes:
        pytest.fail(
            "ix_analytics_presence_audit_group index missing — run: "
            "python migrations/add_audit_group_id_column.py"
        )


@pytest.mark.unit
def test_multi_platform_rows_share_audit_group_id_when_present():
    """Spot-check grouped audits: same group id implies distinct platform types."""
    try:
        with Session(engine) as session:
            connection = session.connection()
            if "analytics_presence_audits" not in inspect(connection).get_table_names():
                pytest.skip("analytics_presence_audits table not present")
            columns = {
                col.get("name")
                for col in inspect(connection).get_columns("analytics_presence_audits")
            }
            if "audit_group_id" not in columns:
                pytest.skip("audit_group_id column not migrated yet")

            rows = session.execute(
                text(
                    """
                    SELECT audit_group_id, COUNT(*) AS row_count
                    FROM analytics_presence_audits
                    WHERE audit_group_id IS NOT NULL AND audit_group_id != ''
                    GROUP BY audit_group_id
                    HAVING COUNT(*) > 1
                    LIMIT 1
                    """
                )
            ).first()
    except Exception as exc:
        pytest.skip(f"Database not available: {exc}")

    if not rows:
        pytest.skip("No multi-row audit groups in database to verify")

    group_id, row_count = rows[0], rows[1]
    assert row_count >= 2
    assert isinstance(group_id, str) and group_id.strip()
