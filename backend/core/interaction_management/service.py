"""Service layer for Interaction Management."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlmodel import Session

from core.interaction_management.defaults import (
    normalize_selected_profile,
    profile_catalog,
    seed_rows_from_filter_keys,
)
from database import DatabaseSessionManager
from db.query.audit_interaction_filter_queries import list_filter_key_rows
from db.query.interaction_management_queries import (
    create_entry,
    delete_entry,
    get_entry,
    get_entry_by_id,
    list_entries,
    seed_entries_if_empty,
    sync_missing_default_entries,
    update_entry,
)
from models.interaction_management import (
    PROFILE_TYPE_DEFAULT,
    entry_to_dict,
)

logger = logging.getLogger(__name__)


def _build_seed_rows(session: Session) -> List[Dict[str, Any]]:
    filter_keys = list_filter_key_rows(session)
    return seed_rows_from_filter_keys(filter_keys)


def bootstrap_interaction_management() -> int:
    """Ensure Default profile is seeded from audit interaction filter keys."""
    with DatabaseSessionManager() as session:
        seed_rows = _build_seed_rows(session)
        inserted = seed_entries_if_empty(session, seed_rows)
        synced = sync_missing_default_entries(session, seed_rows)
        total = inserted + synced
        if total:
            logger.info(
                "Interaction Management bootstrap: inserted=%s synced=%s",
                inserted,
                synced,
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
    selected = normalize_selected_profile(
        profile_type,
        profile_key,
        domain_key=domain_key,
        tier_key=tier_key,
    )

    # Keep Default profile aligned with newly added registry keys.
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
    catalog = profile_catalog()

    return {
        **catalog,
        "selected": selected,
        "interactions": [entry_to_dict(row) for row in entries],
        "total": len(entries),
    }


def create_interaction(session: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    selected = normalize_selected_profile(
        payload.get("profile_type"),
        payload.get("profile_key"),
        domain_key=payload.get("domain_key"),
        tier_key=payload.get("tier_key"),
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
            f"{selected['profile_type']}/{selected['profile_key']}"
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
