"""Heal deploy manifest helpers and Launch resource comparison utilities."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from core.heal.launch.deploy.constants import LAUNCH_LIBRARY_RESOURCE_TYPES

logger = logging.getLogger(__name__)

__all__ = [
    "collect_deploy_run_resource_ids",
    "collect_heal_publish_resource_ids",
    "ensure_launch_resource_enabled_for_heal",
    "heal_manifest_has_publishable_changes",
    "launch_data_element_config_matches",
    "launch_working_copy_is_dirty",
    "manifest_created_resource_ids",
    "manifest_deploy_resource_ids",
    "merge_launch_library_resource_ids",
    "normalize_launch_settings_value",
    "resolve_heal_library_publish_resource_ids",
]


def collect_heal_publish_resource_ids(
    deploy_manifest: Optional[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Return Launch resource ids recorded as created or updated on the heal manifest.

    This is the mutation/rollback tracking set only. Full library publish scope
    must use ``resolve_heal_library_publish_resource_ids`` so reused dependencies
    (e.g. unchanged data elements) are included.
    """
    return manifest_deploy_resource_ids(deploy_manifest)


def resolve_heal_library_publish_resource_ids(
    deploy_manifest: Optional[Dict[str, Any]] = None,
    deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, List[str]]:
    """Resolve heal-scoped Launch resource ids for a library publish.

    Unions manifest ``created`` / ``updated`` / ``required`` ids with any
    additional heal-scoped ``deploy_resource_ids``. ``required`` holds reused
    (unchanged) dependencies that must ship in the library but are not rolled
    back. Does not expand to property-wide dirty resources.
    """
    if isinstance(deploy_manifest, dict):
        return merge_launch_library_resource_ids(
            manifest_deploy_resource_ids(
                deploy_manifest,
                buckets=("created", "updated", "required"),
            ),
            deploy_resource_ids,
        )
    return merge_launch_library_resource_ids(deploy_resource_ids)


def heal_manifest_has_publishable_changes(
    deploy_manifest: Optional[Dict[str, Any]],
) -> bool:
    """True when the heal deploy manifest recorded created or updated Launch resources."""
    resource_ids = collect_heal_publish_resource_ids(deploy_manifest)
    return any(resource_ids.get(resource_type) for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES)


def collect_deploy_run_resource_ids(
    rules_results: List[Dict[str, Any]],
    data_element_results: List[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Collect Launch resource ids returned by the current deploy run."""
    rule_ids: List[str] = []
    for rule in rules_results:
        if not isinstance(rule, dict):
            continue
        rule_id = str(rule.get("id") or "").strip()
        if rule_id:
            rule_ids.append(rule_id)

    data_element_ids: List[str] = []
    for element in data_element_results:
        if not isinstance(element, dict):
            continue
        element_data = element.get("data") if isinstance(element.get("data"), dict) else element
        element_id = str((element_data or {}).get("id") or "").strip()
        if element_id:
            data_element_ids.append(element_id)

    return {
        "rules": rule_ids,
        "data_elements": data_element_ids,
        "extensions": [],
    }


def manifest_created_resource_ids(
    deploy_manifest: Optional[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Collect Launch resource ids recorded on the heal deploy manifest."""
    return manifest_deploy_resource_ids(deploy_manifest, buckets=("created",))


def manifest_deploy_resource_ids(
    deploy_manifest: Optional[Dict[str, Any]],
    *,
    buckets: tuple[str, ...] = ("created", "updated"),
) -> Dict[str, List[str]]:
    """Collect Launch resource ids from heal deploy manifest buckets."""
    resources: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    if not isinstance(deploy_manifest, dict):
        return resources
    for bucket_name in buckets:
        bucket = deploy_manifest.get(bucket_name) or {}
        # Include extensions: settings patches (linkInternalFilters,
        # dataLayerName) must ride the heal library to reach the runtime.
        for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES:
            for item in bucket.get(resource_type) or []:
                if not isinstance(item, dict):
                    continue
                resource_id = str(item.get("id") or "").strip()
                if resource_id:
                    resources[resource_type].append(resource_id)
    return resources


def normalize_launch_settings_value(value: Any) -> str:
    """Return a canonical JSON string for comparing Launch resource settings."""
    if value is None:
        return ""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return ""
        try:
            parsed = json.loads(text)
            return json.dumps(parsed, sort_keys=True, separators=(",", ":"))
        except json.JSONDecodeError:
            return text
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        return str(value).strip()


def launch_data_element_config_matches(
    existing_attrs: Dict[str, Any],
    desired_settings: Any,
    *,
    delegate_descriptor_id: str,
) -> bool:
    """True when an existing data element already matches the heal deploy configuration."""
    existing_delegate = str(existing_attrs.get("delegate_descriptor_id") or "").strip()
    if existing_delegate != str(delegate_descriptor_id or "").strip():
        return False
    existing_settings = normalize_launch_settings_value(existing_attrs.get("settings"))
    desired_settings_normalized = normalize_launch_settings_value(desired_settings)
    return existing_settings == desired_settings_normalized


def launch_working_copy_is_dirty(resource_data: Dict[str, Any]) -> bool:
    """True when a Launch working copy has unpublished local edits."""
    attrs = resource_data.get("attributes") or {}
    return attrs.get("dirty") is True


def _launch_working_copy_id(resource_data: Dict[str, Any]) -> str:
    """Return the origin (head) id for a Launch resource, falling back to ``id``."""
    resource_id = str(resource_data.get("id") or "").strip()
    origin_rel = (resource_data.get("relationships") or {}).get("origin") or {}
    origin_data = origin_rel.get("data") if isinstance(origin_rel.get("data"), dict) else {}
    origin_id = str(origin_data.get("id") or "").strip()
    return origin_id or resource_id


async def ensure_launch_resource_enabled_for_heal(
    service: Any,
    client: Any,
    headers: Dict[str, str],
    resource_type: str,
    resource_data: Dict[str, Any],
) -> Tuple[Dict[str, Any], bool]:
    """Force-enable a Launch rule or data element working copy for heal create/reuse.

    Patches the origin (head) id when a revision snapshot is passed in. Treats any
    value other than explicit ``True`` as needing enable — Adobe may omit or ignore
    ``enabled`` on create, and co-publish revise otherwise publishes disabled rules.
    """
    if resource_type not in {"rules", "data_elements"}:
        return resource_data, False

    resource_id = _launch_working_copy_id(resource_data)
    if not resource_id:
        return resource_data, False

    attrs = resource_data.get("attributes") or {}
    if attrs.get("enabled") is True and str(resource_data.get("id") or "").strip() == resource_id:
        return resource_data, False

    resource_name = str(attrs.get("name") or "").strip()
    patch_payload = {
        "data": {
            "id": resource_id,
            "type": resource_type,
            "attributes": {"enabled": True},
        }
    }
    response = await service._reactor_request(
        client,
        "PATCH",
        f"{service.base_url}/{resource_type}/{resource_id}",
        json=patch_payload,
        headers=headers,
    )
    if response.status_code not in (200, 201):
        logger.warning(
            "Failed to enable Launch %s '%s' (%s): %s",
            resource_type,
            resource_name,
            resource_id,
            response.text,
        )
        return resource_data, False

    logger.info(
        "Enabled Launch %s '%s' (%s) for heal create/reuse.",
        resource_type,
        resource_name,
        resource_id,
    )
    body = response.json()
    updated = (body or {}).get("data") or resource_data
    return updated, True


def merge_launch_library_resource_ids(
    *sources: Optional[Dict[str, List[str]]],
) -> Dict[str, List[str]]:
    """Merge Launch resource id lists from deploy results and heal deploy manifest."""
    merged: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    seen: Dict[str, set[str]] = {key: set() for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    for source in sources:
        if not isinstance(source, dict):
            continue
        for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES:
            for resource_id in source.get(resource_type) or []:
                normalized_id = str(resource_id or "").strip()
                if not normalized_id or normalized_id in seen[resource_type]:
                    continue
                seen[resource_type].add(normalized_id)
                merged[resource_type].append(normalized_id)
    return merged
