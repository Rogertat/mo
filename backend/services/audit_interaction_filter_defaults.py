"""Seed helpers for audit interaction filter tables (data-only; runtime reads DB)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

MAPPING_KIND_SCENARIO_FILTER_KEY = "scenario_filter_key"
MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX = "scenario_filter_key_prefix"
MAPPING_KIND_LINK_KIND_FILTER_KEY = "link_kind_filter_key"
MAPPING_KIND_PLACEMENT_FILTER_KEY = "placement_filter_key"
MAPPING_KIND_INTERACTION_KIND_FILTER_KEY = "interaction_kind_filter_key"
MAPPING_KIND_LOGO_HOME_RULE = "logo_home_rule"
MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY = "default_click_filter_key"
MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE = "filter_key_to_issue_type"

_REGISTRY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "audit_interaction_registry.json"
)


def clear_interaction_registry_cache() -> None:
    """Drop cached registry JSON so the next read picks up file changes."""
    load_interaction_registry_seed.cache_clear()


@lru_cache(maxsize=1)
def load_interaction_registry_seed() -> Dict[str, List[Dict[str, Any]]]:
    """Load optional seed payload from JSON (used only when seeding an empty DB)."""
    if not _REGISTRY_PATH.is_file():
        return {"filter_keys": [], "mappings": []}
    raw = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    return {
        "filter_keys": list(raw.get("filter_keys") or []),
        "mappings": list(raw.get("mappings") or []),
    }


def default_filter_keys() -> List[Dict[str, Any]]:
    return list(load_interaction_registry_seed().get("filter_keys") or [])


def default_audit_interaction_filter_mapping_rows() -> List[Dict[str, Any]]:
    return list(load_interaction_registry_seed().get("mappings") or [])


def seed_filter_key_defaults_by_key() -> Dict[str, Dict[str, Any]]:
    return {str(item["key"]): dict(item) for item in default_filter_keys() if item.get("key")}
