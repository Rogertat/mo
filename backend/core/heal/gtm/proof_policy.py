"""GTM deferred heal proof rollout controls (Release 5C)."""

from __future__ import annotations

from env_defaults import env_gtm_heal_proof_enabled, env_heal_proof_enabled


def gtm_deferred_proof_enabled(*, proof_requested: bool = False) -> bool:
    """True when a GTM heal should enqueue deferred runtime proof after publish."""
    if not proof_requested:
        return False
    if not env_heal_proof_enabled():
        return False
    return env_gtm_heal_proof_enabled()
