#!/usr/bin/env python3
"""
Migration: Add JSON 'data' column to audit_session_logs for richer audit logging.
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import create_connection_string, create_engine
from sqlmodel import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_migration():
    """Add data column if missing."""
    try:
        engine = create_engine(create_connection_string())

        with engine.connect() as conn:
            # Check whether column exists
            result = conn.execute(
                text(
                    """
                    SELECT COUNT(*) as count
                    FROM information_schema.columns
                    WHERE table_schema = DATABASE()
                      AND table_name = 'audit_session_logs'
                      AND column_name = 'data'
                    """
                )
            )

            col_exists = (result.fetchone()[0] or 0) > 0
            if col_exists:
                logger.info("Column 'audit_session_logs.data' already exists, skipping")
                return

            # Add JSON column (MySQL 5.7+ supports JSON; if not, fallback to LONGTEXT)
            try:
                conn.execute(text("ALTER TABLE audit_session_logs ADD COLUMN data JSON NULL"))
            except Exception as e:
                logger.warning("Failed to add JSON column, falling back to LONGTEXT: %s", e)
                conn.execute(text("ALTER TABLE audit_session_logs ADD COLUMN data LONGTEXT NULL"))

            conn.commit()
            logger.info("✅ Added 'data' column to 'audit_session_logs'")

    except Exception as e:
        logger.error("❌ Error adding 'data' column to audit_session_logs: %s", e)
        raise


if __name__ == "__main__":
    run_migration()

