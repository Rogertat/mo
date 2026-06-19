#!/usr/bin/env python3
"""Upsert page_load interaction filter key and refresh filter cache."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from services.audit_interaction_filter_service import bootstrap_audit_interaction_filters

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> int:
    logger.info("Upserting page_load interaction filter key (if missing)")
    inserted = bootstrap_audit_interaction_filters()
    logger.info("Bootstrap complete (%s new rows)", inserted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
