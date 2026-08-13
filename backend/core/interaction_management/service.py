"""Service layer for Interaction Management."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlmodel import Session

from core.interaction_management.defaults import (
    CANONICAL_INTERACTION_KEYS,
    SEED_DOMAINS,
    TIER_PROFILES,
    is_retired_interaction_key,
    normalize_selected_profile,
    profile_catalog,
    seed_rows_for_tier_profiles,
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
    enforce_unique_tier_interaction_keys,
    get_domain_by_key,
    get_entry,
    get_entry_by_id,
    list_domains,
    list_entries,
    purge_retired_interaction_entries,
    seed_domains_if_empty,
    seed_entries_for_profiles_if_empty,
    seed_entries_if_empty,
    sync_missing_default_entries,
    sync_missing_tier_entries,
    update_entry,
)
from models.interaction_management import (
    PROFILE_TYPE_DEFAULT,
    PROFILE_TYPE_DOMAIN,
    domain_to_dict,
    entry_to_dict,
)

logger = logging.getLogger(__name__)


def _filter_catalog_interactions(
    interactions: List[Dict[str, Any]],
    *,
    profile_type: str,
) -> List[Dict[str, Any]]:
    """Drop retired keys; tier catalogs only expose the canonical interaction set."""
    filtered: List[Dict[str, Any]] = []
    for item in interactions:
        key = str(item.get("interaction_key") or "").strip().lower()
        if not key or is_retired_interaction_key(key):
            continue
        if profile_type == PROFILE_TYPE_DOMAIN and key not in CANONICAL_INTERACTION_KEYS:
            continue
        filtered.append(item)
    return filtered


def _build_seed_rows(session: Session) -> List[Dict[str, Any]]:
    filter_keys = list_filter_key_rows(session)
    return seed_rows_from_filter_keys(filter_keys)


def _build_tier_seed_rows(session: Session) -> List[Dict[str, Any]]:
    filter_keys = list_filter_key_rows(session)
    return seed_rows_for_tier_profiles(filter_keys)


def _domains_payload(session: Session) -> List[Dict[str, Any]]:
    return [domain_to_dict(row) for row in list_domains(session, active_only=True)]


def bootstrap_interaction_management() -> int:
    """Seed Default + Tier profiles; backfill legacy domain/tier columns."""
    with DatabaseSessionManager() as session:
        domain_inserted = seed_domains_if_empty(session, SEED_DOMAINS)
        seed_rows = _build_seed_rows(session)
        inserted = seed_entries_if_empty(session, seed_rows)
        synced = sync_missing_default_entries(session, seed_rows)

        tier_rows = _build_tier_seed_rows(session)
        tier_inserted = 0
        for tier in TIER_PROFILES:
            tier_inserted += seed_entries_for_profiles_if_empty(
                session,
                tier_rows,
                profile_type=PROFILE_TYPE_DOMAIN,
                profile_key=tier["key"],
            )
        tier_synced = sync_missing_tier_entries(session, tier_rows)
        deduped = enforce_unique_tier_interaction_keys(session)
        purged = purge_retired_interaction_entries(session)
        backfilled = backfill_entry_domain_tier_fields(session)
        total = (
            domain_inserted
            + inserted
            + synced
            + tier_inserted
            + tier_synced
            + deduped
            + purged
            + backfilled
        )
        if total:
            logger.info(
                "Interaction Management bootstrap: domains=%s default=%s synced=%s "
                "tier=%s tier_synced=%s deduped=%s purged=%s backfilled=%s",
                domain_inserted,
                inserted,
                synced,
                tier_inserted,
                tier_synced,
                deduped,
                purged,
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
    selected = normalize_selected_profile(
        profile_type,
        profile_key,
        domain_key=domain_key,
        tier_key=tier_key,
    )

    if (
        selected["profile_type"] == PROFILE_TYPE_DEFAULT
        and selected["profile_key"] == "default"
    ):
        purge_retired_interaction_entries(session)
        sync_missing_default_entries(session, _build_seed_rows(session))
    elif selected["profile_type"] == PROFILE_TYPE_DOMAIN:
        # Ensure the selected tier profile exists (seed once if empty).
        tier_rows = _build_tier_seed_rows(session)
        seed_entries_for_profiles_if_empty(
            session,
            tier_rows,
            profile_type=PROFILE_TYPE_DOMAIN,
            profile_key=selected["profile_key"],
        )
        # Repair duplicates from older sync-after-move behavior, then sync new keys only.
        purge_retired_interaction_entries(session)
        enforce_unique_tier_interaction_keys(session)
        sync_missing_tier_entries(session, tier_rows)
        purge_retired_interaction_entries(session)

    entries = list_entries(
        session,
        profile_type=selected["profile_type"],
        profile_key=selected["profile_key"],
    )
    interactions = _filter_catalog_interactions(
        [entry_to_dict(row) for row in entries],
        profile_type=selected["profile_type"],
    )
    categories = group_interactions_by_category(interactions)

    return {
        **profile_catalog(domains),
        "selected": selected,
        "interactions": interactions,
        "categories": categories,
        "total": len(interactions),
    }


def list_audit_interaction_scope(
    session: Session,
    *,
    mode: str = "default",
    tier_key: Optional[str] = None,
    tier_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Active interaction keys for the audit wizard (Default or Tier-based).

    Tier mode accepts one ``tier_key`` or many ``tier_keys``. Multiple tiers return
    ``by_tier`` plus a de-duplicated ``interaction_keys`` union for the runner.
    """
    cleaned_mode = (mode or "default").strip().lower()
    if cleaned_mode in {"tier", "domain", PROFILE_TYPE_DOMAIN}:
        requested: List[str] = []
        for raw in list(tier_keys or []):
            key = str(raw or "").strip().lower()
            if key and key not in requested:
                requested.append(key)
        single = str(tier_key or "").strip().lower()
        if single and single not in requested:
            requested.insert(0, single)
        if not requested:
            requested = ["tier_1"]

        by_tier: Dict[str, List[str]] = {}
        union: List[str] = []
        seen: set[str] = set()
        for tk in requested:
            selected = normalize_selected_profile(
                PROFILE_TYPE_DOMAIN,
                None,
                tier_key=tk,
            )
            tier_rows = _build_tier_seed_rows(session)
            seed_entries_for_profiles_if_empty(
                session,
                tier_rows,
                profile_type=PROFILE_TYPE_DOMAIN,
                profile_key=selected["profile_key"],
            )
            entries = list_entries(
                session,
                profile_type=PROFILE_TYPE_DOMAIN,
                profile_key=selected["profile_key"],
            )
            keys = [
                str(row.interaction_key).strip()
                for row in entries
                if bool(row.is_active) and str(row.interaction_key or "").strip()
            ]
            by_tier[selected["tier_key"] or tk] = keys
            for key in keys:
                if key not in seen:
                    seen.add(key)
                    union.append(key)

        return {
            "mode": "tier",
            "tier_key": requested[0] if len(requested) == 1 else "",
            "tier_keys": requested,
            "by_tier": by_tier,
            "profile_label": "Tier-based",
            "interaction_keys": union,
            "total": len(union),
            "tiers": TIER_PROFILES,
        }

    sync_missing_default_entries(session, _build_seed_rows(session))
    entries = list_entries(
        session, profile_type=PROFILE_TYPE_DEFAULT, profile_key="default"
    )
    keys = [
        str(row.interaction_key).strip()
        for row in entries
        if bool(row.is_active) and str(row.interaction_key or "").strip()
    ]
    return {
        "mode": "default",
        "tier_key": "",
        "tier_keys": [],
        "by_tier": {},
        "profile_label": "Default",
        "interaction_keys": keys,
        "total": len(keys),
        "tiers": TIER_PROFILES,
    }


def create_domain_record(session: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    key = str(payload["key"]).strip().lower()
    if get_domain_by_key(session, key):
        raise ValueError(f"Domain '{key}' already exists")
    row = create_domain(session, {**payload, "key": key})
    return domain_to_dict(row)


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
            f"{selected['profile_label']}"
        )
    data = {**payload, **selected}
    # Tier profiles do not require a domain.
    if selected["profile_type"] == PROFILE_TYPE_DOMAIN:
        data["domain_key"] = selected.get("domain_key") or None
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
    """Toggle active only on this entry's profile (Default and Tier catalogs are isolated)."""
    return patch_interaction(session, entry_id, {"is_active": is_active})


def move_interaction_to_tier(
    session: Session,
    entry_id: int,
    *,
    target_tier_key: str,
) -> Dict[str, Any]:
    """Move a Tier-profile interaction to another tier (does not touch Default).

    After the move, the interaction must exist under only the target tier.
    """
    row = get_entry_by_id(session, entry_id)
    if not row:
        raise ValueError(f"Interaction entry '{entry_id}' not found")
    if row.profile_type != PROFILE_TYPE_DOMAIN:
        raise ValueError(
            "Only Tier-profile interactions can be switched between tiers. "
            "Default interactions are managed separately."
        )

    selected = normalize_selected_profile(
        PROFILE_TYPE_DOMAIN,
        None,
        tier_key=target_tier_key,
    )
    target_key = selected["profile_key"]
    target_tier = selected["tier_key"]
    interaction_key = str(row.interaction_key or "").strip()
    if row.profile_key == target_key:
        # Still strip any accidental duplicates of this key on other tiers.
        _delete_other_tier_copies(session, interaction_key, keep_id=int(row.id or 0))
        return entry_to_dict(row)

    existing = get_entry(
        session,
        profile_type=PROFILE_TYPE_DOMAIN,
        profile_key=target_key,
        interaction_key=interaction_key,
    )
    if existing:
        # Destination already has this key — keep destination, drop source.
        if row.is_active and not existing.is_active:
            update_entry(session, existing, {"is_active": True})
        keep_id = int(existing.id or 0)
        delete_entry(session, row)
        _delete_other_tier_copies(session, interaction_key, keep_id=keep_id)
        refreshed = get_entry_by_id(session, keep_id)
        return entry_to_dict(refreshed or existing)

    updated = update_entry(
        session,
        row,
        {
            "profile_key": target_key,
            "tier_key": target_tier,
            "domain_key": None,
        },
    )
    keep_id = int(updated.id or 0)
    _delete_other_tier_copies(session, interaction_key, keep_id=keep_id)
    refreshed = get_entry_by_id(session, keep_id)
    return entry_to_dict(refreshed or updated)


def _delete_other_tier_copies(
    session: Session,
    interaction_key: str,
    *,
    keep_id: int,
) -> None:
    """Remove the same interaction_key from every Tier profile except keep_id."""
    if not interaction_key or not keep_id:
        return
    siblings = list_entries(session, profile_type=PROFILE_TYPE_DOMAIN, profile_key=None)
    for sibling in siblings:
        if int(sibling.id or 0) == keep_id:
            continue
        if str(sibling.interaction_key or "").strip() != interaction_key:
            continue
        delete_entry(session, sibling)


def move_category_to_tier(
    session: Session,
    *,
    category_key: str,
    from_tier_key: str,
    target_tier_key: str,
) -> Dict[str, Any]:
    """Move all Tier-profile interactions in a category from one tier to another."""
    category = str(category_key or "").strip().lower()
    if not category:
        raise ValueError("category_key is required")

    source = normalize_selected_profile(
        PROFILE_TYPE_DOMAIN,
        None,
        tier_key=from_tier_key,
    )
    target = normalize_selected_profile(
        PROFILE_TYPE_DOMAIN,
        None,
        tier_key=target_tier_key,
    )
    if source["profile_key"] == target["profile_key"]:
        return {
            "category_key": category,
            "from_tier_key": source["tier_key"],
            "tier_key": target["tier_key"],
            "moved": 0,
            "skipped": 0,
            "message": f"Category is already in {target['profile_label']}",
        }

    source_rows = list_entries(
        session,
        profile_type=PROFILE_TYPE_DOMAIN,
        profile_key=source["profile_key"],
    )
    to_move = [
        row
        for row in source_rows
        if str(row.category_key or "").strip().lower() == category
    ]
    if not to_move:
        raise ValueError(
            f"No interactions found for category '{category}' in {source['profile_label']}"
        )

    moved = 0
    for row in list(to_move):
        entry_id = int(row.id or 0)
        if not entry_id:
            continue
        move_interaction_to_tier(session, entry_id, target_tier_key=target["tier_key"])
        moved += 1

    return {
        "category_key": category,
        "from_tier_key": source["tier_key"],
        "tier_key": target["tier_key"],
        "moved": moved,
        "skipped": 0,
        "message": f"Moved {moved} interaction(s) to {target['profile_label']}",
    }


def remove_interaction(session: Session, entry_id: int) -> bool:
    row = get_entry_by_id(session, entry_id)
    if not row:
        return False
    delete_entry(session, row)
    return True
