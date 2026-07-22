"""AEP Web SDK deferred heal proof rollout controls (Release 5B)."""

from __future__ import annotations

from env_defaults import env_aep_heal_proof_enabled, env_heal_proof_enabled


def aep_deferred_proof_enabled(*, proof_requested: bool = False) -> bool:
    """True when an AEP heal should enqueue deferred runtime proof after publish."""
    if not proof_requested:
        return False
    if not env_heal_proof_enabled():
        return False
    return env_aep_heal_proof_enabled()
