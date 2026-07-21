"""Release 5B — AEP deferred proof wiring integration tests."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from core.heal.verification_status import VERIFYING
from core.platform.aep_websdk.plugin_heal_executor import AepHealExecutor
from core.proof.adapters import build_aep_proof_request, maybe_schedule_deferred_aep_proof


def test_aep_deferred_proof_policy_requires_request_and_flags(monkeypatch):
    from core.heal.aep import proof_policy

    monkeypatch.setattr(proof_policy, "env_heal_proof_enabled", lambda: True)
    monkeypatch.setattr(proof_policy, "env_aep_heal_proof_enabled", lambda: True)

    assert proof_policy.aep_deferred_proof_enabled(proof_requested=False) is False
    assert proof_policy.aep_deferred_proof_enabled(proof_requested=True) is True

    monkeypatch.setattr(proof_policy, "env_aep_heal_proof_enabled", lambda: False)
    assert proof_policy.aep_deferred_proof_enabled(proof_requested=True) is False


def test_build_aep_proof_request_uses_completion_and_correlation():
    completion = {
        "flow": "aep_websdk_heal",
        "heal_url": "https://example.com/page",
        "correlation_id": "corr-99",
        "heal_plan": {"fixes": [{"scenario_id": "aep_button_click_tracking"}], "scenario_ids": ["aep_button_click_tracking"]},
    }
    req = build_aep_proof_request(
        implementation_id="aep_impl_1",
        config_id=10,
        project_id=1,
        heal_context={"scenario_ids": ["aep_button_click_tracking"], "row_keys": ["r1"]},
        completion=completion,
    )
    assert req.heal_url == "https://example.com/page"
    assert req.correlation_id == "corr-99"
    assert req.expected_contract["flow"] == "aep_websdk_heal"
    assert req.platform == "aep_websdk"


def test_maybe_schedule_deferred_aep_proof_enqueues(monkeypatch):
    scheduled: list = []

    monkeypatch.setattr(
        "core.proof.adapters.mark_verifying",
        lambda request, store=None: {"verification_status": VERIFYING},
    )
    monkeypatch.setattr(
        "core.proof.adapters.schedule_proof",
        lambda request, **kwargs: scheduled.append(request.heal_url) or "job_aep",
    )
    monkeypatch.setattr(
        "core.heal.aep.proof_policy.aep_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )
    monkeypatch.setattr(
        "env_defaults.env_heal_proof_rollback_on_fail",
        lambda: False,
    )

    job_id = maybe_schedule_deferred_aep_proof(
        implementation_id="aep_impl_1",
        config_id=10,
        project_id=1,
        heal_context={"proof_requested": True, "row_keys": ["r1"]},
        completion={
            "flow": "aep_websdk_heal",
            "heal_url": "https://example.com/sub",
            "correlation_id": "corr-1",
            "heal_plan": {"fixes": [{}]},
        },
    )
    assert job_id == "job_aep"
    assert scheduled == ["https://example.com/sub"]


def test_aep_executor_schedules_deferred_proof_after_publish(monkeypatch):
    calls = {"schedule": 0}

    async def _fake_impl(implementation_id, request, config_id):
        return {"status": "completed"}

    monkeypatch.setattr(
        "core.deploy.orchestrator.execute_implementation",
        _fake_impl,
    )
    monkeypatch.setattr(
        "core.heal.aep.proof_policy.aep_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )

    def _schedule(**kwargs):
        calls["schedule"] += 1
        return "job_deferred_aep"

    monkeypatch.setattr(
        "core.proof.adapters.maybe_schedule_deferred_aep_proof",
        _schedule,
    )
    monkeypatch.setattr(
        "core.platform.aep_websdk.plugin_heal_executor._load_completion_details",
        lambda config_id: {
            "flow": "aep_websdk_heal",
            "verification_status": VERIFYING,
            "heal_url": "https://site.example/sub",
            "correlation_id": "c1",
            "heal_plan": {"fixes": [{}]},
            "aep_heal_manifest": {"created": [], "platform": "aep_websdk"},
        },
    )
    monkeypatch.setattr(
        "core.governance.activity_log.log_activity_for_actor",
        lambda *a, **k: None,
    )

    impl_req = SimpleNamespace(
        credentials=SimpleNamespace(),
        xdr_config={"aep_websdk_heal": "aep web sdk heal", "project_domain_url": "https://site.example"},
        heal_context={"scenario_ids": ["aep_button_click_tracking"], "proof_requested": True},
        existing_property_id="PR123",
        healed_by_email=None,
        healed_by_user_id=None,
    )

    result = asyncio.run(
        AepHealExecutor().execute_async(
            [],
            {
                "config_id": 42,
                "implementation_id": "aep_impl_42",
                "project_id": 7,
                "implementation_request": impl_req,
                "heal_context": {"scenario_ids": ["aep_button_click_tracking"], "proof_requested": True},
                "skip_activity_log": True,
                "skip_proof": True,
            },
        )
    )

    assert calls["schedule"] == 1
    assert result["proof_job_id"] == "job_deferred_aep"
    assert result["verification_status"] == "VERIFYING"
    assert result["manifest"]["status"] == "verifying"


def test_maybe_schedule_skips_without_heal_url(monkeypatch):
    monkeypatch.setattr(
        "core.heal.aep.proof_policy.aep_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )
    job_id = maybe_schedule_deferred_aep_proof(
        implementation_id="aep_impl_1",
        config_id=10,
        project_id=1,
        heal_context={"proof_requested": True},
        completion={"flow": "aep_websdk_heal", "heal_plan": {"fixes": [{}]}},
        project_details={"project_domain_url": ""},
    )
    assert job_id is None
