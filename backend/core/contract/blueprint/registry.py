"""Cached access to DB-backed tracking blueprint registry."""

from __future__ import annotations

from threading import Lock
from typing import Optional

from sqlmodel import Session

from database import DatabaseSessionManager
from db.query.tracking_blueprint_queries import (
    load_tracking_blueprint_registry,
    replace_tracking_blueprint_registry,
    seed_default_tracking_blueprints,
)
from core.contract.blueprint.models import TrackingBlueprint, TrackingBlueprintRegistry

_cache_lock = Lock()
_cached_registry: Optional[TrackingBlueprintRegistry] = None


class TrackingBlueprintConfigError(RuntimeError):
    """Raised when tracking blueprint configuration is unavailable or invalid."""


def invalidate_tracking_blueprint_cache() -> None:
    global _cached_registry
    with _cache_lock:
        _cached_registry = None


def refresh_tracking_blueprint_registry(session: Session) -> TrackingBlueprintRegistry:
    global _cached_registry
    seed_default_tracking_blueprints(session)
    registry = load_tracking_blueprint_registry(session)
    with _cache_lock:
        _cached_registry = registry
    return registry


def get_tracking_blueprint_registry(
    session: Optional[Session] = None,
) -> TrackingBlueprintRegistry:
    global _cached_registry
    if session is not None:
        return refresh_tracking_blueprint_registry(session)

    with _cache_lock:
        if _cached_registry is not None:
            return _cached_registry

    with DatabaseSessionManager() as db_session:
        return refresh_tracking_blueprint_registry(db_session)


def get_tracking_blueprint(
    interaction_filter_key: str,
    platform: str,
    session: Optional[Session] = None,
) -> Optional[TrackingBlueprint]:
    registry = get_tracking_blueprint_registry(session)
    return registry.get_blueprint(interaction_filter_key, platform)


def update_tracking_blueprint_registry(
    session: Session,
    payload: dict,
) -> TrackingBlueprintRegistry:
    registry = TrackingBlueprintRegistry.from_api_dict(payload)
    if not registry.blueprints:
        raise TrackingBlueprintConfigError("blueprints must include at least one row.")
    for blueprint in registry.blueprints:
        if not blueprint.interaction_filter_key or not blueprint.platform:
            raise TrackingBlueprintConfigError(
                "Each blueprint requires interaction_filter_key and platform."
            )
        # Event name is site-crawled at audit/heal time — empty seed is allowed.
        # Keep datalayer_root when the platform uses a nested payload shape.
        if blueprint.platform == "adobe_launch" and not blueprint.datalayer_root:
            raise TrackingBlueprintConfigError(
                f"Blueprint {blueprint.interaction_filter_key}/{blueprint.platform} "
                "requires datalayer_root."
            )
    saved = replace_tracking_blueprint_registry(session, registry)
    global _cached_registry
    with _cache_lock:
        _cached_registry = saved
    return saved


def bootstrap_tracking_blueprint_registry() -> int:
    """Seed defaults and warm cache during application startup."""
    with DatabaseSessionManager() as session:
        inserted = seed_default_tracking_blueprints(session)
        refresh_tracking_blueprint_registry(session)
        return inserted
