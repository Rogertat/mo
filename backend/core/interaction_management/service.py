"""Service layer for Interaction Management."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlmodel import Session

from core.interaction_management.defaults import (
    SEED_DOMAINS,
    normalize_selected_profile,
    profile_catalog,
    seed_rows_from_filter_keys,
)
from core.interaction_management.hierarchy import group_interactions_by_category
from database import DatabaseSessionManager
from db.query.audit_interaction_filter_queries import list_filter_key_rows
from db.query.interaction_management_queries import (
    backfill_entry_domain_tier_fields,
    create_domain,
    create_entry,
    delete_entry,
    get_domain_by_key,
    get_entry,
    get_entry_by_id,
    list_domains,
    list_entries,
    seed_domains_if_empty,
    seed_entries_if_empty,
    sync_missing_default_entries,
    update_entry,
)
from models.interaction_management import (
    PROFILE_TYPE_DEFAULT,
    domain_to_dict,
    entry_to_dict,
)

logger = logging.getLogger(__name__)


def _build_seed_rows(session: Session) -> List[Dict[str, Any]]:
    filter_keys = list_filter_key_rows(session)
    return seed_rows_from_filter_keys(filter_keys)


def _domains_payload(session: Session) -> List[Dict[str, Any]]:
    return [domain_to_dict(row) for row in list_domains(session, active_only=True)]


def bootstrap_interaction_management() -> int:
    """Seed domains + Default profile interactions; backfill domain/tier columns."""
    with DatabaseSessionManager() as session:
        domain_inserted = seed_domains_if_empty(session, SEED_DOMAINS)
        seed_rows = _build_seed_rows(session)
        inserted = seed_entries_if_empty(session, seed_rows)
        synced = sync_missing_default_entries(session, seed_rows)
        backfilled = backfill_entry_domain_tier_fields(session)
        total = domain_inserted + inserted + synced + backfilled
        if total:
            logger.info(
                "Interaction Management bootstrap: domains=%s entries=%s synced=%s backfilled=%s",
                domain_inserted,
                inserted,
                synced,
                backfilled,
            )
        return total


def list_profile_interactions(
    session: Session,
    *,
    profile_type: str = PROFILE_TYPE_DEFAULT,
    profile_key: Optional[str] = None,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
) -> Dict[str, Any]:
    domains = _domains_payload(session)
    default_domain = domains[0]["key"] if domains else "xerabank"
    domain_name = None
    if domain_key:
        match = next((item for item in domains if item["key"] == domain_key), None)
        domain_name = match["name"] if match else None

    selected = normalize_selected_profile(
        profile_type,
        profile_key,
        domain_key=domain_key,
        tier_key=tier_key,
        domain_name=domain_name,
        default_domain_key=default_domain,
    )

    if (
        selected["profile_type"] == PROFILE_TYPE_DEFAULT
        and selected["profile_key"] == "default"
    ):
        sync_missing_default_entries(session, _build_seed_rows(session))

    entries = list_entries(
        session,
        profile_type=selected["profile_type"],
        profile_key=selected["profile_key"],
    )
    interactions = [entry_to_dict(row) for row in entries]
    categories = group_interactions_by_category(interactions)

    return {
        **profile_catalog(domains),
        "selected": selected,
        "interactions": interactions,
        "categories": categories,
        "total": len(interactions),
    }


def create_domain_record(session: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    key = str(payload["key"]).strip().lower()
    if get_domain_by_key(session, key):
        raise ValueError(f"Domain '{key}' already exists")
    row = create_domain(session, {**payload, "key": key})
    return domain_to_dict(row)


def create_interaction(session: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    domains = _domains_payload(session)
    default_domain = domains[0]["key"] if domains else "xerabank"
    domain_name = None
    domain_key = payload.get("domain_key")
    if domain_key:
        match = next((item for item in domains if item["key"] == domain_key), None)
        domain_name = match["name"] if match else None
        if not match:
            # Allow create against a newly typed domain key only if it exists in registry.
            raise ValueError(
                f"Unknown domain '{domain_key}'. Create the domain first, then add interactions."
            )

    selected = normalize_selected_profile(
        payload.get("profile_type"),
        payload.get("profile_key"),
        domain_key=payload.get("domain_key"),
        tier_key=payload.get("tier_key"),
        domain_name=domain_name,
        default_domain_key=default_domain,
    )
    interaction_key = str(payload["interaction_key"]).strip()
    existing = get_entry(
        session,
        profile_type=selected["profile_type"],
        profile_key=selected["profile_key"],
        interaction_key=interaction_key,
    )
    if existing:
        raise ValueError(
            f"Interaction '{interaction_key}' already exists for "
            f"{selected['profile_label']}"
        )
    data = {**payload, **selected}
    row = create_entry(session, data)
    return entry_to_dict(row)


def patch_interaction(
    session: Session,
    entry_id: int,
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    row = get_entry_by_id(session, entry_id)
    if not row:
        return None
    updated = update_entry(session, row, payload)
    return entry_to_dict(updated)


def set_interaction_active(
    session: Session,
    entry_id: int,
    *,
    is_active: bool,
) -> Optional[Dict[str, Any]]:
    return patch_interaction(session, entry_id, {"is_active": is_active})


def remove_interaction(session: Session, entry_id: int) -> bool:
    row = get_entry_by_id(session, entry_id)
    if not row:
        return False
    delete_entry(session, row)
    return True
