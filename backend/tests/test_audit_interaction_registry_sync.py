"""Registry sync retires legacy filter keys removed from audit_interaction_registry.json."""

from datetime import datetime, timezone

from sqlmodel import select

from database import DatabaseSessionManager, create_db_and_tables
from models import AuditInteractionFilterKeyDB, AuditInteractionFilterMappingDB
from services.audit_interaction_filter_defaults import clear_interaction_registry_cache
from services.audit_interaction_filter_service import (
    get_audit_interaction_filters,
    sync_registry_audit_interaction_filters,
)


def _ensure_cta_seed_row() -> None:
    create_db_and_tables()
    with DatabaseSessionManager() as session:
        existing = session.exec(
            select(AuditInteractionFilterKeyDB).where(AuditInteractionFilterKeyDB.key == "cta")
        ).first()
        now = datetime.now(timezone.utc)
        if existing is None:
            session.add(
                AuditInteractionFilterKeyDB(
                    key="cta",
                    label="CTA Click",
                    engine_gate="cta_tracking",
                    taxonomy_category_key="click",
                    taxonomy_category_label="Click Interactions",
                    taxonomy_category_sort_order=1,
                    is_active=True,
                    sort_order=99,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.is_active = True
            existing.updated_at = now
            session.add(existing)

        mapping = session.exec(
            select(AuditInteractionFilterMappingDB).where(
                AuditInteractionFilterMappingDB.mapping_kind == "filter_key_to_issue_type",
                AuditInteractionFilterMappingDB.source_key == "cta",
            )
        ).first()
        if mapping is None:
            session.add(
                AuditInteractionFilterMappingDB(
                    mapping_kind="filter_key_to_issue_type",
                    source_key="cta",
                    target_key="Button / CTA",
                    is_active=True,
                    sort_order=0,
                    updated_at=now,
                )
            )
        else:
            mapping.is_active = True
            mapping.updated_at = now
            session.add(mapping)
        session.commit()


def test_registry_sync_deactivates_legacy_cta_filter_key():
    clear_interaction_registry_cache()
    _ensure_cta_seed_row()

    stats = sync_registry_audit_interaction_filters()
    with DatabaseSessionManager() as session:
        filters = get_audit_interaction_filters(session)

    assert stats["filter_keys_deactivated"] >= 1
    assert (stats.get("mappings_deactivated") or 0) + (stats.get("mappings_updated") or 0) >= 1
    assert all(item.key != "cta" for item in filters.filter_keys)

    with DatabaseSessionManager() as session:
        row = session.exec(
            select(AuditInteractionFilterKeyDB).where(AuditInteractionFilterKeyDB.key == "cta")
        ).first()
        assert row is not None
        assert row.is_active is False


def test_sync_registry_audit_interaction_filters_exposes_deactivation_stats():
    clear_interaction_registry_cache()
    _ensure_cta_seed_row()
    stats = sync_registry_audit_interaction_filters()
    assert stats.get("filter_keys_deactivated", 0) >= 1
