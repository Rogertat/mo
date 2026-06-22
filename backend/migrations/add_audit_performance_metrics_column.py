#!/usr/bin/env python3
"""Add performance_metrics JSON column to analytics_presence_audits."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import inspect, text
from sqlmodel import create_engine

from database import MYSQL_CONFIG, create_connection_string

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def add_performance_metrics_column() -> None:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        inspector = inspect(connection)
        columns = {col.get("name") for col in inspector.get_columns("analytics_presence_audits")}
        if "performance_metrics" in columns:
            logger.info("Column analytics_presence_audits.performance_metrics already exists")
            return

        dialect = connection.dialect.name
        if dialect == "sqlite":
            connection.execute(
                text("ALTER TABLE analytics_presence_audits ADD COLUMN performance_metrics JSON")
            )
        else:
            connection.execute(
                text(
                    "ALTER TABLE analytics_presence_audits "
                    "ADD COLUMN performance_metrics JSON NULL"
                )
            )
        connection.commit()
        logger.info("Added analytics_presence_audits.performance_metrics")


if __name__ == "__main__":
    add_performance_metrics_column()
