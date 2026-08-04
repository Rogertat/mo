"""Idempotent column ensure for interaction_management_entries domain/tier fields."""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

TABLE = "interaction_management_entries"

_COLUMNS = (
    ("domain_key", "VARCHAR(64)", "VARCHAR(64) NULL"),
    ("tier_key", "VARCHAR(32)", "VARCHAR(32) NULL"),
)


def ensure_interaction_management_entry_columns(engine) -> None:
    """Add domain_key / tier_key if the table already existed without them."""
    with engine.connect() as connection:
        inspector = inspect(connection)
        if TABLE not in inspector.get_table_names():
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
