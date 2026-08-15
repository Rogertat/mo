#!/usr/bin/env python3
"""
Migration: add composite index to speed latest-audit lookup per project.

Why:
- Dashboard fetches audits by project ordered by created_date DESC.
- On larger datasets MySQL can throw:
  OperationalError(1038): Out of sort memory
"""

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import create_connection_string, create_engine
from sqlmodel import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_migration() -> None:
    try:
        engine = create_engine(create_connection_string())
        with engine.connect() as conn:
            result = conn.execute(
                text(
                    """
                    SELECT COUNT(*) as count
                    FROM information_schema.statistics
                    WHERE table_schema = DATABASE()
                      AND table_name = 'analytics_presence_audits'
                      AND index_name = 'idx_apa_project_created'
                    """
                )
            )
            exists = (result.fetchone()[0] or 0) > 0
            if exists:
                logger.info("Index 'idx_apa_project_created' already exists, skipping")
                return

            conn.execute(
                text(
                    """
                    CREATE INDEX idx_apa_project_created
                    ON analytics_presence_audits (project_id, created_date)
                    """
                )
            )
            conn.commit()
            logger.info("✅ Added index idx_apa_project_created on analytics_presence_audits(project_id, created_date)")
    except Exception as e:
        logger.error("❌ Failed to add idx_apa_project_created: %s", e)
        raise


if __name__ == "__main__":
    run_migration()

