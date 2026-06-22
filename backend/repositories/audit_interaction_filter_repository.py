"""Load and persist audit interaction filter configuration from the database."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from models import AuditInteractionFilterKeyDB, AuditInteractionFilterMappingDB
from services.audit_interaction_filter_defaults import (
    DEFAULT_FILTER_KEYS,
    default_audit_interaction_filter_mapping_rows,
)
from services.audit_interaction_filter_mappings import AuditInteractionFilters


def load_audit_interaction_filters(session: Session) -> AuditInteractionFilters:
    key_rows = session.exec(
        select(AuditInteractionFilterKeyDB).order_by(
            AuditInteractionFilterKeyDB.sort_order,
            AuditInteractionFilterKeyDB.key,
        )
    ).all()
    mapping_rows = session.exec(
        select(AuditInteractionFilterMappingDB).where(
            AuditInteractionFilterMappingDB.is_active == True  # noqa: E712
        )
    ).all()
    return AuditInteractionFilters.from_rows(key_rows, mapping_rows)


def count_audit_interaction_filter_keys(session: Session) -> int:
    return len(session.exec(select(AuditInteractionFilterKeyDB)).all())


def seed_default_audit_interaction_filters(session: Session) -> int:
    inserted = 0
    now = datetime.now(timezone.utc)

    if count_audit_interaction_filter_keys(session) == 0:
        for item in DEFAULT_FILTER_KEYS:
            session.add(
                AuditInteractionFilterKeyDB(
                    key=item["key"],
                    label=item["label"],
                    description=item.get("description"),
                    engine_gate=item.get("engine_gate"),
                    is_active=True,
                    sort_order=int(item.get("sort_order") or 0),
                    created_at=now,
                    updated_at=now,
                )
            )
            inserted += 1
        session.commit()
    else:
        existing_keys = {
            row.key
            for row in session.exec(select(AuditInteractionFilterKeyDB)).all()
        }
        for item in DEFAULT_FILTER_KEYS:
            key = str(item["key"])
            if key in existing_keys:
                continue
            session.add(
                AuditInteractionFilterKeyDB(
                    key=key,
                    label=item["label"],
                    description=item.get("description"),
                    engine_gate=item.get("engine_gate"),
                    is_active=True,
                    sort_order=int(item.get("sort_order") or 0),
                    created_at=now,
                    updated_at=now,
                )
            )
            inserted += 1
        if inserted:
            session.commit()

    existing_mappings = session.exec(select(AuditInteractionFilterMappingDB)).all()
    if not existing_mappings:
        for row in default_audit_interaction_filter_mapping_rows():
            session.add(
                AuditInteractionFilterMappingDB(
                    mapping_kind=row["mapping_kind"],
                    source_key=row["source_key"],
                    target_key=row.get("target_key"),
                    canonical_trigger=row.get("canonical_trigger"),
                    is_active=bool(row.get("is_active", True)),
                    sort_order=int(row.get("sort_order") or 0),
                    updated_at=now,
                )
            )
            inserted += 1
        session.commit()

    return inserted


def replace_audit_interaction_filters(
    session: Session,
    filters: AuditInteractionFilters,
) -> AuditInteractionFilters:
    now = datetime.now(timezone.utc)

    for row in session.exec(select(AuditInteractionFilterKeyDB)).all():
        session.delete(row)
    for row in session.exec(select(AuditInteractionFilterMappingDB)).all():
        session.delete(row)
    session.commit()

    for index, item in enumerate(filters.filter_keys):
        session.add(
            AuditInteractionFilterKeyDB(
                key=item.key,
                label=item.label,
                description=item.description,
                engine_gate=item.engine_gate,
                is_active=item.is_active,
                sort_order=item.sort_order if item.sort_order else index,
                created_at=now,
                updated_at=now,
            )
        )

    for index, row in enumerate(filters.to_seed_mapping_rows()):
        session.add(
            AuditInteractionFilterMappingDB(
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
    return load_audit_interaction_filters(session)


def list_filter_key_rows(session: Session) -> List[AuditInteractionFilterKeyDB]:
    return list(
        session.exec(
            select(AuditInteractionFilterKeyDB).order_by(
                AuditInteractionFilterKeyDB.sort_order,
                AuditInteractionFilterKeyDB.key,
            )
        ).all()
    )


def get_filter_key_row(session: Session, key: str) -> Optional[AuditInteractionFilterKeyDB]:
    return session.exec(
        select(AuditInteractionFilterKeyDB).where(AuditInteractionFilterKeyDB.key == key)
    ).first()


def create_filter_key_row(session: Session, payload: Dict[str, Any]) -> AuditInteractionFilterKeyDB:
    now = datetime.now(timezone.utc)
    row = AuditInteractionFilterKeyDB(
        key=str(payload["key"]).strip(),
        label=str(payload.get("label") or payload["key"]).strip(),
        description=payload.get("description"),
        engine_gate=payload.get("engine_gate"),
        is_active=bool(payload.get("is_active", True)),
        sort_order=int(payload.get("sort_order") or 0),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_filter_key_row(
    session: Session,
    key: str,
    payload: Dict[str, Any],
) -> Optional[AuditInteractionFilterKeyDB]:
    row = get_filter_key_row(session, key)
    if not row:
        return None
    for field_name in (
        "label",
        "description",
        "engine_gate",
        "is_active",
        "sort_order",
    ):
        if field_name in payload:
            setattr(row, field_name, payload[field_name])
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def deactivate_filter_key_row(session: Session, key: str) -> bool:
    row = get_filter_key_row(session, key)
    if not row:
        return False
    row.is_active = False
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    return True


def create_mapping_row(session: Session, payload: Dict[str, Any]) -> AuditInteractionFilterMappingDB:
    row = AuditInteractionFilterMappingDB(
        mapping_kind=str(payload["mapping_kind"]).strip(),
        source_key=str(payload["source_key"]).strip(),
        target_key=payload.get("target_key"),
        canonical_trigger=payload.get("canonical_trigger"),
        is_active=bool(payload.get("is_active", True)),
        sort_order=int(payload.get("sort_order") or 0),
        updated_at=datetime.now(timezone.utc),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_mapping_row(
    session: Session,
    mapping_id: int,
    payload: Dict[str, Any],
) -> Optional[AuditInteractionFilterMappingDB]:
    row = session.get(AuditInteractionFilterMappingDB, mapping_id)
    if not row:
        return None
    for field_name in (
        "mapping_kind",
        "source_key",
        "target_key",
        "canonical_trigger",
        "is_active",
        "sort_order",
    ):
        if field_name in payload:
            setattr(row, field_name, payload[field_name])
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def delete_mapping_row(session: Session, mapping_id: int) -> bool:
    row = session.get(AuditInteractionFilterMappingDB, mapping_id)
    if not row:
        return False
    session.delete(row)
    session.commit()
    return True
