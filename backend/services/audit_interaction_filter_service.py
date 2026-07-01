"""Cached access to DB-backed audit interaction filter configuration."""

from __future__ import annotations

import logging
from threading import Lock
from typing import Optional

logger = logging.getLogger(__name__)

from sqlmodel import Session

from database import DatabaseSessionManager
from repositories.audit_interaction_filter_repository import (
    load_audit_interaction_filters,
    replace_audit_interaction_filters,
    seed_default_audit_interaction_filters,
    sync_audit_interaction_filters_from_registry,
)
from services.audit_interaction_filter_mappings import AuditInteractionFilters

_cache_lock = Lock()
_cached_filters: Optional[AuditInteractionFilters] = None


class AuditInteractionFilterConfigError(RuntimeError):
    """Raised when interaction filter configuration is unavailable."""


def invalidate_audit_interaction_filters_cache() -> None:
    global _cached_filters
    with _cache_lock:
        _cached_filters = None


def _load_and_cache_filters(session: Session) -> AuditInteractionFilters:
    global _cached_filters
    filters = load_audit_interaction_filters(session)
    if not filters.filter_keys:
        raise AuditInteractionFilterConfigError(
            "Audit interaction filter keys are empty. Seed audit_interaction_filter_keys before use."
        )
    with _cache_lock:
        _cached_filters = filters
    return filters


def refresh_audit_interaction_filters(
    session: Session,
    *,
    seed: bool = False,
) -> AuditInteractionFilters:
    """Reload filters from the database. Seeding is only for bootstrap/migrations."""
    if seed:
        seed_default_audit_interaction_filters(session)
    return _load_and_cache_filters(session)


def get_audit_interaction_filters(session: Optional[Session] = None) -> AuditInteractionFilters:
    """Return cached filters when warm; otherwise load once from the database (no seed)."""
    global _cached_filters
    with _cache_lock:
        if _cached_filters is not None:
            return _cached_filters

    if session is not None:
        return _load_and_cache_filters(session)

    with DatabaseSessionManager() as db_session:
        return _load_and_cache_filters(db_session)


def update_audit_interaction_filters(
    session: Session,
    payload: dict,
) -> AuditInteractionFilters:
    filters = AuditInteractionFilters.from_api_dict(payload)
    if not filters.filter_keys:
        raise AuditInteractionFilterConfigError("filter_keys must include at least one active key.")
    saved = replace_audit_interaction_filters(session, filters)
    global _cached_filters
    with _cache_lock:
        _cached_filters = saved
    return saved


def bootstrap_audit_interaction_filters() -> int:
    """Seed defaults, sync bundled registry metadata, and warm cache at startup."""
    with DatabaseSessionManager() as session:
        inserted = seed_default_audit_interaction_filters(session)
        stats = sync_audit_interaction_filters_from_registry(session)
        refresh_audit_interaction_filters(session, seed=False)
        if any(stats.values()):
            logger.info("Audit interaction registry sync: %s", stats)
        return (
            inserted
            + int(stats.get("filter_keys_inserted") or 0)
            + int(stats.get("mappings_inserted") or 0)
        )


def sync_registry_audit_interaction_filters() -> dict:
    """Upsert all registry JSON rows into the database and refresh cache."""
    with DatabaseSessionManager() as session:
        stats = sync_audit_interaction_filters_from_registry(session)
        refresh_audit_interaction_filters(session, seed=False)
        return stats
