"""Migration and schema checks for quick_scan_sessions."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text
from sqlmodel import Session

from database import engine


@pytest.mark.unit
def test_quick_scan_duration_column_exists_or_migration_pending():
    """Verify migration applied; skip if DB unavailable."""
    try:
        with Session(engine) as session:
            connection = session.connection()
            if "quick_scan_sessions" not in inspect(connection).get_table_names():
                pytest.skip("quick_scan_sessions table not present")
            columns = {
                col.get("name")
                for col in inspect(connection).get_columns("quick_scan_sessions")
            }
    except Exception as exc:
        pytest.skip(f"Database not available: {exc}")

    if "scan_duration_seconds" not in columns:
        pytest.fail(
            "scan_duration_seconds column missing — run: "
            "python migrations/add_quick_scan_duration_column.py"
        )


@pytest.mark.unit
def test_duration_column_matches_results_json_sample():
    """When column exists, spot-check consistency with results_json."""
    try:
        with Session(engine) as session:
            connection = session.connection()
            if "quick_scan_sessions" not in inspect(connection).get_table_names():
                pytest.skip("quick_scan_sessions table not present")
            columns = {
                col.get("name")
                for col in inspect(connection).get_columns("quick_scan_sessions")
            }
            if "scan_duration_seconds" not in columns:
                pytest.skip("scan_duration_seconds column not migrated yet")

            row = session.execute(
                text(
                    """
                    SELECT scan_duration_seconds, results_json
                    FROM quick_scan_sessions
                    WHERE status = 'COMPLETED'
                      AND scan_duration_seconds IS NOT NULL
                      AND results_json IS NOT NULL
                    LIMIT 1
                    """
                )
            ).first()
    except Exception as exc:
        pytest.skip(f"Database not available: {exc}")

    if not row:
        pytest.skip("No completed quick scans to verify")

    col_duration, results_json = row[0], row[1]
    if isinstance(results_json, dict):
        json_duration = results_json.get("scan_duration_seconds")
    else:
        pytest.skip("results_json not dict in sample row")

    if json_duration is None:
        pytest.skip("Sample row missing results_json.scan_duration_seconds")

    assert float(col_duration) == float(json_duration)
