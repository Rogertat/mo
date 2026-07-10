#!/usr/bin/env python3
"""Create heal_interaction_mappings table (also created by SQLModel metadata on startup)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from database import create_db_and_tables
from services.heal_interaction_config_service import bootstrap_heal_interaction_mappings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> int:
    logger.info("Creating heal_interaction_mappings table and seeding defaults")
    create_db_and_tables()
    inserted = bootstrap_heal_interaction_mappings()
    logger.info("Seed complete (%s rows inserted)", inserted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
