"""Phase 4 — fix-one / preview / rollback, built behind mocks (WBS 4.1–4.3).

Pure helpers over the EXISTING Adobe deploy manifest
(``services.adobe_deploy_manifest`` shape: ``created/updated -> {rules, data_elements}``
with ``{id, name}`` entries). Live Reactor writes are DEFERRED — every executor
here takes an injectable callable so tests use a mock and no live deletes/creates
fire. The live rollback path remains ``adobe_rollback_service.execute_adobe_rollback``.

  * 4.1 ``select_manifest_entity`` / ``scope_fix_to_entity`` / ``apply_single_fix``
        — target exactly ONE rule or data element.
  * 4.2 ``diff_manifests`` / ``build_fix_preview`` — dry-run diff before applying.
  * 4.3 ``plan_rollback`` / ``execute_mock_rollback`` — reuse the manifest rollback
        helpers; mock-execute the deletes.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from core.platform.launch.manifest import (
    filter_manifest_for_rollback,
    manifest_rollback_resource_ids,
)

logger = logging.getLogger(__name__)

ENTITY_TYPES = ("rules", "data_elements")


class FixTargetError(ValueError):
    """Raised when a single-fix target can't be uniquely resolved."""


def _created_items(manifest: Dict[str, Any], entity_type: str) -> List[Dict[str, Any]]:
    created = manifest.get("created")
    if isinstance(created, list):
        from core.heal.manifest import as_nested_buckets

        nested = as_nested_buckets(manifest, field="created", platform="launch")
        return list(nested.get(entity_type) or [])
    return list((created or {}).get(entity_type) or [])


# --------------------------------------------------------------------------- #
# 4.1 — scope a fix to ONE entity
# --------------------------------------------------------------------------- #
def select_manifest_entity(
    manifest: Dict[str, Any],
    *,
    entity_type: str,
    entity_id: Optional[str] = None,
    entity_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the single created entity matching ``entity_id`` or ``entity_name``.

    Raises FixTargetError when no selector is given, nothing matches, or the match
    is ambiguous (more than one) — so a "fix one issue" can never silently fan out.
    """
    if entity_type not in ENTITY_TYPES:
        raise FixTargetError(f"Unknown entity_type '{entity_type}' (expected one of {ENTITY_TYPES})")
    if not entity_id and not entity_name:
        raise FixTargetError("Provide entity_id or entity_name to target a single fix")

    items = _created_items(manifest, entity_type)
    matches: List[Dict[str, Any]] = []
    for it in items:
        if entity_id and str(it.get("id") or "") == str(entity_id):
            matches.append(it)
        elif entity_name and str(it.get("name") or "") == str(entity_name):
            matches.append(it)

    selector = entity_id or entity_name
    if not matches:
        raise FixTargetError(f"No {entity_type} matching '{selector}' in the manifest")
    if len(matches) > 1:
        raise FixTargetError(f"Ambiguous target: {len(matches)} {entity_type} match '{selector}'")
    return matches[0]


def scope_fix_to_entity(
    manifest: Dict[str, Any],
    *,
    entity_type: str,
    entity_id: Optional[str] = None,
    entity_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a manifest scoped to exactly the one targeted entity."""
    entity = select_manifest_entity(
        manifest, entity_type=entity_type, entity_id=entity_id, entity_name=entity_name
    )
    other = "data_elements" if entity_type == "rules" else "rules"
    scoped_manifest = {
        **{k: v for k, v in manifest.items() if k not in ("created", "updated")},
        "created": {entity_type: [entity], other: []},
    }
    return {"entity_type": entity_type, "entity": entity, "scoped_manifest": scoped_manifest}


# applier(entity_type, entity) -> bool (True when re-applied)
Applier = Callable[[str, Dict[str, Any]], bool]


def apply_single_fix(scope: Dict[str, Any], *, applier: Applier) -> Dict[str, Any]:
    """Apply the scoped one-entity fix via an injectable applier (live deferred)."""
    entity_type = scope["entity_type"]
    entity = scope["entity"]
    try:
        applied = bool(applier(entity_type, entity))
    except Exception as exc:  # noqa: BLE001 - surface the failure, don't raise
        logger.warning("[deploy-fix] apply failed for %s %s: %s", entity_type, entity.get("id"), exc)
        return {"applied": False, "entity_type": entity_type, "entity": entity, "error": str(exc)}
    return {"applied": applied, "entity_type": entity_type, "entity": entity, "error": None}


# --------------------------------------------------------------------------- #
# 4.2 — preview / dry-run diff
# --------------------------------------------------------------------------- #
def _index_by_id(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {str(it.get("id")): it for it in items if it.get("id")}


def diff_manifests(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    """Dry-run diff of created entities between two manifest states (by id)."""
    out: Dict[str, Any] = {"added": {}, "removed": {}, "unchanged": {}, "total_changes": 0}
    for entity_type in ENTITY_TYPES:
        b = _index_by_id(_created_items(before, entity_type))
        a = _index_by_id(_created_items(after, entity_type))
        added = [a[k] for k in a.keys() - b.keys()]
        removed = [b[k] for k in b.keys() - a.keys()]
        unchanged = [a[k] for k in a.keys() & b.keys()]
        out["added"][entity_type] = added
        out["removed"][entity_type] = removed
        out["unchanged"][entity_type] = unchanged
        out["total_changes"] += len(added) + len(removed)
    return out


def build_fix_preview(scope: Dict[str, Any]) -> Dict[str, Any]:
    """Preview (no writes) of what applying a single-entity fix would do."""
    entity_type = scope["entity_type"]
    entity = scope["entity"]
    ref = {"id": entity.get("id"), "name": entity.get("name")}
    return {
        "action": "recreate",
        "entity_type": entity_type,
        "would_delete": [ref],
        "would_recreate": [{"name": entity.get("name")}],
        "changes": 1,
    }


# --------------------------------------------------------------------------- #
# 4.3 — rollback plan + mock execute (reuses existing manifest helpers)
# --------------------------------------------------------------------------- #
def plan_rollback(
    manifest: Dict[str, Any],
    *,
    scenario_ids: Optional[List[str]] = None,
    include_base: bool = False,
) -> Dict[str, List[str]]:
    """Resource ids that a rollback would delete (reuses the existing helpers)."""
    filtered = filter_manifest_for_rollback(
        manifest, scenario_ids=scenario_ids, include_base=include_base
    )
    return manifest_rollback_resource_ids(filtered.get("created") or {})


# deleter(resource_type, resource_id) -> bool
Deleter = Callable[[str, str], bool]


def execute_mock_rollback(plan: Dict[str, List[str]], *, deleter: Deleter) -> Dict[str, Any]:
    """Execute a rollback plan via an injectable deleter (NO live Reactor here).

    Mirrors ``adobe_rollback_service._delete_manifest_entities`` semantics; the
    live path stays ``execute_adobe_rollback``.
    """
    deleted: Dict[str, List[str]] = {"rules": [], "data_elements": []}
    errors: List[str] = []
    for resource_type in ("rules", "data_elements"):
        for resource_id in plan.get(resource_type) or []:
            try:
                ok = bool(deleter(resource_type, resource_id))
            except Exception as exc:  # noqa: BLE001 - one failure must not stop the batch
                errors.append(f"{resource_type} {resource_id}: {exc}")
                continue
            if ok:
                deleted[resource_type].append(resource_id)
            else:
                errors.append(f"{resource_type} {resource_id}: delete failed")
    return {
        "deleted": deleted,
        "errors": errors,
        "deleted_count": len(deleted["rules"]) + len(deleted["data_elements"]),
    }
