#!/usr/bin/env python3
"""Create audit interaction filter tables and seed defaults."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from database import create_db_and_tables
from services.audit_interaction_filter_service import bootstrap_audit_interaction_filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> int:
    logger.info("Creating audit interaction filter tables and seeding defaults")
    create_db_and_tables()
    inserted = bootstrap_audit_interaction_filters()
    logger.info("Seed complete (%s rows inserted)", inserted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
