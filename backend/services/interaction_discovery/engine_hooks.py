"""Shared discovery hook for audit engines."""

from __future__ import annotations

from typing import Any, Dict, List

from services.audit_interaction_scope import any_interaction_audit_enabled
from services.interaction_discovery.discovery_engine import (
    discover_interactions_on_page,
    normalize_discovery_mode,
)
from services.interaction_discovery.platform_utils import audit_type_to_platform


async def run_interaction_discovery_for_engine(engine, page_url: str, audit_logger=None) -> List[Dict[str, Any]]:
    """Run discovery for prescriptive/inventory modes, or internal inventory when interactions are scoped."""
    try:
        discovery_mode = normalize_discovery_mode(getattr(engine, "discovery_mode", "off"))
    except ValueError:
        if audit_logger:
            audit_logger.warning("Invalid discovery_mode on engine; skipping discovery")
        return []

    page = getattr(engine, "page", None)
    if page is None:
        return []

    scope_runner = getattr(engine, "interaction_scope_runner", None)
    interaction_scope = None
    if scope_runner is not None:
        interaction_scope = getattr(scope_runner, "interaction_scope", None)

    internal_inventory = discovery_mode == "off"
    if internal_inventory and not any_interaction_audit_enabled(scope_runner, audit_logger):
        return []

    if internal_inventory and audit_logger:
        audit_logger.info(
            "Running internal interaction inventory (discovery_mode=off, interaction engines enabled)"
        )

    audit_type = str(getattr(engine, "audit_type", "launch") or "launch")
    platform = audit_type_to_platform(audit_type)
    include_contracts = discovery_mode == "prescriptive"
    effective_mode = discovery_mode if discovery_mode != "off" else "inventory_only"

    if audit_logger:
        from services.interaction_crawl_logging import log_scoped_crawl_plan

        log_scoped_crawl_plan(
            audit_logger,
            url=page_url,
            interaction_scope=interaction_scope,
            discovery_mode=discovery_mode,
            audit_type=audit_type,
            session=getattr(engine, "session", None),
        )

    discoveries = await discover_interactions_on_page(
        page,
        page_url=page_url,
        platform=platform,
        interaction_scope=interaction_scope,
        include_contracts=include_contracts,
        project_config=getattr(engine, "project_config", None),
        audit_logger=audit_logger,
        session=getattr(engine, "session", None),
        classification_cache=getattr(engine, "_classification_cache", None),
        discovery_mode=effective_mode,
    )

    setattr(engine, "_interaction_inventory", discoveries)
    return discoveries
