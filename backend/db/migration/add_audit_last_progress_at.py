#!/usr/bin/env python3
"""Add ``last_progress_at`` to analytics_presence_audits (Phase 13.5).

Idempotent; also invoked from backend startup so a restart never 500s on
Unknown column (create_all only creates missing tables, not columns).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(backend_dir))

from sqlalchemy import inspect, text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TABLE = "analytics_presence_audits"
COLUMN = "last_progress_at"
INDEX_NAME = "ix_analytics_presence_audits_last_progress_at"


def ensure_audit_last_progress_at_column(engine) -> None:
    """Idempotently add last_progress_at (+ index) if missing."""
    with engine.connect() as connection:
        inspector = inspect(connection)
        if TABLE not in inspector.get_table_names():
            logger.info("Table %s absent; create_all owns fresh schemas", TABLE)
            return

        columns = {col.get("name") for col in inspector.get_columns(TABLE)}
        dialect = connection.dialect.name
        if COLUMN not in columns:
            ddl_type = "DATETIME" if dialect == "sqlite" else "DATETIME NULL"
            connection.execute(
                text(f"ALTER TABLE {TABLE} ADD COLUMN {COLUMN} {ddl_type}")
            )
            connection.commit()
            logger.info("Added %s.%s", TABLE, COLUMN)

        indexes = {idx.get("name") for idx in inspector.get_indexes(TABLE)}
        if INDEX_NAME not in indexes:
            if dialect == "sqlite":
                connection.execute(
                    text(
                        f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} "
                        f"ON {TABLE} ({COLUMN})"
                    )
                )
            else:
                connection.execute(
                    text(f"CREATE INDEX {INDEX_NAME} ON {TABLE} ({COLUMN})")
                )
            connection.commit()
            logger.info("Created index %s", INDEX_NAME)


if __name__ == "__main__":
    from database import engine

    ensure_audit_last_progress_at_column(engine)
