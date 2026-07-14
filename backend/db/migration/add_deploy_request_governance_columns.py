#!/usr/bin/env python3
"""Add the approval-gate columns to deploy_requests (roles & manager-approval gate).

``action`` records what a request asks for ('heal' | 'rollback'; NULL = legacy
row), ``payload`` stores the verbatim trigger body the requester's browser
would have sent directly (so Approve & Run replays exactly what was reviewed),
and ``run_status`` / ``run_completed_at`` / ``run_error`` persist each run's
REAL outcome on the request row — never inferred from a live config join.

``ensure_deploy_request_governance_columns`` is idempotent and is ALSO called
at backend startup (main.py, right after create_db_and_tables) so a restart
can never 500 on "Unknown column"; create_all only creates missing TABLES,
never missing columns.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import inspect, text
from sqlmodel import create_engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TABLE = "deploy_requests"
ACTION_INDEX_NAME = "ix_deploy_requests_action"

# name -> (sqlite DDL type, other-dialect DDL type)
_COLUMNS = (
    ("action", "VARCHAR(20)", "VARCHAR(20) NULL"),
    ("payload", "JSON", "JSON NULL"),
    ("run_status", "VARCHAR(20)", "VARCHAR(20) NULL"),
    ("run_completed_at", "DATETIME", "DATETIME NULL"),
    ("run_error", "VARCHAR(1000)", "VARCHAR(1000) NULL"),
)


def ensure_deploy_request_governance_columns(engine) -> None:
    """Idempotently add the approval-gate columns (+ action index) if missing."""
    with engine.connect() as connection:
        inspector = inspect(connection)
        if TABLE not in inspector.get_table_names():
            # Fresh DB: create_all builds the table straight from the model,
            # columns included — nothing to do here.
            logger.info("Table %s absent; create_all owns fresh schemas", TABLE)
            return

        columns = {col.get("name") for col in inspector.get_columns(TABLE)}
        dialect = connection.dialect.name

        for name, sqlite_type, other_type in _COLUMNS:
            if name in columns:
                continue
            ddl_type = sqlite_type if dialect == "sqlite" else other_type
            connection.execute(text(f"ALTER TABLE {TABLE} ADD COLUMN {name} {ddl_type}"))
            connection.commit()
            logger.info("Added %s.%s", TABLE, name)

        indexes = {idx.get("name") for idx in inspector.get_indexes(TABLE)}
        if ACTION_INDEX_NAME not in indexes:
            if dialect == "sqlite":
                connection.execute(
                    text(
                        f"CREATE INDEX IF NOT EXISTS {ACTION_INDEX_NAME} "
                        f"ON {TABLE} (action)"
                    )
                )
            else:
                connection.execute(
                    text(f"CREATE INDEX {ACTION_INDEX_NAME} ON {TABLE} (action)")
                )
            connection.commit()
            logger.info("Created index %s", ACTION_INDEX_NAME)


def run_migration() -> None:
    from database import create_connection_string

    engine = create_engine(create_connection_string())
    ensure_deploy_request_governance_columns(engine)


if __name__ == "__main__":
    run_migration()
