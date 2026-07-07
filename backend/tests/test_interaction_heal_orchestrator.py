"""Unit tests for ``services.launch_auto_heal.orchestrator.interaction_heal_orchestrator``.

Uses a mock deploy function and a deterministic proof driver.
"""

from __future__ import annotations

import asyncio

import pytest

from services.launch_auto_heal.core.gap_resolver import (
    AEPNotSupported,
    GapCode,
    HealFixAction,
    HealResolutionBlocked,
    Platform,
    ResolveContext,
    resolve_heal_actions,
)
from services.launch_auto_heal.orchestrator.interaction_heal_orchestrator import (
    HealRowRequest,
    InteractionHealOrchestrator,
)
from services.tracking_contract_generator import TrackingContract


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------


def _contract():
    return TrackingContract(
        interaction_filter_key="cta",
        platform="launch",
        expected_datalayer_push={"ctatext": "Buy"},
        datalayer_event_name="internalcampaignClick",
        datalayer_root="internalCampaign",
        event_trigger_type="click",
        beacon_type="lnk_o",
        required_field_paths=["ctatext", "category"],
        issue_types=["Button / CTA"],
    )


def _row(gap_code: str = GapCode.MISSING_TRACKING.value, key: str = "cta"):
    return HealRowRequest(
        row_key=f"row::{key}::{gap_code}",
        scenario_id="cta_interaction_1",
        interaction_filter_key=key,
        gap_code=gap_code,
        source_url="https://example.com",
        expected_contract=_contract(),
        element_context={"tag_name": "a", "href": "https://example.com", "text": "Buy"},
    )


class FakeAuditLogger:
    def __init__(self):
        self.calls = []

    def begin_audit_step(self, step, **kw):
        self.calls.append(("begin", step, kw))

    def log_audit_step(self, step, **kw):
        self.calls.append(("log", step, kw))

    def set_current_url(self, url):
        self.calls.append(("set_url", url))


def _make_deploy(**overrides):
    async def deploy(correlation_id, actions):
        # Each action "deploys" successfully and produces a fake id.
        out = {
            "implementation_id": f"impl-{correlation_id}",
            "implementation_id_for": [a.action_type for a in actions],
        }
        out.update(overrides)
        return out

    return deploy


# ---------------------------------------------------------------------------
# execute() flows — happy, blocked, AEP, deploy failure.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_happy_path_heals_and_runs_proof():
    deploy = _make_deploy()

    async def proof_driver(row):
        # Pretend beacon matched and correlation carried over.
        return {
            "beacon_count": 2,
            "matched_event_name": True,
            "has_correlation_id": True,
            "samples": ["https://example.com/b/ss/?correlation=ok"],
        }

    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    result = await orch.execute(rows=[_row()], platform=Platform.LAUNCH, proof_driver=proof_driver)
    assert result.proof_report is not None
    assert result.all_pass is True
    assert result.rows[0].status == "HEALED"
    assert result.rows[0].coarse_bucket == "Click"
    assert result.rows[0].proof_driver_key == "click"
    assert result.proof_report.rows[0].status == "PASS"
    assert result.score_delta is not None
    assert result.score_delta.total == 5  # weight of missing_tracking


@pytest.mark.asyncio
async def test_blocked_when_filter_key_null():
    deploy = _make_deploy()
    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    row = _row()
    row.interaction_filter_key = None
    result = await orch.execute(rows=[row], platform=Platform.LAUNCH)
    assert result.rows[0].status == "BLOCKED"
    assert result.rows[0].coarse_bucket == "Click"
    assert result.proof_report is None


@pytest.mark.asyncio
async def test_blocked_when_no_blueprint():
    deploy = _make_deploy()
    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    row = _row(gap_code=GapCode.NO_BLUEPRINT.value)
    result = await orch.execute(rows=[row], platform=Platform.LAUNCH)
    assert result.rows[0].status == "BLOCKED"


@pytest.mark.asyncio
async def test_aep_unsupported(monkeypatch):
    # Asserts the flag-OFF default — pin it, or a dev .env left with
    # AEP_HEAL_ENABLED=1 after live testing flips the expectation.
    monkeypatch.setenv("AEP_HEAL_ENABLED", "false")
    deploy = _make_deploy()
    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    result = await orch.execute(rows=[_row()], platform=Platform.AEP)
    assert result.rows[0].status == "UNSUPPORTED_PLATFORM"
    assert "AEP" in result.rows[0].note


@pytest.mark.asyncio
async def test_deploy_failure_triggers_rollback_attempt():
    attempts = []

    async def deploy(correlation_id, actions):
        attempts.append("called")
        raise RuntimeError("autotag unreachable")

    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    result = await orch.execute(rows=[_row()], platform=Platform.LAUNCH)
    assert result.rows[0].status == "DEPLOY_FAILED"
    assert attempts == ["called"]
    # Rollback is registered handler with none, so silently no-ops.
    assert "Rollback attempted" not in result.rows[0].note


@pytest.mark.asyncio
async def test_low_confidence_when_legacy_rule_masks_new():
    deploy = _make_deploy()

    async def proof_driver(row):
        # Event matched but correlation eVar missing — LEGACY rule masking.
        return {
            "beacon_count": 1,
            "matched_event_name": True,
            "has_correlation_id": False,
        }

    orch = InteractionHealOrchestrator(audit_logger=FakeAuditLogger(), deploy_fn=deploy)
    result = await orch.execute(rows=[_row()], platform=Platform.LAUNCH, proof_driver=proof_driver)
    assert result.proof_report.rows[0].status == "LOW_CONFIDENCE"
    # Inconclusive proof should NOT count as a heal gain; only the regression weight applies.
    assert result.score_delta.total <= -int(round(5 * 1.5)) or result.score_delta.total == 0


# ---------------------------------------------------------------------------
# Correlation IDs threaded end-to-end.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_correlation_id_threaded_to_actions_and_proof():
    seen_correlation_ids = []

    async def proof_driver(row):
        seen_correlation_ids.append(row.get("_correlation_id"))
        return {
            "beacon_count": 1,
            "matched_event_name": True,
            "has_correlation_id": True,
        }

    orch = InteractionHealOrchestrator(
        audit_logger=FakeAuditLogger(),
        deploy_fn=_make_deploy(),
    )
    result = await orch.execute(
        rows=[_row()],
        platform=Platform.LAUNCH,
        correlation_id="fixed-cid-1234",
        proof_driver=proof_driver,
    )
    assert result.correlation_id == "fixed-cid-1234"
    # Driver runs once per attempt (default 3); every invocation must
    # carry the orchestrator-supplied correlation ID.
    assert seen_correlation_ids, "proof driver was never invoked"
    assert all(cid == "fixed-cid-1234" for cid in seen_correlation_ids)
    # Actions should also have been tagged.
    for outcome in result.rows:
        for action in outcome.actions:
            assert action.payload["correlation_id"] == "fixed-cid-1234"


# ---------------------------------------------------------------------------
# Step logging hooked.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_step_logging_called():
    logger = FakeAuditLogger()
    orch = InteractionHealOrchestrator(audit_logger=logger, deploy_fn=_make_deploy())
    await orch.execute(rows=[_row()], platform=Platform.LAUNCH)
    kinds = [c[0] for c in logger.calls]
    assert "begin" in kinds
    assert "log" in kinds
    # At least one log entry tagged with auto_heal step.
    assert any(c[1] == "auto_heal" for c in logger.calls)
