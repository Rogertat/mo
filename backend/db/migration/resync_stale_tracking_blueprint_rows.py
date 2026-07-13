#!/usr/bin/env python3
"""Re-sync tracking-blueprint DB rows whose content has drifted from the code seed.

Why this exists
---------------
``seed_default_tracking_blueprints`` is insert-if-missing: it creates rows that do not exist yet
and never touches rows that do. So when a blueprint's *content* changes in the code seed — a new
``datalayer_event_name``, different required fields — existing databases keep the OLD row forever,
and ``generate_contract`` (which reads the DB, not the seed) keeps producing the stale contract.

Found live 2026-07-12: the dev DB held ``click_phone`` / ``adobe_launch`` with
``datalayer_event_name = "clickInteraction"`` while the code seed says ``internalcampaignClick``.
Every prescriptive audit on that database was therefore validating "Click to phone" against a
contract the codebase had already replaced (and the e2e test that asserts the seed value failed).

What it does
------------
Compares every ``(interaction_filter_key, platform)`` row in the DB against the code seed and
UPDATES the fields that differ (event name, root, trigger type, beacon type, required/optional
fields, field bindings, dimension mappings, scenario id, issue types, label, coarse interaction).
Rows the seed does not define are left ALONE — this only realigns drift, it never deletes.
Idempotent: a second run reports zero changes.

Run from the backend directory:

    python db/migration/resync_stale_tracking_blueprint_rows.py --dry-run   # report only
    python db/migration/resync_stale_tracking_blueprint_rows.py --yes       # apply
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

backend_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import select  # noqa: E402

from core.contract.blueprint.defaults import default_tracking_blueprint_rows  # noqa: E402
from core.contract.blueprint.registry import invalidate_tracking_blueprint_cache  # noqa: E402
from database import DatabaseSessionManager  # noqa: E402
from models import TrackingBlueprintDB  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Columns the seed owns. ``is_active`` and ``sort_order`` are deliberately excluded: an operator
# may have deactivated or reordered a row through the blueprint API, and that is a real decision.
_SYNCED_SCALAR_FIELDS = (
    "label",
    "coarse_interaction",
    "datalayer_event_name",
    "datalayer_root",
    "event_trigger_type",
    "beacon_type",
    "scenario_id",
)
_SYNCED_COLLECTION_FIELDS = (
    "required_fields",
    "optional_fields",
    "field_bindings",
    "dimension_mappings",
    "issue_types",
)


def _diff_row(db_row: TrackingBlueprintDB, seed: Dict[str, Any]) -> List[Tuple[str, Any, Any]]:
    """Fields where the DB row disagrees with the code seed."""
    changes: List[Tuple[str, Any, Any]] = []
    for field in _SYNCED_SCALAR_FIELDS:
        current = getattr(db_row, field, None)
        expected = seed.get(field)
        if (current or None) != (expected or None):
            changes.append((field, current, expected))
    for field in _SYNCED_COLLECTION_FIELDS:
        current = getattr(db_row, field, None)
        expected = seed.get(field)
        current_norm = current if current else ([] if isinstance(expected, list) else {})
        expected_norm = expected if expected else ([] if isinstance(expected, list) else {})
        if current_norm != expected_norm:
            changes.append((field, current_norm, expected_norm))
    return changes


def run(session, *, apply_changes: bool) -> int:
    seed_by_key = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    now = datetime.now(timezone.utc)
    drifted = 0

    for db_row in session.exec(select(TrackingBlueprintDB)).all():
        seed = seed_by_key.get((db_row.interaction_filter_key, db_row.platform))
        if not seed:
            continue  # not seed-owned (e.g. the retired `cta` rows) — leave it alone
        changes = _diff_row(db_row, seed)
        if not changes:
            continue
        drifted += 1
        for field, current, expected in changes:
            logger.info(
                "%s/%s.%s: %r -> %r",
                db_row.interaction_filter_key,
                db_row.platform,
                field,
                current,
                expected,
            )
        if apply_changes:
            for field, _current, expected in changes:
                setattr(db_row, field, expected)
            db_row.updated_at = now
            session.add(db_row)

    if apply_changes and drifted:
        session.commit()
        invalidate_tracking_blueprint_cache()

    verb = "re-synced" if apply_changes else "would re-sync"
    logger.info("%s %d drifted blueprint row(s)", verb, drifted)
    return drifted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="apply the updates")
    parser.add_argument("--dry-run", action="store_true", help="report drift without writing")
    args = parser.parse_args()
    if not args.yes and not args.dry_run:
        parser.error("pass --dry-run to report, or --yes to apply")
    with DatabaseSessionManager() as session:
        run(session, apply_changes=bool(args.yes))


if __name__ == "__main__":
    main()
