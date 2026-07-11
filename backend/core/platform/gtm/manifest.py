"""Track GTM entities created/updated during Auto Heal deploy for rollback."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional


def new_deploy_manifest(
    *,
    issue_types: Optional[List[str]] = None,
    categories: Optional[List[str]] = None,
    deploy_all_goals: bool = False,
    event_names: Optional[List[str]] = None,
    row_keys: Optional[List[str]] = None,
    healed_by_email: Optional[str] = None,
    healed_by_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "heal_context": {
            "issue_types": list(issue_types or []),
            "categories": list(categories or []),
            "deploy_all_goals": bool(deploy_all_goals),
            "row_keys": list(row_keys or []),
        },
        "event_names": list(event_names or []),
        "created": {"tags": [], "triggers": [], "variables": []},
        "updated": {"tags": [], "triggers": [], "variables": []},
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
    event_name: Optional[str] = None,
    is_base: bool = False,
    datalayer_path: Optional[str] = None,
) -> None:
    entry: Dict[str, Any] = {
        "id": str(entity_id or "").strip(),
        "name": str(name or "").strip(),
    }
    if event_name:
        entry["event_name"] = str(event_name)
    if is_base:
        entry["is_base"] = True
    if datalayer_path:
        entry["datalayer_path"] = str(datalayer_path)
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
    event_name: Optional[str] = None,
    is_base: bool = False,
) -> None:
    entry: Dict[str, Any] = {
        "id": str(entity_id or "").strip(),
        "name": str(name or "").strip(),
    }
    if event_name:
        entry["event_name"] = str(event_name)
    if is_base:
        entry["is_base"] = True
    if not entry["id"] or not entry["name"]:
        return
    bucket = manifest.setdefault("updated", {}).setdefault(entity_type, [])
    if not any(item.get("id") == entry["id"] for item in bucket):
        bucket.append(entry)


def filter_manifest_for_rollback(
    manifest: Dict[str, Any],
    *,
    event_names: Optional[List[str]] = None,
    include_base: bool = False,
) -> Dict[str, Any]:
    """Return a shallow copy of manifest limited to entities safe to delete."""
    out = deepcopy(manifest)
    event_filter = {str(e).strip().lower() for e in (event_names or []) if str(e).strip()}

    def keep_entity(item: Dict[str, Any]) -> bool:
        if item.get("is_base") and not include_base:
            return False
        ev = str(item.get("event_name") or "").strip().lower()
        if ev == "all_pages" and not include_base:
            return False
        if not event_filter:
            return True
        if ev and ev in event_filter:
            return True
        return False

    for entity_type in ("tags", "triggers", "variables"):
        created = out.get("created", {}).get(entity_type, [])
        out.setdefault("created", {})[entity_type] = [
            item for item in created if keep_entity(item)
        ]
    return out
