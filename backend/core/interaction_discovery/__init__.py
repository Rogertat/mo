"""Interaction discovery — DOM inventory before audit verification."""

from core.interaction_discovery.discovery_engine import discover_interactions_on_page
from core.interaction_discovery.engine_hooks import run_interaction_discovery_for_engine

__all__ = [
    "discover_interactions_on_page",
    "run_interaction_discovery_for_engine",
]
