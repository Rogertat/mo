"""Load and persist heal interaction mappings from the database."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlmodel import Session, select

from models import HealInteractionMappingDB
from services.heal_interaction_defaults import default_heal_interaction_mapping_rows
from services.heal_interaction_mappings import HealInteractionMappings


def load_heal_interaction_mappings(session: Session) -> HealInteractionMappings:
    rows = session.exec(
        select(HealInteractionMappingDB).where(HealInteractionMappingDB.is_active == True)  # noqa: E712
    ).all()
    return HealInteractionMappings.from_rows(rows)


def count_heal_interaction_mappings(session: Session) -> int:
    return len(session.exec(select(HealInteractionMappingDB)).all())


def seed_default_heal_interaction_mappings(session: Session) -> int:
    """Insert default mapping rows when table is empty, or upsert missing defaults."""
    inserted = 0
    if count_heal_interaction_mappings(session) == 0:
        for row in default_heal_interaction_mapping_rows():
            session.add(
                HealInteractionMappingDB(
                    mapping_kind=row["mapping_kind"],
                    source_key=row["source_key"],
                    target_key=row.get("target_key"),
                    canonical_trigger=row.get("canonical_trigger"),
                    is_active=bool(row.get("is_active", True)),
                    sort_order=int(row.get("sort_order") or 0),
                )
            )
            inserted += 1
        session.commit()
        return inserted

    existing = {
        (row.mapping_kind, row.source_key, row.target_key, row.canonical_trigger)
        for row in session.exec(select(HealInteractionMappingDB)).all()
    }
    for row in default_heal_interaction_mapping_rows():
        key = (
            row["mapping_kind"],
            row["source_key"],
            row.get("target_key"),
            row.get("canonical_trigger"),
        )
        if key in existing:
            continue
        session.add(
            HealInteractionMappingDB(
                mapping_kind=row["mapping_kind"],
                source_key=row["source_key"],
                target_key=row.get("target_key"),
                canonical_trigger=row.get("canonical_trigger"),
                is_active=bool(row.get("is_active", True)),
                sort_order=int(row.get("sort_order") or 0),
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted


def replace_heal_interaction_mappings(
    session: Session,
    mappings: HealInteractionMappings,
) -> HealInteractionMappings:
    """Replace all mapping rows with the provided configuration."""
    existing = session.exec(select(HealInteractionMappingDB)).all()
    for row in existing:
        session.delete(row)
    session.commit()

    now = datetime.now(timezone.utc)
    for index, row in enumerate(mappings.to_seed_rows()):
        session.add(
            HealInteractionMappingDB(
                mapping_kind=row["mapping_kind"],
                source_key=row["source_key"],
                target_key=row.get("target_key"),
                canonical_trigger=row.get("canonical_trigger"),
                is_active=bool(row.get("is_active", True)),
                sort_order=index,
                updated_at=now,
            )
        )
    session.commit()
    return load_heal_interaction_mappings(session)


def list_heal_interaction_mapping_rows(session: Session) -> List[HealInteractionMappingDB]:
    return list(
        session.exec(
            select(HealInteractionMappingDB).order_by(
                HealInteractionMappingDB.mapping_kind,
                HealInteractionMappingDB.sort_order,
                HealInteractionMappingDB.id,
            )
        ).all()
    )
