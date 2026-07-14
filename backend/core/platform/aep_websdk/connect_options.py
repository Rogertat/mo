"""Parse helpers for the AEP connect-form auto-fetch endpoints.

The "Connect with AEP Web SDK" dialog auto-fetches, so the user selects instead of typing:
  * **XDM schemas** (+ the tenant id) from the Platform Schema Registry — a data element
    REQUIRES a real ``schema {id, version}`` binding (live-verified 2026-07-04: an empty
    schema block 409s ``invalid-settings``).
  * **Environments** of the chosen Launch property — a property can have several same-stage
    environments (the test property has three dev envs) and the publish must pin the exact
    one the site's embed snippet loads.
  * **Datastreams** from the Edge metadata list API
    (``GET edge.adobe.io/.../datastreams/records/``) — friendly name + id, matching the
    Data Collection UI. The property's alloy extension still exposes per-environment
    ``edgeConfigId`` values via ``parse_websdk_setup`` (legacy / deploy).

Pure parsers only (unit-tested); the HTTP calls live in
``core.platform.aep_websdk.configure_client``.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from core.platform.aep_websdk.extension import ALLOY_DELEGATE_DESCRIPTOR, ALLOY_PACKAGE_NAME

# The Schema Registry list form (id + title only) — full ``xed`` bodies are huge.
SCHEMA_LIST_ACCEPT = "application/vnd.adobe.xed-id+json"


def parse_xdm_schema_binding_from_settings(settings_raw: Any) -> Dict[str, str]:
    """Extract ``{id, version}`` from an alloy XDM-object data element settings JSON."""
    try:
        if isinstance(settings_raw, str):
            settings = json.loads(settings_raw or "{}")
        elif isinstance(settings_raw, dict):
            settings = settings_raw
        else:
            return {}
    except (TypeError, ValueError):
        return {}
    schema = settings.get("schema") if isinstance(settings, dict) else None
    if not isinstance(schema, dict):
        return {}
    schema_id = str(schema.get("id") or "").strip()
    if not schema_id:
        return {}
    version = str(schema.get("version") or "1.0").strip() or "1.0"
    return {"id": schema_id, "version": version}


def parse_tenant_schemas(body: Any) -> List[Dict[str, str]]:
    """``GET schemaregistry/tenant/schemas`` (xed-id) -> ``[{id, title, version}]``."""
    results = body.get("results") if isinstance(body, dict) else None
    rows: List[Dict[str, str]] = []
    for item in results or []:
        if not isinstance(item, dict):
            continue
        schema_id = str(item.get("$id") or item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not schema_id:
            continue
        rows.append({
            "id": schema_id,
            "title": title or schema_id,
            "version": str(item.get("version") or "1.0"),
        })
    return rows


def next_schemas_page_start(body: Any) -> str:
    """Pagination token from a Schema Registry list response (``_page.next``), or ``""``."""
    page = body.get("_page") if isinstance(body, dict) else None
    if isinstance(page, dict):
        nxt = page.get("next")
        if nxt is not None and str(nxt).strip():
            return str(nxt).strip()
    return ""


def parse_property_environments(body: Any) -> List[Dict[str, str]]:
    """Reactor ``GET /properties/{id}/environments`` -> ``[{id, stage, name, archive}]``.

    ``archive`` is the built library filename (e.g. ``launch-…-development.min.js``) — the
    ONLY reliable way for a user to recognize which environment their site's snippet loads.
    """
    rows = body.get("data") if isinstance(body, dict) else None
    out: List[Dict[str, str]] = []
    for row in rows or []:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        attrs = row.get("attributes") or {}
        out.append({
            "id": str(row["id"]),
            "stage": str(attrs.get("stage") or "").strip(),
            "name": str(attrs.get("name") or "").strip(),
            "archive": str(attrs.get("library_name") or "").strip(),
        })
    return out


def parse_websdk_setup(extensions_body: Any) -> Dict[str, Any]:
    """Reactor ``GET /properties/{id}/extensions`` -> the property's Web SDK (alloy) setup.

    Returns ``{installed, extension_id, instance_name, datastreams: [{scope, id}]}`` where
    ``datastreams`` maps the alloy instance's per-environment ``edgeConfigId`` values
    (production=``edgeConfigId``, development/staging fall back to it when unset).
    """
    empty: Dict[str, Any] = {
        "installed": False, "extension_id": "", "instance_name": "alloy", "datastreams": [],
    }
    rows = extensions_body.get("data") if isinstance(extensions_body, dict) else None
    if not isinstance(rows, list):
        return empty
    for row in rows:
        if not isinstance(row, dict):
            continue
        attrs = row.get("attributes") or {}
        is_alloy = (
            str(attrs.get("delegate_descriptor_id") or "") == ALLOY_DELEGATE_DESCRIPTOR
            or str(attrs.get("name") or "").strip().lower() == ALLOY_PACKAGE_NAME
        )
        if not is_alloy or not row.get("id"):
            continue
        try:
            settings = json.loads(attrs.get("settings") or "{}")
        except (TypeError, ValueError):
            settings = {}
        instances = settings.get("instances") if isinstance(settings, dict) else None
        instance = instances[0] if isinstance(instances, list) and instances and isinstance(instances[0], dict) else {}
        prod = str(instance.get("edgeConfigId") or "").strip()
        datastreams = []
        for scope, key in (
            ("development", "developmentEdgeConfigId"),
            ("staging", "stagingEdgeConfigId"),
            ("production", "edgeConfigId"),
        ):
            ds = str(instance.get(key) or "").strip() or (prod if scope != "production" else "")
            if ds:
                datastreams.append({"scope": scope, "id": ds})
        return {
            "installed": True,
            "extension_id": str(row["id"]),
            "instance_name": str(instance.get("name") or "").strip() or "alloy",
            "datastreams": datastreams,
        }
    return empty
