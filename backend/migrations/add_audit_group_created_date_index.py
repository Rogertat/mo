#!/usr/bin/env python3
"""Add composite index (audit_group_id, created_date) for group lookup queries."""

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

INDEX_NAME = "ix_analytics_presence_audit_group_created"


def run_migration() -> None:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        inspector = inspect(connection)
        if "analytics_presence_audits" not in inspector.get_table_names():
            logger.warning("analytics_presence_audits table not found; skipping")
            return

        indexes = {idx.get("name") for idx in inspector.get_indexes("analytics_presence_audits")}
        if INDEX_NAME in indexes:
            logger.info("Index %s already exists", INDEX_NAME)
            return

        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(
                text(
                    f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} "
                    "ON analytics_presence_audits (audit_group_id, created_date)"
                )
            )
        else:
            connection.execute(
                text(
                    f"CREATE INDEX {INDEX_NAME} "
                    "ON analytics_presence_audits (audit_group_id, created_date)"
                )
            )
        connection.commit()
        logger.info("Created index %s", INDEX_NAME)


if __name__ == "__main__":
    run_migration()
