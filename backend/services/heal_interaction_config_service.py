"""Cached access to DB-backed heal interaction mappings."""

from __future__ import annotations

from threading import Lock
from typing import Optional

from sqlmodel import Session

from database import DatabaseSessionManager
from repositories.heal_interaction_config_repository import (
    load_heal_interaction_mappings,
    replace_heal_interaction_mappings,
    seed_default_heal_interaction_mappings,
)
from services.heal_interaction_mappings import HealInteractionMappings

_cache_lock = Lock()
_cached_mappings: Optional[HealInteractionMappings] = None


class HealInteractionConfigError(RuntimeError):
    """Raised when heal interaction mappings are unavailable."""


def invalidate_heal_interaction_mappings_cache() -> None:
    global _cached_mappings
    with _cache_lock:
        _cached_mappings = None


def refresh_heal_interaction_mappings(session: Session) -> HealInteractionMappings:
    global _cached_mappings
    seed_default_heal_interaction_mappings(session)
    mappings = load_heal_interaction_mappings(session)
    if not mappings.interaction_trigger_types:
        raise HealInteractionConfigError(
            "Heal interaction mappings are empty. Seed heal_interaction_mappings before use."
        )
    with _cache_lock:
        _cached_mappings = mappings
    return mappings


def get_heal_interaction_mappings(session: Optional[Session] = None) -> HealInteractionMappings:
    global _cached_mappings
    if session is not None:
        return refresh_heal_interaction_mappings(session)

    with _cache_lock:
        if _cached_mappings is not None:
            return _cached_mappings

    with DatabaseSessionManager() as db_session:
        return refresh_heal_interaction_mappings(db_session)


def update_heal_interaction_mappings(
    session: Session,
    payload: dict,
) -> HealInteractionMappings:
    mappings = HealInteractionMappings.from_api_dict(payload)
    if not mappings.interaction_trigger_types:
        raise HealInteractionConfigError(
            "interaction_trigger_types must include at least one interaction mapping."
        )
    saved = replace_heal_interaction_mappings(session, mappings)
    with _cache_lock:
        global _cached_mappings
        _cached_mappings = saved
    return saved


def bootstrap_heal_interaction_mappings() -> int:
    """Seed defaults and warm cache during application startup."""
    with DatabaseSessionManager() as session:
        inserted = seed_default_heal_interaction_mappings(session)
        refresh_heal_interaction_mappings(session)
        return inserted
