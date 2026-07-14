#!/usr/bin/env python3
"""Allow CANCELLED in quick_scan_sessions.status check constraint."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text
from sqlmodel import create_engine

from db.engine import create_connection_string

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Keep in sync with status_manager._ALLOWED_STATUSES / product API.
_STATUS_CHECK = (
    "status IN ('RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED')"
)


def allow_quick_scan_cancelled_status() -> None:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        dialect = connection.dialect.name
        if dialect == "sqlite":
            logger.info("SQLite: no named CHECK rewrite required for cancel status")
            return

        # MySQL 8+: drop named check if present, then add inclusive constraint.
        try:
            connection.execute(text("ALTER TABLE quick_scan_sessions DROP CHECK chk_qss_status"))
            connection.commit()
            logger.info("Dropped chk_qss_status")
        except Exception as exc:
            connection.rollback()
            logger.info("Drop chk_qss_status skipped: %s", exc)

        try:
            connection.execute(
                text(
                    "ALTER TABLE quick_scan_sessions "
                    f"ADD CONSTRAINT chk_qss_status CHECK ({_STATUS_CHECK})"
                )
            )
            connection.commit()
            logger.info("Added chk_qss_status including CANCELLED")
        except Exception as exc:
            connection.rollback()
            # Constraint may already include CANCELLED
            logger.info("Add chk_qss_status skipped: %s", exc)


if __name__ == "__main__":
    allow_quick_scan_cancelled_status()
