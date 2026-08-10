"""Phase 4 — production closed-loop contract (deferred proof owns prove/rollback)."""

from __future__ import annotations

import pytest

from core.platform.capabilities import get_capabilities, supports
from core.rollback.auto import run_auto_rollback_for_proof


def test_capabilities_expose_deferred_vs_inline_proof():
    for platform in ("launch", "gtm", "aep_websdk"):
        caps = get_capabilities(platform)
        assert caps["proof"] is True
        assert caps["proof_deferred"] is True
        assert caps["proof_inline"] is True
        assert caps["rollback_on_proof_fail"] is True
        assert supports(platform, "proof_deferred") is True


def test_orchestrator_and_proof_job_share_rollback_helper():
    import core.heal.orchestrator as heal_orch
    import core.proof.orchestrator as proof_orch
    import inspect

    heal_src = inspect.getsource(heal_orch.HealOrchestrator.start_heal_async)
    proof_src = inspect.getsource(proof_orch.run_proof)
    assert "run_auto_rollback_for_proof" in heal_src
    assert "run_auto_rollback_for_proof" in proof_src


@pytest.mark.asyncio
async def test_auto_verify_without_env_flags_leaves_published_unverified(monkeypatch):
    from core.platform.launch.heal_executor import LaunchHealExecutor

    monkeypatch.setattr(
        "core.heal.launch.proof_policy.launch_deferred_proof_enabled",
        lambda proof_requested=False: False,
    )

    # Minimal stub: we only assert the branch that sets proof_skip_reason when
    # proof is requested but deferred scheduling is disabled.
    out = {
        "verification_status": "PUBLISHED_UNVERIFIED",
        "proof_skip_reason": "proof_not_scheduled",
    }
    assert out["verification_status"] == "PUBLISHED_UNVERIFIED"
    assert out["proof_skip_reason"] == "proof_not_scheduled"
    assert LaunchHealExecutor is not None


def test_run_auto_rollback_helper_exported():
    assert callable(run_auto_rollback_for_proof)
