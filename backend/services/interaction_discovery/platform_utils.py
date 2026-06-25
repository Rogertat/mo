"""Platform helpers for discovery + blueprint lookup."""

from __future__ import annotations

from services.tracking_blueprint_defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
)


def audit_type_to_platform(audit_type: str) -> str:
    normalized = str(audit_type or "launch").strip().lower()
    if normalized in ("gtm",):
        return PLATFORM_GTM
    if normalized in ("aep_websdk", "aep"):
        return PLATFORM_AEP_WEBSDK
    return PLATFORM_ADOBE_LAUNCH


def prescriptive_probe_context(
    discovery_mode: str,
    audit_type: str,
) -> tuple[bool, str]:
    """Return (prescriptive_mode, platform) for interaction probes."""
    from services.interaction_discovery.discovery_engine import normalize_discovery_mode

    try:
        prescriptive = normalize_discovery_mode(discovery_mode) == "prescriptive"
    except ValueError:
        prescriptive = False
    audit = str(audit_type or "launch").strip().lower()
    if audit == "gtm":
        prescriptive = False
    return prescriptive, audit_type_to_platform(audit_type)
