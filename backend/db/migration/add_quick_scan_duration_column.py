#!/usr/bin/env python3
"""Add scan_duration_seconds column to quick_scan_sessions."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import inspect, text
from sqlmodel import create_engine

from database import create_connection_string

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_quick_scan_duration_column() -> None:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        inspector = inspect(connection)
        columns = {col.get("name") for col in inspector.get_columns("quick_scan_sessions")}
        if "scan_duration_seconds" in columns:
            logger.info("Column quick_scan_sessions.scan_duration_seconds already exists")
        else:
            dialect = connection.dialect.name
            if dialect == "sqlite":
                connection.execute(
                    text(
                        "ALTER TABLE quick_scan_sessions "
                        "ADD COLUMN scan_duration_seconds REAL"
                    )
                )
            else:
                connection.execute(
                    text(
                        "ALTER TABLE quick_scan_sessions "
                        "ADD COLUMN scan_duration_seconds DOUBLE NULL"
                    )
                )
            connection.commit()
            logger.info("Added quick_scan_sessions.scan_duration_seconds")

        # Backfill from results_json where available
        dialect = connection.dialect.name
        if dialect == "sqlite":
            backfill_sql = text(
                """
                UPDATE quick_scan_sessions
                SET scan_duration_seconds = CAST(
                    json_extract(results_json, '$.scan_duration_seconds') AS REAL
                )
                WHERE scan_duration_seconds IS NULL
                  AND results_json IS NOT NULL
                  AND json_extract(results_json, '$.scan_duration_seconds') IS NOT NULL
                """
            )
        else:
            backfill_sql = text(
                """
                UPDATE quick_scan_sessions
                SET scan_duration_seconds = JSON_EXTRACT(
                    results_json, '$.scan_duration_seconds'
                )
                WHERE scan_duration_seconds IS NULL
                  AND results_json IS NOT NULL
                  AND JSON_EXTRACT(results_json, '$.scan_duration_seconds') IS NOT NULL
                """
            )

        result = connection.execute(backfill_sql)
        connection.commit()
        logger.info("Backfilled scan_duration_seconds rows: %s", result.rowcount)


if __name__ == "__main__":
    add_quick_scan_duration_column()
