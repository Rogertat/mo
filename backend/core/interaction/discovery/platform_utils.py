"""Platform helpers for discovery + blueprint lookup."""

from __future__ import annotations

from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
)
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK as CANONICAL_AEP,
    PLATFORM_GTM as CANONICAL_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)


def audit_type_to_platform(audit_type: str) -> str:
    """Map audit_type / platform alias to blueprint storage platform key.

    Blueprints still key Launch as ``adobe_launch`` (legacy). Canonical registry
    ids use ``launch`` via ``normalize_platform_id``.
    """
    canonical = normalize_platform_id(audit_type or "launch")
    if canonical == CANONICAL_GTM:
        return PLATFORM_GTM
    if canonical == CANONICAL_AEP:
        return PLATFORM_AEP_WEBSDK
    if canonical == PLATFORM_LAUNCH:
        return PLATFORM_ADOBE_LAUNCH
    # Unknown: preserve prior default (Launch blueprint key).
    return PLATFORM_ADOBE_LAUNCH


def prescriptive_probe_context(
    discovery_mode: str,
    audit_type: str,
) -> tuple[bool, str]:
    """Return (prescriptive_mode, platform) for interaction probes."""
    from core.interaction.discovery.discovery_engine import normalize_discovery_mode

    try:
        prescriptive = normalize_discovery_mode(discovery_mode) == "prescriptive"
    except ValueError:
        prescriptive = False
    return prescriptive, audit_type_to_platform(audit_type)
