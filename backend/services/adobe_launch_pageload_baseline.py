"""Detect existing Adobe Launch pageload baseline rules (skip duplicate global rule)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from services.adobe_launch_rule_components import (
    PAGE_BEACON_TYPE,
    inspect_rule_send_beacon_structure,
)

# Exact rule names created by product flows (case-insensitive match).
GLOBAL_PAGELOAD_RULE_NAMES = frozenset(
    {
        "global page load",
        "global page view",
        "page view rule using api",
    }
)

# Rule names containing these phrases are treated as global pageload rules.
GLOBAL_PAGELOAD_RULE_NAME_PHRASES = (
    "global page load",
    "global page view",
)


def normalize_rule_name(rule_name: str) -> str:
    return " ".join(str(rule_name or "").strip().lower().split())


def rule_name_indicates_global_pageload(rule_name: str) -> bool:
    """True when the Launch rule name matches a known global pageload rule."""
    normalized = normalize_rule_name(rule_name)
    if not normalized:
        return False
    if normalized in GLOBAL_PAGELOAD_RULE_NAMES:
        return True
    return any(phrase in normalized for phrase in GLOBAL_PAGELOAD_RULE_NAME_PHRASES)


def components_include_page_send_beacon(components: List[Dict[str, Any]]) -> bool:
    """True when rule components include Send Beacon with type=page (s.t baseline)."""
    inspection = inspect_rule_send_beacon_structure(components)
    if not inspection.get("has_send_beacon"):
        return False
    settings = inspection.get("send_beacon_settings") or {}
    if not isinstance(settings, dict):
        return False
    return str(settings.get("type") or "").strip().lower() == PAGE_BEACON_TYPE


def rule_is_global_pageload_candidate(rule: Dict[str, Any]) -> bool:
    """Cheap pre-filter before fetching rule components."""
    attrs = rule.get("attributes") if isinstance(rule.get("attributes"), dict) else {}
    name = str(attrs.get("name") or "").strip()
    if rule_name_indicates_global_pageload(name):
        return True
    normalized = normalize_rule_name(name)
    if "page" in normalized and ("load" in normalized or "view" in normalized):
        return True
    return False


def resolve_skip_global_rule_from_property_rules(
    rules: Iterable[Dict[str, Any]],
    components_by_rule_id: Dict[str, List[Dict[str, Any]]],
) -> bool:
    """
    Return True when the property already has a pageload baseline and heal deploy
    must not create another global page rule.

    Baseline signals (any one is sufficient):
      - Known global pageload rule name
      - Any rule with Send Beacon action type=page
    """
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        attrs = rule.get("attributes") if isinstance(rule.get("attributes"), dict) else {}
        rule_name = str(attrs.get("name") or "").strip()
        if rule_name_indicates_global_pageload(rule_name):
            return True

        rule_id = str(rule.get("id") or "").strip()
        if not rule_id:
            continue
        components = components_by_rule_id.get(rule_id) or []
        if components_include_page_send_beacon(components):
            return True

    return False


def rule_manifest_is_global_pageload(rule_name: str) -> bool:
    """Whether a rule should be flagged is_global on the heal deploy manifest."""
    return rule_name_indicates_global_pageload(rule_name)
