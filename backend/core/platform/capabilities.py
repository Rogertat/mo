"""Honest platform capability flags (architecture §1 / §11).

Flags must match what production routes actually execute today.
Update when Step 2.3–2.5 wrappers and Step 3.2–3.3 wiring land.
"""

from __future__ import annotations

from typing import Dict, TypedDict

from core.platform.ids import (
    CANONICAL_PLATFORM_IDS,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
    require_platform_id,
)


class PlatformCapabilities(TypedDict):
    audit: bool
    heal: bool
    deploy: bool
    proof: bool
    rollback: bool


# Honest matrix — GTM proof false until Step 3.2; AEP heal/proof/rollback
# false until production route wiring (Step 2.5 / 3.3).
_CAPABILITIES: Dict[str, PlatformCapabilities] = {
    PLATFORM_LAUNCH: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "proof": True,
        "rollback": True,
    },
    PLATFORM_GTM: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "proof": False,  # not in heal loop until Step 3.2
        "rollback": True,
    },
    PLATFORM_AEP_WEBSDK: {
        "audit": True,
        "heal": False,  # AepHealOrchestrator built, not production-wired
        "deploy": True,
        "proof": False,  # built, not in unified heal loop yet
        "rollback": False,
    },
}


def get_capabilities(platform_id: str) -> PlatformCapabilities:
    """Return capability flags for a platform (aliases accepted)."""
    pid = require_platform_id(platform_id)
    return dict(_CAPABILITIES[pid])  # type: ignore[return-value]


def all_capabilities() -> Dict[str, PlatformCapabilities]:
    return {pid: dict(_CAPABILITIES[pid]) for pid in sorted(CANONICAL_PLATFORM_IDS)}  # type: ignore[misc]


def supports(platform_id: str, capability: str) -> bool:
    caps = get_capabilities(normalize_platform_id(platform_id))
    return bool(caps.get(capability, False))
