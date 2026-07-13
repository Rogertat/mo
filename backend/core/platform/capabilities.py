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


# Honest matrix — AEP heal/proof/rollback wired in Step 3.3 (plugin path).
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
        "proof": True,  # Step 3.2 — GtmProofDriver.verify in heal loop
        "rollback": True,
    },
    PLATFORM_AEP_WEBSDK: {
        "audit": True,
        "heal": True,  # Step 3.3 — HealOrchestrator → AepHealExecutor
        "deploy": True,
        "proof": True,  # AepProofDriver in registry + /aep/heal-runtime-proof
        "rollback": True,  # AepRollback + /aep/rollback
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
