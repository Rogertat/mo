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
