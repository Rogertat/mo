"""Honest platform capability flags (architecture §1 / §11).

Flags must match what production routes actually execute today.

``proof: True`` means a registry ``IProofDriver`` exists and can be invoked
(opt-in via ``run_proof`` / ``auto_verify``, or a dedicated endpoint such as
``/aep/heal-runtime-proof``). It does **not** mean heal routes run proof
inline by default — propagation delay can false-FAIL a good deploy, so
AEP/GTM/Launch trigger-implementation paths keep ``skip_proof=True`` unless
the caller opts in.

Production closed loop (Phase 4):
- ``proof_deferred`` — executor schedules a deferred proof job after publish
- ``proof_inline`` — HealOrchestrator / plugins may still run synchronous prove
  for tests or explicit opt-in (not the production trigger default)
- ``rollback_on_proof_fail`` — capability exists; gated by
  ``HEAL_PROOF_ROLLBACK_ON_FAIL`` (default off)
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
    publish: bool
    proof: bool
    proof_deferred: bool
    proof_inline: bool
    rollback: bool
    rollback_on_proof_fail: bool


# Honest matrix — production heals prove via deferred jobs, not inline.
_CAPABILITIES: Dict[str, PlatformCapabilities] = {
    PLATFORM_LAUNCH: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "publish": True,
        "proof": True,
        "proof_deferred": True,
        "proof_inline": True,  # available for tests / explicit opt-in only
        "rollback": True,
        "rollback_on_proof_fail": True,
    },
    PLATFORM_GTM: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "publish": True,
        "proof": True,
        "proof_deferred": True,
        "proof_inline": True,
        "rollback": True,
        "rollback_on_proof_fail": True,
    },
    PLATFORM_AEP_WEBSDK: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "publish": True,
        "proof": True,
        "proof_deferred": True,
        "proof_inline": True,
        "rollback": True,
        "rollback_on_proof_fail": True,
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
