"""Unit tests for Launch plugin wrappers (Step 2.3)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pytest

from core.heal.launch.core.gap_resolver import Platform
from core.heal.launch.orchestrator.interaction_heal_orchestrator import (
    HealJobResult,
    HealRowRequest,
    InteractionHealOrchestrator,
    RowOutcome,
)
from core.platform.interfaces import IHealExecutor, IProofDriver, IRollback
from core.platform.launch.heal_executor import LaunchHealExecutor
from core.platform.launch.proof_driver import LaunchProofDriver
from core.platform.launch.rollback_executor import LaunchRollback
from core.platform.registry import PlatformRegistry
from core.proof.runner import ProofReport, RuntimeProofRunner


def test_launch_wrappers_satisfy_protocols():
    assert isinstance(LaunchHealExecutor(), IHealExecutor)
    assert isinstance(LaunchRollback(), IRollback)
    assert isinstance(LaunchProofDriver(), IProofDriver)


def test_registry_launch_uses_concrete_wrappers():
    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("adobe_launch")
    assert isinstance(plugin.heal, LaunchHealExecutor)
    assert isinstance(plugin.rollback, LaunchRollback)
    assert isinstance(plugin.proof, LaunchProofDriver)
    PlatformRegistry.clear_cache()


@dataclass
class _FakeContract:
    platform: str = "adobe_launch"


class _StubOrch(InteractionHealOrchestrator):
    async def execute(self, *, rows, platform, job_id=None, correlation_id=None, proof_driver=None):
        return HealJobResult(
            job_id=job_id or "job-1",
            correlation_id=correlation_id or "corr-1",
            url=rows[0].source_url if rows else "",
            platform=platform,
            rows=[
                RowOutcome(
                    row_key=rows[0].row_key if rows else "",
                    scenario_id=rows[0].scenario_id if rows else "",
                    interaction_filter_key=str(rows[0].interaction_filter_key or ""),
                    gap_code=rows[0].gap_code if rows else "",
                    status="HEALED",
                )
            ]
            if rows
            else [],
        )


def test_launch_heal_executor_delegates():
    executor = LaunchHealExecutor(orchestrator=_StubOrch(deploy_fn=None))
    rows = [
        HealRowRequest(
            row_key="r1",
            scenario_id="s1",
            interaction_filter_key="cta",
            gap_code="MISSING_TRACKING",
            source_url="https://example.com",
            expected_contract=_FakeContract(),
        )
    ]
    result = executor.execute(rows, {"platform": "launch", "job_id": "j1"})
    assert result["job_id"] == "j1"
    assert result["platform"] == "launch"
    assert result["rows"][0]["status"] == "HEALED"


def test_launch_heal_executor_production_path_calls_implement(monkeypatch):
    """Phase 2.6 — config_id + implementation_request routes through execute_implementation."""
    from types import SimpleNamespace

    calls = {}

    async def _fake_impl(implementation_id, request, config_id):
        calls["implementation_id"] = implementation_id
        calls["config_id"] = config_id
        calls["property_id"] = request.existing_property_id

    def _fake_completion(config_id):
        return {"property_id": "PR99", "heal_plan": {"scenario_ids": ["s1"]}}

    monkeypatch.setattr(
        "core.deploy.orchestrator.execute_implementation",
        _fake_impl,
    )
    monkeypatch.setattr(
        "core.platform.launch.heal_executor._load_completion_details",
        _fake_completion,
    )
    monkeypatch.setattr(
        "core.heal.launch.core.history.load_adobe_manifest_from_config",
        lambda *a, **k: {"created": [], "updated": []},
    )

    class _FakeDB:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            return None

        def add(self, *args, **kwargs):
            return None

    import database as database_mod

    monkeypatch.setattr(database_mod, "DatabaseSessionManager", _FakeDB)

    lock_calls = []

    def _release(property_id, implementation_id):
        lock_calls.append((property_id, implementation_id))

    monkeypatch.setattr(
        "core.platform.launch.deploy_lock.release_launch_property_deploy_lock",
        _release,
    )

    impl_req = SimpleNamespace(
        credentials=SimpleNamespace(),
        xdr_config={"goals": []},
        heal_context={"scenario_ids": ["s1"], "heal_rows": [{"row_key": "r1"}]},
        existing_property_id="PR99",
        healed_by_email=None,
        healed_by_user_id=None,
    )

    monkeypatch.setattr(
        "core.governance.activity_log.log_activity_for_actor",
        lambda *a, **k: None,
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
    assert calls["implementation_id"] == "launch_impl_42"
    assert calls["config_id"] == 42
    assert calls["property_id"] == "PR99"
    assert result["status"] == "completed"
    assert result["platform"] == "launch"
    assert result["flow"] == "adobe_launch_heal"
    assert isinstance(result.get("manifest"), dict)
    assert lock_calls == [("PR99", "launch_impl_42")]


def test_launch_route_start_heal_kwargs_omit_legacy_execute():
    """Production Launch route config must not inject legacy_execute (Step 2.6 P1)."""
    from pathlib import Path

    source = Path(__file__).resolve().parents[1].joinpath(
        "controllers", "autotag_controller.py"
    ).read_text(encoding="utf-8")
    assert '"legacy_execute"' not in source
    assert "plugin path (LaunchHealExecutor)" in source
    assert '"implementation_request": implementation_request' in source



def test_launch_rollback_missing_db_skips():
    result = LaunchRollback().revert({"property_id": "PR1"}, {})
    assert result["skipped"] is True
    assert result["reason"] == "missing_db_in_scope"


def test_launch_proof_driver_with_simulated_runner():
    class _SimRunner(RuntimeProofRunner):
        async def run(self, rows, *, url, correlation_id, driver=None, max_attempts=None, retry_delay_s=None):
            report = ProofReport(correlation_id=correlation_id, url=url)
            return report

    driver = LaunchProofDriver(runner=_SimRunner())
    result = asyncio.run(
        driver.verify(
            "https://example.com",
            {"rows": [{"row_key": "r1", "interaction_filter_key": "cta"}], "correlation_id": "c1"},
        )
    )
    assert result["status"] == "passed"
    assert result["correlation_id"] == "c1"
