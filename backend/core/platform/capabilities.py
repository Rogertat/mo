"""Honest platform capability flags (architecture §1 / §11).

Flags must match what production routes actually execute today.

``proof: True`` means a registry ``IProofDriver`` exists and can be invoked
(opt-in via ``run_proof`` / ``auto_verify``, or a dedicated endpoint such as
``/aep/heal-runtime-proof``). It does **not** mean heal routes run proof
inline by default — propagation delay can false-FAIL a good deploy, so
AEP/GTM/Launch trigger-implementation paths keep ``skip_proof=True`` unless
the caller opts in.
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
    rollback: bool


# Honest matrix — AEP heal/proof/rollback wired in Step 3.3 (plugin path).
# publish=True means registry IPublishService is wired (Step 2.6 P3); production
# heals still publish inside executors with HealOrchestrator skip_publish=True.
_CAPABILITIES: Dict[str, PlatformCapabilities] = {
    PLATFORM_LAUNCH: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "publish": True,
        "proof": True,
        "rollback": True,
    },
    PLATFORM_GTM: {
        "audit": True,
        "heal": True,
        "deploy": True,
        "publish": True,
        "proof": True,  # GtmProofDriver available; opt-in via run_proof/auto_verify
        "rollback": True,
    },
    PLATFORM_AEP_WEBSDK: {
        "audit": True,
        "heal": True,  # Step 3.3 — HealOrchestrator → AepHealExecutor
        "deploy": True,
        "publish": True,
        "proof": True,  # AepProofDriver available; default is /aep/heal-runtime-proof (not inline)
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
