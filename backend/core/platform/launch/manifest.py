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


def record_rule_components(
    manifest: Dict[str, Any],
    rule_id: str,
    rule_name: str,
    components: List[Dict[str, Any]],
    *,
    updated: bool = False,
    scenario_id: Optional[str] = None,
) -> None:
    """Module 14 — store the deployed rule component chain on the heal manifest."""
    bucket_name = "updated" if updated else "created"
    bucket = manifest.setdefault(bucket_name, {}).setdefault("rules", [])
    entry: Dict[str, Any] = {
        "id": str(rule_id or "").strip(),
        "name": str(rule_name or "").strip(),
        "components": list(components or []),
    }
    if scenario_id:
        entry["scenario_id"] = str(scenario_id)
    if not entry["id"] or not entry["name"]:
        return

    for index, item in enumerate(bucket):
        if item.get("id") == entry["id"]:
            bucket[index] = {**item, **entry}
            return
    bucket.append(entry)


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

    def is_global_entity(item: Dict[str, Any]) -> bool:
        if item.get("is_global"):
            return True
        return "|Global|" in str(item.get("name") or "")

    def keep_entity(item: Dict[str, Any]) -> bool:
        if is_global_entity(item) and not include_base:
            return False
        sid = str(item.get("scenario_id") or "").strip().lower()
        if not scenario_filter:
            return True
        if sid and sid in scenario_filter:
            return True
        return not is_global_entity(item)

    created = out.setdefault("created", {})
    created["rules"] = [item for item in created.get("rules", []) if keep_entity(item)]
    created["data_elements"] = [
        item for item in created.get("data_elements", []) if keep_entity(item)
    ]
    return out


def compact_adobe_manifest_for_storage(manifest: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Drop bulky rule component payloads before persisting manifest JSON."""
    if not isinstance(manifest, dict):
        return {}
    out = deepcopy(manifest)
    for bucket_name in ("created", "updated"):
        bucket = out.get(bucket_name)
        if not isinstance(bucket, dict):
            continue
        rules = bucket.get("rules")
        if isinstance(rules, list):
            bucket["rules"] = [
                {key: value for key, value in item.items() if key != "components"}
                for item in rules
                if isinstance(item, dict)
            ]
    return out


def compact_completion_details_for_storage(details: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Shrink completion_details so large heal deploys fit database columns."""
    if not isinstance(details, dict):
        return {}
    out = deepcopy(details)
    if "deploy_manifest" in out:
        out["deploy_manifest"] = compact_adobe_manifest_for_storage(out.get("deploy_manifest"))
    return out


def manifest_rollback_resource_ids(
    created: Dict[str, List[Dict[str, str]]],
) -> Dict[str, List[str]]:
    """Convert manifest created entities into Launch resource id buckets."""
    out: Dict[str, List[str]] = {"rules": [], "data_elements": [], "extensions": []}
    for resource_type in ("rules", "data_elements"):
        for item in created.get(resource_type) or []:
            resource_id = str(item.get("id") or "").strip()
            if resource_id:
                out[resource_type].append(resource_id)
    return out
