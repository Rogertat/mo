"""Unified heal re-check proof rollout controls (Release 6)."""

from __future__ import annotations

from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)
from env_defaults import (
    env_aep_heal_proof_enabled,
    env_aep_heal_recheck_enabled,
    env_gtm_heal_proof_enabled,
    env_heal_proof_enabled,
    env_heal_recheck_proof_enabled,
    env_launch_heal_proof_enabled,
)


def heal_recheck_proof_enabled(*, platform: str) -> bool:
    """True when re-check should run interaction proof instead of presence scan."""
    canonical = normalize_platform_id(platform)

    # Legacy AEP-only alias (pre-Release 6 scheduled branch).
    if canonical == PLATFORM_AEP_WEBSDK and env_aep_heal_recheck_enabled():
        return True

    if not env_heal_recheck_proof_enabled():
        return False
    if not env_heal_proof_enabled():
        return False
    if canonical == PLATFORM_LAUNCH:
        return env_launch_heal_proof_enabled()
    if canonical == PLATFORM_GTM:
        return env_gtm_heal_proof_enabled()
    if canonical == PLATFORM_AEP_WEBSDK:
        return env_aep_heal_proof_enabled()
    return False


__all__ = ["heal_recheck_proof_enabled"]
