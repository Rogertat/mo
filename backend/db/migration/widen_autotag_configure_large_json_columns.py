#!/usr/bin/env python3
"""
Migration: Widen autotag_configure JSON/text columns for large Auto Heal payloads.

Large heal deploys (20+ rules) exceed MySQL TEXT (~64KB) when completion_details
and auto_tag_schema_details store full deploy manifests.
"""

import logging
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import create_connection_string, create_engine
from sqlmodel import text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Columns that store large JSON blobs during Adobe Auto Heal.
WIDE_COLUMNS = (
    "completion_details",
    "auto_tag_schema_details",
    "implementation_results",
    "implementation_logs",
    "auto_tag_project_details",
    "error_details",
    "adobe_credentials",
    "environment_details",
    "head_tag_scripts",
    "script_data",
)


def run_migration() -> None:
    if os.getenv("USE_SQLITE", "false").lower() == "true":
        logger.info("SQLite mode — column types are already unbounded TEXT, skipping")
        return

    engine = create_engine(create_connection_string())

    with engine.connect() as conn:
        for column_name in WIDE_COLUMNS:
            result = conn.execute(
                text(
                    """
                    SELECT COUNT(*) AS count
                    FROM information_schema.columns
                    WHERE table_schema = DATABASE()
                      AND table_name = 'autotag_configure'
                      AND column_name = :column_name
                    """
                ),
                {"column_name": column_name},
            )
            if (result.fetchone()[0] or 0) == 0:
                logger.info("Column autotag_configure.%s not found, skipping", column_name)
                continue

            conn.execute(
                text(
                    f"ALTER TABLE autotag_configure "
                    f"MODIFY COLUMN `{column_name}` LONGTEXT NULL"
                )
            )
            logger.info("Widened autotag_configure.%s to LONGTEXT", column_name)

        conn.commit()
        logger.info("autotag_configure large JSON column migration completed")


if __name__ == "__main__":
    run_migration()
