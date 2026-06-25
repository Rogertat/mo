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

_TAXONOMY_BY_KEY = {item["key"]: item for item in DEFAULT_FILTER_KEYS}


def _filter_key_defaults(key: str) -> Dict[str, Any]:
    return dict(_TAXONOMY_BY_KEY.get(key, {}))


def _db_fields_from_defaults(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "key": item["key"],
        "label": item["label"],
        "description": item.get("description"),
        "engine_gate": item.get("engine_gate"),
        "taxonomy_category_key": item.get("taxonomy_category_key"),
        "taxonomy_category_label": item.get("taxonomy_category_label"),
        "taxonomy_category_sort_order": int(item.get("taxonomy_category_sort_order") or 0),
        "execution_profile": item.get("execution_profile"),
        "is_active": bool(item.get("is_active", True)),
        "sort_order": int(item.get("sort_order") or 0),
    }


def _db_fields_from_filter_key(item: Any) -> Dict[str, Any]:
    return {
        "key": item.key,
        "label": item.label,
        "description": item.description,
        "engine_gate": item.engine_gate,
        "taxonomy_category_key": item.taxonomy_category_key,
        "taxonomy_category_label": item.taxonomy_category_label,
        "taxonomy_category_sort_order": int(item.taxonomy_category_sort_order or 0),
        "execution_profile": item.execution_profile,
        "is_active": item.is_active,
        "sort_order": item.sort_order,
    }


def backfill_taxonomy_on_existing_keys(session: Session) -> int:
    """Set taxonomy fields on rows where taxonomy_category_key is still null."""
    updated = 0
    now = datetime.now(timezone.utc)
    for row in session.exec(select(AuditInteractionFilterKeyDB)).all():
        if row.taxonomy_category_key is not None:
            continue
        defaults = _TAXONOMY_BY_KEY.get(row.key)
        if not defaults:
            continue
        row.taxonomy_category_key = defaults.get("taxonomy_category_key")
        row.taxonomy_category_label = defaults.get("taxonomy_category_label")
        row.taxonomy_category_sort_order = int(
            defaults.get("taxonomy_category_sort_order") or 0
        )
        row.execution_profile = defaults.get("execution_profile")
        row.label = str(defaults.get("label") or row.label)
        row.updated_at = now
        session.add(row)
        updated += 1
    if updated:
        session.commit()
    return updated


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
            fields = _db_fields_from_defaults(item)
            session.add(
                AuditInteractionFilterKeyDB(
                    **fields,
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
            fields = _db_fields_from_defaults(item)
            session.add(
                AuditInteractionFilterKeyDB(
                    **fields,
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
    else:
        inserted += backfill_missing_default_audit_interaction_mappings(session)

    inserted += backfill_taxonomy_on_existing_keys(session)
    return inserted


def backfill_missing_default_audit_interaction_mappings(session: Session) -> int:
    """Insert default mappings that are not yet present (partial seed / admin edits)."""
    existing = {
        (
            str(row.mapping_kind or "").strip(),
            str(row.source_key or "").strip().lower(),
        )
        for row in session.exec(select(AuditInteractionFilterMappingDB)).all()
    }
    inserted = 0
    now = datetime.now(timezone.utc)
    for row in default_audit_interaction_filter_mapping_rows():
        kind = str(row.get("mapping_kind") or "").strip()
        source = str(row.get("source_key") or "").strip()
        if not kind or not source:
            continue
        if (kind, source.lower()) in existing:
            continue
        session.add(
            AuditInteractionFilterMappingDB(
                mapping_kind=kind,
                source_key=source,
                target_key=row.get("target_key"),
                canonical_trigger=row.get("canonical_trigger"),
                is_active=bool(row.get("is_active", True)),
                sort_order=int(row.get("sort_order") or 0),
                updated_at=now,
            )
        )
        inserted += 1
    if inserted:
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
        fields = _db_fields_from_filter_key(item)
        if not fields["sort_order"]:
            fields["sort_order"] = index
        session.add(
            AuditInteractionFilterKeyDB(
                **fields,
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
    defaults = _filter_key_defaults(str(payload["key"]).strip())
    row = AuditInteractionFilterKeyDB(
        key=str(payload["key"]).strip(),
        label=str(payload.get("label") or payload["key"]).strip(),
        description=payload.get("description"),
        engine_gate=payload.get("engine_gate"),
        taxonomy_category_key=payload.get("taxonomy_category_key")
        or defaults.get("taxonomy_category_key"),
        taxonomy_category_label=payload.get("taxonomy_category_label")
        or defaults.get("taxonomy_category_label"),
        taxonomy_category_sort_order=int(
            payload.get("taxonomy_category_sort_order")
            if payload.get("taxonomy_category_sort_order") is not None
            else defaults.get("taxonomy_category_sort_order") or 0
        ),
        execution_profile=payload.get("execution_profile") or defaults.get("execution_profile"),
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
        "taxonomy_category_key",
        "taxonomy_category_label",
        "taxonomy_category_sort_order",
        "execution_profile",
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
