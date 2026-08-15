#!/usr/bin/env python3
"""Re-shape the AEP blueprint contracts to the eventTypes the heal recipes actually deploy.

HOW TO RESTORE: every ``--yes`` run first dumps the exact pre-change rows (all columns) to
``backend/db/migration/backups/reshape_aep_blueprint_contracts_pre_<timestamp>.json``.
To roll back, delete the (key, 'aep_websdk') rows this migration created and re-insert the
JSON values by ``interaction_filter_key`` — the file is a list of complete column dicts, so
each entry maps 1:1 onto a ``TrackingBlueprintDB`` row.

The 2026-07-12 closure batch proved live (dropdown run: rule firing, audit still failing) that
the comparator matches eventType by STRICT equality, so every contract whose eventType no
deployable rule produces is structurally unclosable. This migration converges the dev DB on the
re-shaped catalog (core/contract/blueprint/{defaults,catalog}.py, same 2026-07-12 change):

  RESHAPED (delete + reseed from catalog) — aep_websdk rows ONLY:
    hover + 4 hover subtypes      linkClicks            -> web.webinteraction.hover
    form                          formStart (fiction)   -> web.webinteraction.formSubmit
    search                        'search' + siteSearch.term -> web.webinteraction.internalSearch + name
    text_input, checkbox_selection, radio_button_selection, date_picker, otp_input
                                  formStart (fiction)   -> web.webinteraction.fieldChange
    file_upload                   formStart (fiction)   -> web.webinteraction.fileUpload
    fullscreen_overlay            linkClicks            -> web.overlay.impression   [review extra]

  DELETE-ONLY (re-applying fix F2 — the catalog carries no AEP row for these on purpose, so the
  prescriptive probe falls back to the legacy observed-tracking verdict):
    loading_indicators, progress_bars, success_messages, error_messages

Launch and GTM rows are NEVER touched (delete filter: platform == 'aep_websdk';
seed_default_tracking_blueprints is insert-if-missing, so existing Launch/GTM rows are not
rewritten either).

KNOWN SHARED-DB CAVEAT (flag for Suhail, found 2026-07-12): any backend still running the OLD
catalog re-inserts deleted/reshaped-away rows via its insert-if-missing startup seeding — this
already resurrected F2's feedback-row deletions once. The migration is idempotent (re-run it to
re-converge), but the fix is only permanent once every backend sharing this database carries the
re-shaped catalog.

Run from the backend directory:

    python db/migration/reshape_aep_blueprint_contracts.py --dry-run   # row-by-row diff, no writes
    python db/migration/reshape_aep_blueprint_contracts.py --yes      # apply

Restart the backend afterwards (no autoreload).
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

backend_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import select  # noqa: E402

from database import DatabaseSessionManager  # noqa: E402
from core.contract.blueprint.catalog import extended_tracking_blueprint_rows  # noqa: E402
from core.contract.blueprint.defaults import _aep_tracking_blueprint_rows  # noqa: E402
from core.contract.blueprint.registry import invalidate_tracking_blueprint_cache  # noqa: E402
from models import TrackingBlueprintDB  # noqa: E402
from db.query.tracking_blueprint_queries import seed_default_tracking_blueprints  # noqa: E402


WEB_WEBINTERACTION_HOVER = "web.webinteraction.hover"
WEB_WEBINTERACTION_FIELDCHANGE = "web.webinteraction.fieldChange"

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

PLATFORM = "aep_websdk"

# key -> eventType the re-shaped catalog must produce (None = row must be ABSENT after the run)
EXPECTED: Dict[str, Optional[str]] = {
    "hover": WEB_WEBINTERACTION_HOVER,
    "hover_animation": WEB_WEBINTERACTION_HOVER,
    "hover_tooltip": WEB_WEBINTERACTION_HOVER,
    "hover_dropdown": WEB_WEBINTERACTION_HOVER,
    "hover_zoom": WEB_WEBINTERACTION_HOVER,
    "form": "web.webinteraction.formSubmit",
    "search": "web.webinteraction.internalSearch",
    "text_input": WEB_WEBINTERACTION_FIELDCHANGE,
    "checkbox_selection": WEB_WEBINTERACTION_FIELDCHANGE,
    "radio_button_selection": WEB_WEBINTERACTION_FIELDCHANGE,
    "date_picker": WEB_WEBINTERACTION_FIELDCHANGE,
    "otp_input": WEB_WEBINTERACTION_FIELDCHANGE,
    "file_upload": "web.webinteraction.fileUpload",
    "fullscreen_overlay": "web.overlay.impression",
    # F2 re-apply: observe-only feedback keys carry no AEP contract row
    "loading_indicators": None,
    "progress_bars": None,
    "success_messages": None,
    "error_messages": None,
}


def _catalog_aep_rows() -> Dict[str, Dict[str, Any]]:
    rows = list(_aep_tracking_blueprint_rows()) + [
        r for r in extended_tracking_blueprint_rows() if r.get("platform") == PLATFORM
    ]
    return {r["interaction_filter_key"]: r for r in rows if r.get("platform") == PLATFORM}


def _describe_db(row: Optional[TrackingBlueprintDB]) -> str:
    if row is None:
        return "(absent)"
    return (
        f"event={row.datalayer_event_name!r} root={row.datalayer_root!r} "
        f"required={row.required_fields!r} trigger={row.event_trigger_type!r}"
    )


def _describe_catalog(row: Optional[Dict[str, Any]]) -> str:
    if row is None:
        return "(row deleted — no AEP contract; observed-tracking verdict)"
    return (
        f"event={row['datalayer_event_name']!r} root={row['datalayer_root']!r} "
        f"required={row['required_fields']!r} trigger={row['event_trigger_type']!r}"
    )


def diff(session) -> int:
    """Print the row-by-row old -> new diff. Returns the number of rows that would change."""
    catalog = _catalog_aep_rows()
    changes = 0
    logger.info("=== reshape_aep_blueprint_contracts — row-by-row diff (aep_websdk only) ===\n")
    for key, expected_event in EXPECTED.items():
        db_row = session.exec(
            select(TrackingBlueprintDB).where(
                TrackingBlueprintDB.platform == PLATFORM,
                TrackingBlueprintDB.interaction_filter_key == key,
            )
        ).first()
        new_row = catalog.get(key)
        # sanity: the in-code catalog must already agree with this migration's intent
        if expected_event is None:
            assert new_row is None, f"catalog unexpectedly still has an AEP row for {key}"
        else:
            assert new_row is not None and new_row["datalayer_event_name"] == expected_event, (
                key,
                (new_row or {}).get("datalayer_event_name"),
                expected_event,
            )
        old = _describe_db(db_row)
        new = _describe_catalog(new_row)
        changed = old != new
        changes += int(changed)
        marker = "CHANGE " if changed else "ok     "
        extra = "   [review extra]" if key == "fullscreen_overlay" else ""
        logger.info("%s %-24s OLD %s", marker, key, old)
        logger.info("%s %-24s NEW %s%s\n", "       ", "", new, extra)
    logger.info("%d of %d keys would change.", changes, len(EXPECTED))
    return changes


def _backup_rows(rows) -> Path:
    """Dump the exact pre-change rows (all columns) for restore — see the docstring."""
    from datetime import datetime

    backups_dir = Path(__file__).parent / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = backups_dir / f"reshape_aep_blueprint_contracts_pre_{stamp}.json"
    payload = [row.model_dump() for row in rows]
    path.write_text(
        __import__("json").dumps(payload, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    logger.info("backed up %d pre-change rows -> %s", len(payload), path)
    return path


def _non_aep_row_count(session) -> int:
    """Launch/GTM rows for the same keys — must be identical before and after."""
    rows = session.exec(
        select(TrackingBlueprintDB).where(
            TrackingBlueprintDB.platform != PLATFORM,  # type: ignore[arg-type]
            TrackingBlueprintDB.interaction_filter_key.in_(tuple(EXPECTED)),  # type: ignore[attr-defined]
        )
    ).all()
    return len(rows)


def run(session) -> None:
    rows = session.exec(
        select(TrackingBlueprintDB).where(
            TrackingBlueprintDB.platform == PLATFORM,
            TrackingBlueprintDB.interaction_filter_key.in_(tuple(EXPECTED)),  # type: ignore[attr-defined]
        )
    ).all()
    backup_path = _backup_rows(rows)
    non_aep_before = _non_aep_row_count(session)
    for row in rows:
        logger.info(
            "deleting stale AEP blueprint row: %s (event=%s)",
            row.interaction_filter_key,
            row.datalayer_event_name,
        )
        session.delete(row)
    session.commit()

    inserted = seed_default_tracking_blueprints(session)
    logger.info("deleted %d stale rows, re-seeded %d rows from catalog", len(rows), inserted)

    invalidate_tracking_blueprint_cache()

    remaining = session.exec(
        select(TrackingBlueprintDB).where(
            TrackingBlueprintDB.platform == PLATFORM,
            TrackingBlueprintDB.interaction_filter_key.in_(tuple(EXPECTED)),  # type: ignore[attr-defined]
        )
    ).all()
    by_key = {row.interaction_filter_key: row.datalayer_event_name for row in remaining}
    for key, expected_event in EXPECTED.items():
        if expected_event is None:
            assert key not in by_key, f"{key} unexpectedly re-seeded with an AEP row"
            logger.info("verified %-24s -> row absent (observed-tracking verdict)", key)
        else:
            assert by_key.get(key) == expected_event, (key, by_key.get(key), expected_event)
            logger.info("verified %-24s -> %s", key, expected_event)
    non_aep_after = _non_aep_row_count(session)
    assert non_aep_after == non_aep_before, (
        f"Launch/GTM row count changed: {non_aep_before} -> {non_aep_after}"
    )
    logger.info(
        "post-migration state verified: all %d keys converged on the catalog; "
        "Launch/GTM rows for these keys untouched (%d before and after); backup at %s",
        len(EXPECTED), non_aep_after, backup_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="print the row diff, write nothing")
    group.add_argument("--yes", action="store_true", help="apply the migration")
    args = parser.parse_args()
    with DatabaseSessionManager() as session:
        if args.dry_run:
            diff(session)
            logger.info("\nDRY RUN — nothing was written.")
        else:
            diff(session)
            run(session)


if __name__ == "__main__":
    main()
