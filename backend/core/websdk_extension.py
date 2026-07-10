"""Web SDK (alloy) extension install via Reactor — payload/parse helpers (WBS 2.1).

Builds the install of the **Adobe Experience Platform Web SDK** (alloy) extension on
a Launch property, configured with the datastream id from the cloud setup (1.5).
Pure helpers here are unit-tested; the HTTP call lives in
``AutotagService.install_websdk_extension`` (mirrors ``_create_launch_extension``)
and is exercised via a mocked Reactor transport. ``RealTagsClient.install_websdk_extension``
delegates to it.

Reactor writes are NOT fired live in this phase — there is no designated throwaway
test property, and the 25 visible properties are live client production.
"""

from __future__ import annotations

import json
from typing import Any, Dict

ALLOY_PACKAGE_NAME = "adobe-alloy"
ALLOY_DELEGATE_DESCRIPTOR = "adobe-alloy::extensionConfiguration::config"
WEBSDK_EXTENSION_DISPLAY_NAME = "Adobe Experience Platform Web SDK"
EXTENSION_PACKAGES_PATH = "extension_packages"


def build_websdk_extension_settings(datastream_id: str, org_id: str) -> Dict[str, Any]:
    """Alloy ``instances`` settings binding the datastream across environments."""
    ds = str(datastream_id or "")
    return {
        "instances": [
            {
                "name": "alloy",
                "edgeConfigId": ds,
                "stagingEdgeConfigId": ds,
                "developmentEdgeConfigId": ds,
                "orgId": str(org_id or ""),
            }
        ]
    }


def build_websdk_extension_payload(package_id: str, settings: Dict[str, Any]) -> Dict[str, Any]:
    """POST body for ``/properties/{id}/extensions`` (alloy)."""
    return {
        "data": {
            "type": "extensions",
            "attributes": {
                "delegate_descriptor_id": ALLOY_DELEGATE_DESCRIPTOR,
                "revision": False,
                "settings": json.dumps(settings),
            },
            "relationships": {
                "extension_package": {
                    "data": {"id": package_id, "type": "extension_packages"},
                }
            },
        }
    }


def find_extension_package_id(body: Any, name: str = ALLOY_PACKAGE_NAME) -> str:
    """Resolve the alloy extension package id from a ``GET /extension_packages`` body."""
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return ""
    target = str(name or "").strip().lower()
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        if str(attrs.get("name") or "").strip().lower() == target and row.get("id"):
            return str(row["id"])
    return ""


def extract_extension_id(body: Any) -> str:
    """Pull the created extension id from a POST response."""
    if not isinstance(body, dict):
        return ""
    data = body.get("data")
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id"):
        return str(data[0]["id"])
    if body.get("id"):
        return str(body["id"])
    return ""


def find_installed_extension_id(
    body: Any, delegate_descriptor_id: str = ALLOY_DELEGATE_DESCRIPTOR
) -> str:
    """Find an already-installed alloy extension id from a property's extensions list."""
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return ""
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        if str(attrs.get("delegate_descriptor_id") or "") == delegate_descriptor_id and row.get("id"):
            return str(row["id"])
    return ""


DEFAULT_ALLOY_INSTANCE_NAME = "alloy"


def find_alloy_instance_name(body: Any, extension_id: str = "") -> str:
    """Pull the alloy SDK instance name from a property's extensions listing.

    The send-event action's ``instanceName`` must match the instance configured in the alloy
    extension settings (live sample: ``"instanceName":"alloy"``). Matches the row by
    ``extension_id`` when given, else by the alloy delegate/name; falls back to ``"alloy"``
    (the name our own installer writes in ``build_websdk_extension_settings``).
    """
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return DEFAULT_ALLOY_INSTANCE_NAME
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        is_target = (
            (extension_id and str(row.get("id") or "") == str(extension_id))
            or str(attrs.get("delegate_descriptor_id") or "") == ALLOY_DELEGATE_DESCRIPTOR
            or str(attrs.get("name") or "").strip().lower() == ALLOY_PACKAGE_NAME
        )
        if not is_target:
            continue
        try:
            settings = json.loads(attrs.get("settings") or "{}")
        except (TypeError, ValueError):
            continue
        instances = settings.get("instances") if isinstance(settings, dict) else None
        if isinstance(instances, list) and instances and isinstance(instances[0], dict):
            name = str(instances[0].get("name") or "").strip()
            if name:
                return name
    return DEFAULT_ALLOY_INSTANCE_NAME


CORE_EXTENSION_NAME = "core"


def find_core_extension_id(body: Any) -> str:
    """Find the Core extension id on a property — Core owns the click / page-load events that
    trigger Web SDK rules (B1). Matches by name ``core`` or a ``core::`` delegate descriptor."""
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return ""
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        name = str(attrs.get("name") or "").strip().lower()
        delegate = str(attrs.get("delegate_descriptor_id") or "")
        if (name == CORE_EXTENSION_NAME or delegate.startswith("core::")) and row.get("id"):
            return str(row["id"])
    return ""
