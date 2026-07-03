#!/usr/bin/env python3
"""Upsert the 9 unfinished subtype rows (5 scroll + 4 hover) into the database.

This migration closes the auto-heal gap documented in
docs/Interaction-Auto-Heal-Subtype-Gap-Fix.md.

It is idempotent: each call only inserts rows that are missing. Re-running the
script is safe.

Run from the backend directory:

    python migrations/sync_subtype_gap_fix_seed.py --yes

It writes two kinds of rows:

1. ``audit_interaction_filter_mappings`` — 9 ``filter_key_to_issue_type``
   rows (5 scroll -> ``Scroll depth``, 4 hover -> ``Hover``). These flip
   ``heal_supported`` to true on Launch/GTM in the capabilities API.
2. ``heal_interaction_mappings`` — 5 ``scenario_issue_type`` rows for the
   scroll subtype tracking scenarios (``*_scroll_tracking`` -> ``Scroll depth``).
   The 4 hover subtype scenario rows were already present.
"""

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
)
from services.audit_interaction_filter_service import (
    bootstrap_audit_interaction_filters,
    invalidate_audit_interaction_filters_cache,
    sync_registry_audit_interaction_filters,
)
from services.heal_interaction_config_service import (
    bootstrap_heal_interaction_mappings,
    invalidate_heal_interaction_mappings_cache,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


SCROLL_SUBTYPE_KEYS = (
    "horizontal_scroll",
    "infinite_scroll",
    "sticky_scroll",
    "scroll_reveal_animation",
    "parallax_scroll",
)
HOVER_SUBTYPE_KEYS = (
    "hover_animation",
    "hover_tooltip",
    "hover_dropdown",
    "hover_zoom",
)
SUBTYPE_KEYS = SCROLL_SUBTYPE_KEYS + HOVER_SUBTYPE_KEYS

SCROLL_SUBTYPE_SCENARIOS = (
    "horizontal_scroll_tracking",
    "infinite_scroll_tracking",
    "sticky_scroll_tracking",
    "scroll_reveal_animation_tracking",
    "parallax_scroll_tracking",
)
HOVER_SUBTYPE_SCENARIOS = (
    "hover_animation_tracking",
    "hover_tooltip_tracking",
    "hover_dropdown_tracking",
    "hover_zoom_tracking",
)
SUBTYPE_SCENARIOS = SCROLL_SUBTYPE_SCENARIOS + HOVER_SUBTYPE_SCENARIOS


def _registry_summary() -> dict:
    clear_interaction_registry_cache()
    fk_rows = [
        row
        for row in default_audit_interaction_filter_mapping_rows()
        if row.get("mapping_kind") == "filter_key_to_issue_type"
        and row.get("source_key") in SUBTYPE_KEYS
    ]
    return {
        "filter_key_to_issue_type_subtype_rows": len(fk_rows),
        "filter_key_to_issue_type_total": len(
            [
                r
                for r in default_audit_interaction_filter_mapping_rows()
                if r.get("mapping_kind") == "filter_key_to_issue_type"
            ]
        ),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Sync the 9 unfinished subtype rows (5 scroll + 4 hover) "
            "into audit_interaction_filter_mappings and "
            "heal_interaction_mappings."
        )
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
    summary = _registry_summary()
    logger.info(
        "Subtype gap-fix payload: %s filter_key_to_issue_type subtype rows "
        "(of %s total rows in registry JSON).",
        summary["filter_key_to_issue_type_subtype_rows"],
        summary["filter_key_to_issue_type_total"],
    )
    logger.info(
        "Subtype keys: %s",
        ", ".join(SUBTYPE_KEYS),
    )
    logger.info(
        "Subtype scenarios: %s",
        ", ".join(SUBTYPE_SCENARIOS),
    )

    if not args.yes:
        answer = input(
            "Upsert the 9 unfinished subtype rows into the database? "
            "Type 'yes' to continue: "
        ).strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    create_db_and_tables()

    invalidate_audit_interaction_filters_cache()
    invalidate_heal_interaction_mappings_cache()

    # filter_key_to_issue_type rows + scenario_filter_key rows from the registry
    sync_stats = sync_registry_audit_interaction_filters()
    logger.info("Sync registry stats: %s", sync_stats)

    # Idempotent: this only inserts heal rows that are missing
    heal_inserted = bootstrap_heal_interaction_mappings()
    logger.info(
        "Heal mappings bootstrap inserted %s new rows (includes the 5 new "
        "scroll subtype scenario_issue_type rows).",
        heal_inserted,
    )

    invalidate_audit_interaction_filters_cache()
    invalidate_heal_interaction_mappings_cache()
    bootstrap_audit_interaction_filters()

    logger.info(
        "Done. After this migration the capabilities API should report "
        "heal_supported=true for all 9 keys on Launch and GTM, with total "
        "heal_supported_interaction_keys = 71."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())