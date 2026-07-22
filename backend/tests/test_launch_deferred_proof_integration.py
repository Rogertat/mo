"""Release 5A — Launch deferred proof wiring integration tests."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.heal.verification_status import VERIFIED, VERIFYING
from core.platform.launch.heal_executor import LaunchHealExecutor
from core.proof.adapters import build_launch_proof_request, maybe_schedule_deferred_launch_proof
from core.proof.persistence import InMemoryProofStore


def test_launch_deferred_proof_policy_requires_request_and_flags(monkeypatch):
    from core.heal.launch import proof_policy

    monkeypatch.setattr(proof_policy, "env_heal_proof_enabled", lambda: True)
    monkeypatch.setattr(proof_policy, "env_launch_heal_proof_enabled", lambda: True)

    assert proof_policy.launch_deferred_proof_enabled(proof_requested=False) is False
    assert proof_policy.launch_deferred_proof_enabled(proof_requested=True) is True

    monkeypatch.setattr(proof_policy, "env_launch_heal_proof_enabled", lambda: False)
    assert proof_policy.launch_deferred_proof_enabled(proof_requested=True) is False


def test_build_launch_proof_request_uses_row_source_url():
    req = build_launch_proof_request(
        implementation_id="impl_99",
        config_id=42,
        project_id=7,
        heal_context={
            "row_keys": ["https://example.com/page::Selection::dropdown_menu_tracking::0"],
            "scenario_ids": ["dropdown_menu_tracking"],
            "scoped_project_data": {"project_domain_url": "https://root.example/"},
        },
        heal_rows=[
            {
                "scenario_id": "dropdown_menu_tracking",
                "interaction_filter_key": "dropdown",
                "expected_contract": {"datalayer_event_name": "dropdownInteraction"},
            }
        ],
        completion={"correlation_id": "corr-123"},
    )
    assert req.heal_url == "https://root.example/"
    assert req.implementation_id == "impl_99"
    assert req.row_keys == ["https://example.com/page::Selection::dropdown_menu_tracking::0"]
    assert req.correlation_id == "corr-123"
    proof_row = req.expected_contract["rows"][0]
    assert proof_row["row_key"] == "https://example.com/page::Selection::dropdown_menu_tracking::0"
    assert proof_row["datalayer_event_name"] == "dropdownInteraction"


def test_append_adobe_heal_history_defaults_to_published_unverified():
    from core.heal.launch.core.history import append_adobe_heal_history

    class _Cfg:
        id = 1
        auto_tag_schema_details = json.dumps({"adobe_heal_history": []})

    config = _Cfg()
    append_adobe_heal_history(
        config,
        "adobe_impl_status",
        {"heal_context": {"row_keys": ["key1"]}, "deploy_status": "completed"},
        completed=True,
    )
    schema = json.loads(config.auto_tag_schema_details)
    assert schema["adobe_heal_history"][0]["heal_manifest"]["status"] == "published_unverified"


def test_maybe_schedule_deferred_launch_proof_marks_verifying(monkeypatch):
    store = InMemoryProofStore()
    scheduled: list = []

    monkeypatch.setattr(
        "core.proof.adapters.mark_verifying",
        lambda request, store=None: {"verification_status": VERIFYING},
    )
    monkeypatch.setattr(
        "core.proof.adapters.schedule_proof",
        lambda request, **kwargs: scheduled.append(request.heal_url) or "job_1",
    )
    monkeypatch.setattr(
        "core.heal.launch.proof_policy.launch_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )
    monkeypatch.setattr(
        "env_defaults.env_heal_proof_rollback_on_fail",
        lambda: False,
    )

    job_id = maybe_schedule_deferred_launch_proof(
        implementation_id="impl_1",
        config_id=10,
        project_id=1,
        heal_context={"proof_requested": True, "row_keys": ["r1"]},
        heal_rows=[{"row_key": "r1", "source_url": "https://example.com/cta"}],
        completion={},
    )
    assert job_id == "job_1"
    assert scheduled == ["https://example.com/cta"]


def test_launch_executor_schedules_deferred_proof_after_publish(monkeypatch):
    calls = {"schedule": 0}

    async def fake_execute_implementation(implementation_id, impl_req, config_id):
        return {"status": "completed"}

    monkeypatch.setattr(
        "core.deploy.orchestrator.execute_implementation",
        fake_execute_implementation,
    )
    monkeypatch.setattr(
        "core.heal.launch.proof_policy.launch_deferred_proof_enabled",
        lambda *, proof_requested: proof_requested,
    )

    def _schedule(**kwargs):
        calls["schedule"] += 1
        return "job_deferred"

    monkeypatch.setattr(
        "core.proof.adapters.maybe_schedule_deferred_launch_proof",
        _schedule,
    )
    monkeypatch.setattr(
        "core.platform.launch.heal_executor._load_completion_details",
        lambda config_id: {"verification_status": VERIFYING},
    )
    monkeypatch.setattr(
        "core.heal.launch.core.history.load_adobe_manifest_from_config",
        lambda config, impl_id: {"heal_id": impl_id},
    )
    monkeypatch.setattr(
        "core.governance.activity_log.log_activity_for_actor",
        lambda *a, **k: None,
    )

    impl_req = SimpleNamespace(
        credentials=SimpleNamespace(),
        xdr_config={"goals": []},
        heal_context={
            "scenario_ids": ["s1"],
            "proof_requested": True,
            "heal_rows": [{"row_key": "r1", "source_url": "https://example.com/"}],
        },
        existing_property_id="PR99",
        healed_by_email=None,
        healed_by_user_id=None,
    )

    result = asyncio.run(
        LaunchHealExecutor().execute_async(
            [{"row_key": "r1", "source_url": "https://example.com/"}],
            {
                "config_id": 42,
                "implementation_id": "launch_impl_42",
                "project_id": 7,
                "implementation_request": impl_req,
                "heal_context": {
                    "scenario_ids": ["s1"],
                    "proof_requested": True,
                },
                "skip_activity_log": True,
                "skip_proof": True,
            },
        )
    )

    assert calls["schedule"] == 1
    assert result["proof_job_id"] == "job_deferred"
    assert result["verification_status"] == "VERIFYING"
    assert result["manifest"]["status"] == "verifying"


def test_launch_executor_skips_deferred_when_proof_not_requested(monkeypatch):
    calls = {"schedule": 0}

    async def fake_execute_implementation(implementation_id, impl_req, config_id):
        return {"status": "completed"}

    monkeypatch.setattr(
        "core.deploy.orchestrator.execute_implementation",
        fake_execute_implementation,
    )

    def _schedule(**kwargs):
        calls["schedule"] += 1
        return "job_deferred"

    monkeypatch.setattr(
        "core.proof.adapters.maybe_schedule_deferred_launch_proof",
        _schedule,
    )
    monkeypatch.setattr(
        "core.platform.launch.heal_executor._load_completion_details",
        lambda config_id: {},
    )
    monkeypatch.setattr(
        "core.heal.launch.core.history.load_adobe_manifest_from_config",
        lambda config, impl_id: {"heal_id": impl_id},
    )
    monkeypatch.setattr(
        "core.governance.activity_log.log_activity_for_actor",
        lambda *a, **k: None,
    )

    impl_req = SimpleNamespace(
        credentials=SimpleNamespace(),
        xdr_config={"goals": []},
        heal_context={"scenario_ids": ["s1"], "heal_rows": [{"row_key": "r1"}]},
        existing_property_id="PR99",
        healed_by_email=None,
        healed_by_user_id=None,
    )

    result = asyncio.run(
        LaunchHealExecutor().execute_async(
            [{"row_key": "r1"}],
            {
                "config_id": 42,
                "implementation_id": "launch_impl_42",
                "project_id": 7,
                "implementation_request": impl_req,
                "heal_context": {"scenario_ids": ["s1"]},
                "skip_activity_log": True,
                "skip_proof": True,
            },
        )
    )

    assert calls["schedule"] == 0
    assert "proof_job_id" not in result
    assert result["manifest"]["status"] == "published_unverified"
