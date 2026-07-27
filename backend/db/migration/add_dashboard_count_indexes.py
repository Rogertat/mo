#!/usr/bin/env python3
"""
Migration: add indexes used by dashboard aggregate endpoints and project listing.

Uses SQLAlchemy Index + Inspector (no raw SQL strings).
Indexes are defined on the ORM models via __table_args__.
"""

from __future__ import annotations

import logging
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import Index, inspect

from database import create_connection_string, create_engine
from models import AutotagConfigureDB, ProjectCompleteDetailsDB, ProjectDB

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Named composite indexes we own (created via ORM Index metadata).
DASHBOARD_INDEX_NAMES = frozenset(
    {
        "idx_projects_active_owner",
        "idx_projects_active_xdr",
        "idx_projects_active_xdr_tagxpert",
        "idx_projects_active_validate",
        "idx_projects_active_created",
        "idx_autotag_configure_status_project",
        "idx_project_complete_details_active_project",
    }
)


def _orm_indexes() -> list[Index]:
    indexes: list[Index] = []
    for model in (ProjectDB, AutotagConfigureDB, ProjectCompleteDetailsDB):
        for index in model.__table__.indexes:
            if index.name in DASHBOARD_INDEX_NAMES:
                indexes.append(index)
    return indexes


def run_migration() -> None:
    engine = create_engine(create_connection_string())
    with engine.begin() as connection:
        inspector = inspect(connection)
        for index in _orm_indexes():
            table_name = index.table.name
            existing = {
                idx.get("name") for idx in inspector.get_indexes(table_name)
            }
            if index.name in existing:
                logger.info(
                    "Index '%s' already exists on %s, skipping",
                    index.name,
                    table_name,
                )
                continue
            index.create(bind=connection)
            logger.info("Added index %s on %s", index.name, table_name)
            # Refresh inspector cache after DDL
            inspector = inspect(connection)


if __name__ == "__main__":
    run_migration()
