"""Config-driven AEP IDs (WBS 0.4).

The deploy reads the AEP **sandbox name** and **datastream ID** from saved config
(``auto_tag_schema_details``), never from code. Placeholders are returned when a
real value is absent, so the mock flow runs end-to-end today; at cutover the real
datastream ID is written into config — a **value swap, not a code change**.

``resolve_sandbox_name`` reproduces the precedence the deploy orchestrator already
uses inline (``core.deploy.orchestrator.execute_implementation``: ``x_sandbox_name`` ->
``sandbox_name`` -> env default -> ``"prod"``) so it can replace that logic without
changing behaviour.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from core.platform.aep_websdk.aep_client import MOCK_DATASTREAM_ID

# A datastream ID that is intentionally NOT a real Adobe Edge Config ID, so the
# deploy/banner can detect "no real datastream bound yet".
PLACEHOLDER_DATASTREAM_ID = MOCK_DATASTREAM_ID


def _first_non_blank(config: Any, *keys: str) -> str:
    if not isinstance(config, dict):
        return ""
    for key in keys:
        value = config.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def resolve_sandbox_name(config: Dict[str, Any]) -> str:
    """AEP sandbox: config ``x_sandbox_name``/``sandbox_name`` -> env default -> ``'prod'``."""
    from env_defaults import env_aep_sandbox_name

    return (
        _first_non_blank(config, "x_sandbox_name", "sandbox_name")
        or env_aep_sandbox_name().strip()
        or "prod"
    )


def resolve_datastream_id(
    config: Dict[str, Any], *, placeholder: str = PLACEHOLDER_DATASTREAM_ID
) -> str:
    """Datastream (Edge Config) ID from config, falling back to a placeholder."""
    return (
        _first_non_blank(config, "datastream_id", "datastreamId", "edge_config_id", "edgeConfigId")
        or placeholder
    )


def is_placeholder_datastream_id(value: Optional[str]) -> bool:
    """True when ``value`` is empty or the known placeholder (i.e. not a real ID)."""
    text = str(value or "").strip()
    return (not text) or text == PLACEHOLDER_DATASTREAM_ID


def has_real_datastream_id(config: Dict[str, Any]) -> bool:
    """True only when config carries a real (non-placeholder) datastream ID."""
    return not is_placeholder_datastream_id(resolve_datastream_id(config))


def resolve_aep_schema_id(
    schema_details: Dict[str, Any],
    completion_details: Any = None,
) -> str:
    """XDM schema id for heal data elements — saved connect form or prior deploy manifest."""
    direct = _first_non_blank(schema_details, "aep_schema_id", "schema_id")
    if direct:
        return direct
    if isinstance(completion_details, dict):
        return _first_non_blank(completion_details, "schema_id")
    return ""


def resolve_aep_schema_version(
    schema_details: Dict[str, Any],
    completion_details: Any = None,
    *,
    default: str = "1.0",
) -> str:
    """XDM schema version paired with ``resolve_aep_schema_id`` (Reactor requires both)."""
    version = _first_non_blank(schema_details, "aep_schema_version", "schema_version")
    if version:
        return version
    if isinstance(completion_details, dict):
        version = _first_non_blank(completion_details, "schema_version")
        if version:
            return version
    return default


def resolve_aep_schema_binding(
    schema_details: Dict[str, Any],
    completion_details: Any = None,
) -> Dict[str, str]:
    """Return ``{id, version}`` for alloy XDM data elements — empty id when unknown."""
    schema_id = resolve_aep_schema_id(schema_details, completion_details)
    if not schema_id:
        return {"id": "", "version": "1.0"}
    return {
        "id": schema_id,
        "version": resolve_aep_schema_version(schema_details, completion_details),
    }


def resolve_aep_dataset_id(
    schema_details: Dict[str, Any],
    completion_details: Any = None,
) -> str:
    """Web Event dataset id from saved config or a prior deploy manifest."""
    direct = _first_non_blank(schema_details, "aep_dataset_id", "dataset_id")
    if direct:
        return direct
    if isinstance(completion_details, dict):
        return _first_non_blank(completion_details, "dataset_id", "aep_dataset_id")
    return ""


AEP_CONNECT_PERSISTED_KEYS = (
    "aep_schema_id",
    "aep_schema_version",
    "aep_schema_title",
    "aep_dataset_id",
    "aep_dataset_name",
    "aep_tenant",
)


def merge_aep_connect_persisted_fields(
    existing_schema: Dict[str, Any],
    incoming_schema: Dict[str, Any],
) -> Dict[str, Any]:
    """Keep saved AEP cloud ids when the configure form omits them on re-save."""
    merged = dict(incoming_schema or {})
    for key in AEP_CONNECT_PERSISTED_KEYS:
        if str(merged.get(key) or "").strip():
            continue
        preserved = str((existing_schema or {}).get(key) or "").strip()
        if preserved:
            merged[key] = preserved
    return merged


def resolve_aep_cloud_binding(
    schema_details: Dict[str, Any],
    completion_details: Any = None,
) -> Dict[str, str]:
    """Schema + dataset ids saved by connect Save Configuration (for idempotent reprovision)."""
    binding = resolve_aep_schema_binding(schema_details, completion_details)
    binding["dataset_id"] = resolve_aep_dataset_id(schema_details, completion_details)
    binding["title"] = _first_non_blank(schema_details, "aep_schema_title", "schema_title")
    binding["tenant"] = _first_non_blank(schema_details, "aep_tenant", "tenant_id")
    binding["dataset_name"] = _first_non_blank(
        schema_details, "aep_dataset_name", "dataset_name"
    )
    return binding
