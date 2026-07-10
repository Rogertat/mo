"""Load and persist tracking blueprint registry from the database."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List

from sqlmodel import Session, select

from models import TrackingBlueprintDB
from services.tracking_blueprint_defaults import default_tracking_blueprint_rows
from services.tracking_blueprint_models import TrackingBlueprintRegistry


def load_tracking_blueprint_registry(session: Session) -> TrackingBlueprintRegistry:
    rows = session.exec(
        select(TrackingBlueprintDB).order_by(
            TrackingBlueprintDB.platform,
            TrackingBlueprintDB.sort_order,
            TrackingBlueprintDB.interaction_filter_key,
        )
    ).all()
    return TrackingBlueprintRegistry.from_rows(rows)


def count_tracking_blueprints(session: Session) -> int:
    return len(session.exec(select(TrackingBlueprintDB)).all())


def seed_default_tracking_blueprints(session: Session) -> int:
    """Insert default blueprint rows when missing (idempotent upsert by key+platform)."""
    inserted = 0
    now = datetime.now(timezone.utc)
    existing = {
        (row.interaction_filter_key, row.platform)
        for row in session.exec(select(TrackingBlueprintDB)).all()
    }

    for row in default_tracking_blueprint_rows():
        key = (row["interaction_filter_key"], row["platform"])
        if key in existing:
            continue
        session.add(
            TrackingBlueprintDB(
                interaction_filter_key=row["interaction_filter_key"],
                platform=row["platform"],
                label=row["label"],
                coarse_interaction=row["coarse_interaction"],
                datalayer_event_name=row["datalayer_event_name"],
                datalayer_root=row["datalayer_root"],
                event_trigger_type=row["event_trigger_type"],
                beacon_type=row.get("beacon_type"),
                required_fields=list(row.get("required_fields") or []),
                optional_fields=list(row.get("optional_fields") or []),
                field_bindings=dict(row.get("field_bindings") or {}),
                dimension_mappings=list(row.get("dimension_mappings") or []),
                scenario_id=row.get("scenario_id"),
                issue_types=list(row.get("issue_types") or []),
                is_active=bool(row.get("is_active", True)),
                sort_order=int(row.get("sort_order") or 0),
                updated_at=now,
            )
        )
        inserted += 1

    if inserted:
        session.commit()
    return inserted


def replace_tracking_blueprint_registry(
    session: Session,
    registry: TrackingBlueprintRegistry,
) -> TrackingBlueprintRegistry:
    """Replace all blueprint rows with the provided configuration."""
    existing = session.exec(select(TrackingBlueprintDB)).all()
    for row in existing:
        session.delete(row)
    session.commit()

    now = datetime.now(timezone.utc)
    for index, blueprint in enumerate(registry.blueprints):
        fields = blueprint.to_db_fields()
        session.add(
            TrackingBlueprintDB(
                **fields,
                sort_order=index,
                updated_at=now,
            )
        )
    session.commit()
    return load_tracking_blueprint_registry(session)


def list_tracking_blueprint_rows(session: Session) -> List[TrackingBlueprintDB]:
    return list(
        session.exec(
            select(TrackingBlueprintDB).order_by(
                TrackingBlueprintDB.platform,
                TrackingBlueprintDB.sort_order,
                TrackingBlueprintDB.interaction_filter_key,
            )
        ).all()
    )
