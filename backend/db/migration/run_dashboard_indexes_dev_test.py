#!/usr/bin/env python3
"""Apply add_dashboard_count_indexes to hardcoded DEST then TEST DBs."""
from __future__ import annotations

import logging
import os
import sys
from urllib.parse import quote_plus

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sqlalchemy import Index, create_engine, inspect

from models import AutotagConfigureDB, ProjectCompleteDetailsDB, ProjectDB

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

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

TARGETS = [
    {
        "label": "DEV",
        "host": "10.100.21.222",
        "port": 3306,
        "user": "karthickvel",
        "password": "Kar#do@2506",
        "database": "acc_xdr",
    },
    {
        "label": "TEST",
        "host": "10.100.21.234",
        "port": 3306,
        "user": "jothi",
        "password": "Xera$531",
        "database": "acc_xdr",
    },
]


def _orm_indexes() -> list[Index]:
    indexes: list[Index] = []
    for model in (ProjectDB, AutotagConfigureDB, ProjectCompleteDetailsDB):
        for index in model.__table__.indexes:
            if index.name in DASHBOARD_INDEX_NAMES:
                indexes.append(index)
    return indexes


def _url(cfg: dict) -> str:
    return (
        f"mysql+pymysql://{quote_plus(cfg['user'])}:{quote_plus(cfg['password'])}"
        f"@{cfg['host']}:{cfg['port']}/{cfg['database']}"
    )


def migrate_one(cfg: dict) -> None:
    label = cfg["label"]
    logger.info("=== %s (%s@%s/%s) ===", label, cfg["user"], cfg["host"], cfg["database"])
    engine = create_engine(_url(cfg), pool_pre_ping=True)
    with engine.begin() as connection:
        inspector = inspect(connection)
        for index in _orm_indexes():
            table_name = index.table.name
            existing = {idx.get("name") for idx in inspector.get_indexes(table_name)}
            if index.name in existing:
                logger.info("  skip %s on %s (exists)", index.name, table_name)
                continue
            index.create(bind=connection)
            logger.info("  added %s on %s", index.name, table_name)
            inspector = inspect(connection)
    logger.info("=== %s done ===", label)


def main() -> int:
    for cfg in TARGETS:
        migrate_one(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
