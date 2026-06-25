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
