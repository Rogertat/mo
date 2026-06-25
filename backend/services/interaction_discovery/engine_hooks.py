"""Shared discovery hook for audit engines."""

from __future__ import annotations

from typing import Any, Dict, List

from services.interaction_discovery.discovery_engine import (
    discover_interactions_on_page,
    normalize_discovery_mode,
)
from services.interaction_discovery.platform_utils import audit_type_to_platform


async def run_interaction_discovery_for_engine(engine, page_url: str, audit_logger=None) -> List[Dict[str, Any]]:
    """Run discovery when engine.discovery_mode is inventory_only or prescriptive."""
    try:
        discovery_mode = normalize_discovery_mode(getattr(engine, "discovery_mode", "off"))
    except ValueError:
        if audit_logger:
            audit_logger.warning("Invalid discovery_mode on engine; skipping discovery")
        return []

    if discovery_mode == "off":
        return []

    page = getattr(engine, "page", None)
    if page is None:
        return []

    scope_runner = getattr(engine, "interaction_scope_runner", None)
    interaction_scope = None
    if scope_runner is not None:
        interaction_scope = getattr(scope_runner, "interaction_scope", None)

    audit_type = str(getattr(engine, "audit_type", "launch") or "launch")
    platform = audit_type_to_platform(audit_type)
    include_contracts = True

    return await discover_interactions_on_page(
        page,
        page_url=page_url,
        platform=platform,
        interaction_scope=interaction_scope,
        include_contracts=include_contracts,
        project_config=getattr(engine, "project_config", None),
        audit_logger=audit_logger,
    )
