"""Track Adobe Launch entities created during Auto Heal deploy for rollback."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional


def new_adobe_deploy_manifest(
    *,
    issue_types: Optional[List[str]] = None,
    categories: Optional[List[str]] = None,
    deploy_all_goals: bool = False,
    scenario_ids: Optional[List[str]] = None,
    row_keys: Optional[List[str]] = None,
    property_id: Optional[str] = None,
    healed_by_email: Optional[str] = None,
    healed_by_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "heal_context": {
            "issue_types": list(issue_types or []),
            "categories": list(categories or []),
            "deploy_all_goals": bool(deploy_all_goals),
            "scenario_ids": list(scenario_ids or []),
            "row_keys": list(row_keys or []),
        },
        "property_id": str(property_id or "").strip() or None,
        "created": {"rules": [], "data_elements": []},
        "updated": {"rules": [], "data_elements": []},
        "rolled_back": False,
        "rolled_back_at": None,
        "healed_by_email": healed_by_email,
        "healed_by_user_id": healed_by_user_id,
    }


def record_created(
    manifest: Dict[str, Any],
    entity_type: str,
    entity_id: str,
    name: str,
    *,
    is_global: bool = False,
    scenario_id: Optional[str] = None,
) -> None:
    entry: Dict[str, Any] = {
        "id": str(entity_id or "").strip(),
        "name": str(name or "").strip(),
    }
    if is_global:
        entry["is_global"] = True
    if scenario_id:
        entry["scenario_id"] = str(scenario_id)
    if not entry["id"] or not entry["name"]:
        return
    bucket = manifest.setdefault("created", {}).setdefault(entity_type, [])
    if not any(item.get("id") == entry["id"] for item in bucket):
        bucket.append(entry)


def record_updated(
    manifest: Dict[str, Any],
    entity_type: str,
    entity_id: str,
    name: str,
    *,
    is_global: bool = False,
    scenario_id: Optional[str] = None,
) -> None:
    entry: Dict[str, Any] = {
        "id": str(entity_id or "").strip(),
        "name": str(name or "").strip(),
    }
    if is_global:
        entry["is_global"] = True
    if scenario_id:
        entry["scenario_id"] = str(scenario_id)
    if not entry["id"] or not entry["name"]:
        return
    bucket = manifest.setdefault("updated", {}).setdefault(entity_type, [])
    if not any(item.get("id") == entry["id"] for item in bucket):
        bucket.append(entry)


def filter_manifest_for_rollback(
    manifest: Dict[str, Any],
    *,
    scenario_ids: Optional[List[str]] = None,
    include_base: bool = False,
) -> Dict[str, Any]:
    """Return a shallow copy limited to entities safe to delete on rollback."""
    out = deepcopy(manifest)
    scenario_filter = {str(s).strip().lower() for s in (scenario_ids or []) if str(s).strip()}

    def keep_rule(item: Dict[str, Any]) -> bool:
        if item.get("is_global") and not include_base:
            return False
        sid = str(item.get("scenario_id") or "").strip().lower()
        if not scenario_filter:
            return True
        if sid and sid in scenario_filter:
            return True
        return not item.get("is_global")

    created_rules = out.get("created", {}).get("rules", [])
    out.setdefault("created", {})["rules"] = [
        item for item in created_rules if keep_rule(item)
    ]

    # Data elements are always heal-scoped when created during a heal deploy.
    return out
