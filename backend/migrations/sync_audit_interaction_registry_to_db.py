#!/usr/bin/env python3
"""Upsert audit_interaction_registry.json into audit interaction filter tables."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from database import create_db_and_tables
from services.audit_interaction_filter_defaults import (
    default_audit_interaction_filter_mapping_rows,
    default_filter_keys,
)
from services.audit_interaction_filter_service import sync_registry_audit_interaction_filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync audit_interaction_registry.json into the database."
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    seed_keys = default_filter_keys()
    seed_mappings = default_audit_interaction_filter_mapping_rows()

    logger.info(
        "Registry payload: %s filter keys, %s mappings",
        len(seed_keys),
        len(seed_mappings),
    )

    if not args.yes:
        answer = input("Upsert these rows into the database? Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    create_db_and_tables()
    stats = sync_registry_audit_interaction_filters()
    logger.info("Sync complete: %s", stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
