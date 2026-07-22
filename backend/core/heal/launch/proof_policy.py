"""Launch deferred heal proof rollout controls (Release 5A).

Deferred proof runs after publish via ``schedule_proof`` (Release 4). It stays
OFF until both the master and Launch kill switches are enabled and the client
requests proof via ``proof_requested`` / ``auto_verify`` intent.
"""

from __future__ import annotations

from env_defaults import env_heal_proof_enabled, env_launch_heal_proof_enabled


def launch_deferred_proof_enabled(*, proof_requested: bool = False) -> bool:
    """True when a Launch heal should enqueue deferred runtime proof after publish."""
    if not proof_requested:
        return False
    if not env_heal_proof_enabled():
        return False
    return env_launch_heal_proof_enabled()
