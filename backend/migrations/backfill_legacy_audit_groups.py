#!/usr/bin/env python3
"""Assign audit_group_id to legacy multi-platform audits that lack one."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import create_engine

from database import create_connection_string
from services.legacy_audit_group_backfill import (
    DEFAULT_LEGACY_GROUP_WINDOW_SECONDS,
    run_legacy_audit_group_backfill,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_backfill(
    *,
    window_seconds: int = DEFAULT_LEGACY_GROUP_WINDOW_SECONDS,
    dry_run: bool = False,
) -> dict[str, int]:
    engine = create_engine(create_connection_string())
    with engine.connect() as connection:
        stats = run_legacy_audit_group_backfill(
            connection,
            window_seconds=window_seconds,
            dry_run=dry_run,
        )
        if dry_run:
            logger.info(
                "Dry run: would create %s group(s) covering %s row(s)",
                stats["clusters"],
                stats["rows_updated"],
            )
            return stats

        if stats["rows_updated"]:
            connection.commit()

        logger.info(
            "Legacy audit group backfill complete: %s group(s), %s row(s) updated",
            stats["clusters"],
            stats["rows_updated"],
        )
        return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Backfill legacy multi-platform audit_group_id values")
    parser.add_argument(
        "--window-seconds",
        type=int,
        default=DEFAULT_LEGACY_GROUP_WINDOW_SECONDS,
        help="Max seconds between platform runs to treat as one multi-platform audit",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log clusters without writing to the database",
    )
    args = parser.parse_args()
    run_backfill(window_seconds=args.window_seconds, dry_run=args.dry_run)
