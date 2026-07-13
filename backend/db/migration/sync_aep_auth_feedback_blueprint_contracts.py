#!/usr/bin/env python3
"""Re-sync the AEP blueprint rows for the auth + observe-only feedback keys (fix plan F2).

Phase-2 ground truth (docs/aep-interaction-call-log/, 2026-07-12) showed that
``web.webinteraction.formStart`` never occurs in the wild — real auth tracking arrives as
``web.webinteraction.linkClicks`` on the submit/toggle click — and that the 4 observe-only
feedback probes never click, so their click-shaped AEP contract can only false-FAIL.
The catalog (core/contract/blueprint/catalog.py) now encodes both facts, but
``seed_default_tracking_blueprints`` is insert-if-missing, so existing databases keep the
old rows forever. This migration:

1. deletes the (key, 'aep_websdk') blueprint rows for the 6 Authentication Interactions keys
   and the 4 observe-only Feedback Interactions keys, then
2. re-seeds from the catalog — the auth keys come back click-shaped; the feedback keys stay
   absent so the prescriptive probe falls back to the legacy observed-tracking verdict.

Idempotent by construction (delete + reseed always converges on the catalog state).
Launch/GTM rows are never touched. Restart the backend afterwards (no autoreload).

Run from the backend directory:

    python db/migration/sync_aep_auth_feedback_blueprint_contracts.py --yes
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import select  # noqa: E402

from database import DatabaseSessionManager  # noqa: E402
from core.contract.blueprint.registry import invalidate_tracking_blueprint_cache  # noqa: E402
from models import TrackingBlueprintDB  # noqa: E402
from db.query.tracking_blueprint_queries import seed_default_tracking_blueprints  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PLATFORM = "aep_websdk"
RESYNC_KEYS = (
    # Authentication Interactions — contract becomes linkClicks-on-click
    "login",
    "signup",
    "password_toggle",
    "otp_verification",
    "forgot_password",
    "social_login",
    # Feedback Interactions (observe-only) — AEP row is removed on purpose
    "loading_indicators",
    "progress_bars",
    "success_messages",
    "error_messages",
)


def run(session) -> None:
    rows = session.exec(
        select(TrackingBlueprintDB).where(
            TrackingBlueprintDB.platform == PLATFORM,
            TrackingBlueprintDB.interaction_filter_key.in_(RESYNC_KEYS),  # type: ignore[attr-defined]
        )
    ).all()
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
            TrackingBlueprintDB.interaction_filter_key.in_(RESYNC_KEYS),  # type: ignore[attr-defined]
        )
    ).all()
    by_key = {row.interaction_filter_key: row.datalayer_event_name for row in remaining}
    for key in RESYNC_KEYS[:6]:
        assert by_key.get(key) == "web.webinteraction.linkClicks", (key, by_key.get(key))
    for key in RESYNC_KEYS[6:]:
        assert key not in by_key, f"{key} unexpectedly re-seeded with an AEP row"
    logger.info("post-migration state verified: 6 click-shaped auth rows, 0 observe-only feedback rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="apply the migration")
    args = parser.parse_args()
    if not args.yes:
        parser.error("pass --yes to apply (this migration writes to the database)")
    with DatabaseSessionManager() as session:
        run(session)


if __name__ == "__main__":
    main()
