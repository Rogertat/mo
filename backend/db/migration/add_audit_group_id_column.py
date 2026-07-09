#!/usr/bin/env python3
"""Add audit_group_id column to analytics_presence_audits and backfill from JSON."""

from __future__ import annotations

import json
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

INDEX_NAME = "ix_analytics_presence_audit_group"


def _extract_group_id_from_technical_details(raw) -> str | None:
    if not isinstance(raw, dict):
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                return None
        else:
            return None
    value = raw.get("audit_group_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def run_migration() -> None:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        inspector = inspect(connection)
        columns = {col.get("name") for col in inspector.get_columns("analytics_presence_audits")}
        dialect = connection.dialect.name

        if "audit_group_id" not in columns:
            if dialect == "sqlite":
                connection.execute(
                    text(
                        "ALTER TABLE analytics_presence_audits "
                        "ADD COLUMN audit_group_id VARCHAR(64)"
                    )
                )
            else:
                connection.execute(
                    text(
                        "ALTER TABLE analytics_presence_audits "
                        "ADD COLUMN audit_group_id VARCHAR(64) NULL"
                    )
                )
            connection.commit()
            logger.info("Added analytics_presence_audits.audit_group_id")
        else:
            logger.info("Column analytics_presence_audits.audit_group_id already exists")

        indexes = {idx.get("name") for idx in inspector.get_indexes("analytics_presence_audits")}
        if INDEX_NAME not in indexes:
            if dialect == "sqlite":
                connection.execute(
                    text(
                        f"CREATE INDEX IF NOT EXISTS {INDEX_NAME} "
                        "ON analytics_presence_audits (audit_group_id)"
                    )
                )
            else:
                connection.execute(
                    text(
                        f"CREATE INDEX {INDEX_NAME} "
                        "ON analytics_presence_audits (audit_group_id)"
                    )
                )
            connection.commit()
            logger.info("Created index %s", INDEX_NAME)

        rows = connection.execute(
            text(
                "SELECT id, technical_details, audit_group_id "
                "FROM analytics_presence_audits "
                "WHERE audit_group_id IS NULL OR audit_group_id = ''"
            )
        ).fetchall()

        updated = 0
        for row in rows:
            row_id = row[0]
            technical_details = row[1]
            group_id = _extract_group_id_from_technical_details(technical_details)
            if not group_id:
                continue
            connection.execute(
                text(
                    "UPDATE analytics_presence_audits "
                    "SET audit_group_id = :group_id "
                    "WHERE id = :row_id"
                ),
                {"group_id": group_id, "row_id": row_id},
            )
            updated += 1

        if updated:
            connection.commit()
        logger.info("Backfilled audit_group_id for %s row(s) from technical_details JSON", updated)

        from services.legacy_audit_group_backfill import run_legacy_audit_group_backfill

        legacy_stats = run_legacy_audit_group_backfill(connection)
        if legacy_stats.get("rows_updated"):
            connection.commit()
        logger.info(
            "Legacy audit group inference: %s group(s), %s row(s) updated",
            legacy_stats.get("clusters", 0),
            legacy_stats.get("rows_updated", 0),
        )


if __name__ == "__main__":
    run_migration()
