#!/usr/bin/env python3
"""Upsert Batch 2 interaction probe registry rows (categories 9-12) into the database."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from database import create_db_and_tables
from services.audit_interaction_filter_defaults import (
    clear_interaction_registry_cache,
    default_audit_interaction_filter_mapping_rows,
    default_filter_keys,
)
from services.audit_interaction_filter_service import bootstrap_audit_interaction_filters
from services.heal_interaction_config_service import bootstrap_heal_interaction_mappings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_BATCH2_FILTER_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)

_BATCH2_GATES = frozenset(
    {
        "hero_media_probe",
        "feedback_probe",
        "auth_probe",
        "gesture_probe",
    }
)


def _batch2_registry_summary() -> dict:
    clear_interaction_registry_cache()
    keys = [
        row
        for row in default_filter_keys()
        if str(row.get("key") or "") in _BATCH2_FILTER_KEYS
    ]
    mappings = [
        row
        for row in default_audit_interaction_filter_mapping_rows()
        if str(row.get("source_key") or "").endswith("_tracking")
        and str(row.get("target_key") or "") in _BATCH2_FILTER_KEYS
    ]
    return {
        "filter_keys": len(keys),
        "mappings": len(mappings),
        "gates": sorted(_BATCH2_GATES),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Sync audit_interaction_registry.json Batch 2 rows "
            "(categories 9-12) into audit interaction filter tables."
        )
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt.",
    )
    parser.add_argument(
        "--heal",
        action="store_true",
        help="Also bootstrap missing heal_interaction_mappings rows.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    summary = _batch2_registry_summary()
    logger.info(
        "Batch 2 registry payload: %s filter keys, %s scenario mappings, gates=%s",
        summary["filter_keys"],
        summary["mappings"],
        ", ".join(summary["gates"]),
    )

    if not args.yes:
        answer = input("Upsert Batch 2 rows into the database? Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    create_db_and_tables()
    filter_inserted = bootstrap_audit_interaction_filters()
    logger.info("Audit interaction filter bootstrap complete (%s new rows)", filter_inserted)

    if args.heal:
        heal_inserted = bootstrap_heal_interaction_mappings()
        logger.info("Heal mapping bootstrap complete (%s new rows)", heal_inserted)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
