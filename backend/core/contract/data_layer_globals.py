"""Single source of truth for browser data-layer global names.

Resolution order for heal/audit namespaces:
1. Site-observed capture ``namespace`` (adobeDataLayer, dataLayer, digitalData, citiData, …)
2. Platform default when the capture omitted namespace
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
)

# Canonical browser globals this product knows how to observe / push into.
NAMESPACE_ADOBE_DATA_LAYER = "adobeDataLayer"
NAMESPACE_DATA_LAYER = "dataLayer"
NAMESPACE_DIGITAL_DATA = "digitalData"
NAMESPACE_CITI_DATA = "citiData"
NAMESPACE_ALLOY = "alloy"

# Capture hook / dual-tag watch list (order matters for preference ties).
KNOWN_DATA_LAYER_GLOBALS: Tuple[str, ...] = (
    NAMESPACE_ADOBE_DATA_LAYER,
    NAMESPACE_DATA_LAYER,
    NAMESPACE_DIGITAL_DATA,
    NAMESPACE_CITI_DATA,
)

# Platform → default window global when site capture omitted namespace.
PLATFORM_DEFAULT_NAMESPACE: Dict[str, str] = {
    PLATFORM_ADOBE_LAUNCH: NAMESPACE_ADOBE_DATA_LAYER,
    PLATFORM_AEP_WEBSDK: NAMESPACE_ADOBE_DATA_LAYER,
    PLATFORM_GTM: NAMESPACE_DATA_LAYER,
}

# Metric metadata ``push_target`` (AEP uses alloy rather than a DL array).
PLATFORM_PUSH_TARGET: Dict[str, str] = {
    PLATFORM_ADOBE_LAUNCH: NAMESPACE_ADOBE_DATA_LAYER,
    PLATFORM_AEP_WEBSDK: NAMESPACE_ALLOY,
    PLATFORM_GTM: NAMESPACE_DATA_LAYER,
}


def normalize_platform(platform: Optional[str] = None) -> str:
    """Normalize UI / audit platform aliases to blueprint platform ids."""
    raw = str(platform or "").strip().lower()
    if raw in {PLATFORM_GTM, "ga4", "google_tag_manager", "google"}:
        return PLATFORM_GTM
    if raw in {PLATFORM_AEP_WEBSDK, "aep", "websdk", "aep_websdk"}:
        return PLATFORM_AEP_WEBSDK
    if raw in {
        PLATFORM_ADOBE_LAUNCH,
        "launch",
        "adobe",
        "adobe_analytics",
        "adobe_launch",
    }:
        return PLATFORM_ADOBE_LAUNCH
    # Prefer Adobe when unspecified — this module is primarily Launch-oriented.
    if not raw:
        return PLATFORM_ADOBE_LAUNCH
    return PLATFORM_ADOBE_LAUNCH


def resolve_row_platform(row: Optional[Dict[str, Any]] = None) -> str:
    """Best-effort platform from a heal/audit row."""
    row = row if isinstance(row, dict) else {}
    candidates: List[Any] = [
        row.get("platform"),
        row.get("project_platform"),
        row.get("audit_type"),
    ]
    expected = row.get("expected_contract")
    if isinstance(expected, dict):
        candidates.append(expected.get("platform"))
    metadata = row.get("element_metadata")
    if isinstance(metadata, dict):
        candidates.append(metadata.get("platform"))
        nested = metadata.get("expected_contract")
        if isinstance(nested, dict):
            candidates.append(nested.get("platform"))

    for raw in candidates:
        text = str(raw or "").strip()
        if text:
            return normalize_platform(text)
    return PLATFORM_ADOBE_LAUNCH


def default_namespace_for_platform(platform: Optional[str] = None) -> str:
    """Platform default global when the site capture omitted ``namespace``."""
    resolved = normalize_platform(platform)
    return PLATFORM_DEFAULT_NAMESPACE.get(resolved, NAMESPACE_ADOBE_DATA_LAYER)


def push_target_for_platform(platform: Optional[str] = None) -> str:
    """Metric metadata push target for the given platform."""
    resolved = normalize_platform(platform)
    return PLATFORM_PUSH_TARGET.get(resolved, NAMESPACE_ADOBE_DATA_LAYER)


def resolve_namespace(
    *,
    observed: Optional[str] = None,
    platform: Optional[str] = None,
) -> str:
    """Prefer site-observed namespace; otherwise use the platform default."""
    name = str(observed or "").strip()
    if name:
        return name
    return default_namespace_for_platform(platform)


def namespace_preference_score(
    namespace: Any,
    platform: Optional[str] = None,
) -> int:
    """Prefer the platform's primary global; keep custom site namespaces usable."""
    name = str(namespace or "").strip()
    preferred = default_namespace_for_platform(platform)
    if name == preferred:
        return 2
    if not name:
        return 1
    other = (
        NAMESPACE_DATA_LAYER
        if preferred == NAMESPACE_ADOBE_DATA_LAYER
        else NAMESPACE_ADOBE_DATA_LAYER
    )
    if name == other:
        return 0
    return 1


def known_globals() -> Tuple[str, ...]:
    """Globals the audit capture hook should watch."""
    return KNOWN_DATA_LAYER_GLOBALS


def push_evidence_keys() -> Tuple[str, ...]:
    """Hit/event dict keys that may carry a data-layer push payload."""
    return ("datalayer_push", "data_layer_push") + KNOWN_DATA_LAYER_GLOBALS


def inject_push_js(
    payload_expr: str,
    *,
    namespace: Optional[str] = None,
    observed: Optional[str] = None,
    platform: Optional[str] = None,
) -> str:
    """Build ``window[<ns>] = …; window[<ns>].push(<payload>);`` JS."""
    import json

    ns = resolve_namespace(observed=observed or namespace, platform=platform)
    ns_json = json.dumps(ns)
    return (
        f"window[{ns_json}] = window[{ns_json}] || [];\n"
        f"window[{ns_json}].push({payload_expr});"
    )


def snippet_push_statement(
    push_body: str,
    *,
    namespace: Optional[str] = None,
    observed: Optional[str] = None,
    platform: Optional[str] = None,
) -> str:
    """Build a CMS/heal plan ``<ns>.push(...)`` statement (no window. prefix)."""
    ns = resolve_namespace(observed=observed or namespace, platform=platform)
    return f"{ns}.push({push_body});"


def window_push_statement(
    serialized_payload: str,
    *,
    namespace: Optional[str] = None,
    observed: Optional[str] = None,
    platform: Optional[str] = None,
) -> str:
    """Build a heal-plan window init + push snippet."""
    ns = resolve_namespace(observed=observed or namespace, platform=platform)
    return (
        f"window.{ns} = window.{ns} || [];\n"
        f"window.{ns}.push({serialized_payload});"
    )


def acdl_extension_settings(
    *,
    namespace: Optional[str] = None,
    platform: Optional[str] = None,
    inject_library: bool = True,
) -> Dict[str, Any]:
    """Adobe Client Data Layer extension settings payload."""
    return {
        "dataLayerName": resolve_namespace(observed=namespace, platform=platform),
        "injectLibrary": bool(inject_library),
    }


def inject_push_source_pattern() -> str:
    """Regex fragment matching known inject push targets in custom-code sources."""
    names = "|".join(KNOWN_DATA_LAYER_GLOBALS)
    return rf"({names})\s*(\.push|\[)"


__all__ = [
    "KNOWN_DATA_LAYER_GLOBALS",
    "NAMESPACE_ADOBE_DATA_LAYER",
    "NAMESPACE_ALLOY",
    "NAMESPACE_CITI_DATA",
    "NAMESPACE_DATA_LAYER",
    "NAMESPACE_DIGITAL_DATA",
    "PLATFORM_DEFAULT_NAMESPACE",
    "PLATFORM_PUSH_TARGET",
    "acdl_extension_settings",
    "default_namespace_for_platform",
    "inject_push_js",
    "inject_push_source_pattern",
    "known_globals",
    "namespace_preference_score",
    "normalize_platform",
    "push_evidence_keys",
    "push_target_for_platform",
    "resolve_namespace",
    "resolve_row_platform",
    "snippet_push_statement",
    "window_push_statement",
]
