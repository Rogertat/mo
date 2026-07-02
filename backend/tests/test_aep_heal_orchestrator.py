"""Phase 3 — AEP heal closed-loop coordinator (deploy -> prove -> score -> rollback -> log).

Runs the whole loop behind mocks: a real MockTagsClient drives the deploy/rollback (no
network) and a scripted async fake proof_driver drives the runtime proof (no browser).
"""

from __future__ import annotations

import json

import pytest

from services.aep_heal_orchestrator import AepHealJobResult, AepHealOrchestrator
from services.aep_heal_plan import build_aep_heal_plan
from services.tags_client import MockTagsClient

URL = "https://site.example.com"


def _plan(scenarios):
    return build_aep_heal_plan(None, {"scenario_ids": list(scenarios)})


def _orch():
    return AepHealOrchestrator(MockTagsClient())


def _driver(*, match=True, correlation=True, fired_filters=None):
    """Async fake proof driver. Branches on the negative-control flag the runner sets."""

    async def driver(payload):
        if payload.get("_control"):
            return {"fired_filters": list(fired_filters or [])}
        if not match:
            return {"beacons": []}
        xdm = {"eventType": payload["expected_event_type"], "web": {"webInteraction": {"name": "x"}}}
        if correlation:
            xdm["_xerago"] = {"healCorrelationId": payload["_correlation_id"]}
        return {
            "beacons": [
                {
                    "url": "https://x.adobedc.net/ee/v2/interact",
                    "post_data": json.dumps({"events": [{"xdm": xdm}]}),
                }
            ]
        }

    return driver


async def test_happy_path_healed_and_scored():
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(),
        correlation_id="heal-1",
        retry_delay_s=0,
    )
    assert res.status == "HEALED"
    assert res.healed
    assert res.rolled_back is False
    assert res.proof_report.all_pass
    assert res.score_delta.total > 0  # missing_tracking weight = 5
    assert res.deploy_result.get("mock") is True


async def test_proof_fail_triggers_rollback():
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(match=False),
        correlation_id="heal-1",
        retry_delay_s=0,
    )
    assert res.status == "PROOF_FAILED_ROLLED_BACK"
    assert res.rolled_back is True
    assert res.proof_report.summary()["FAIL"] >= 1


async def test_low_confidence_no_correlation_triggers_rollback():
    # The event fires but without the heal correlation id (legacy rule masking) -> not healed.
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(correlation=False),
        correlation_id="heal-1",
        retry_delay_s=0,
    )
    assert res.status == "PROOF_FAILED_ROLLED_BACK"
    assert res.rolled_back is True


async def test_negative_control_bleed_triggers_rollback():
    # Proof PASSES, but an untouched interaction starts firing -> rollback.
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(fired_filters=["aep_hover_tracking"]),
        correlation_id="heal-1",
        retry_delay_s=0,
    )
    assert res.status == "PROOF_FAILED_ROLLED_BACK"
    assert res.negative_control.ok is False
    assert "aep_hover_tracking" in res.negative_control.bleed_filters


async def test_proof_fail_without_rollback():
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(match=False),
        correlation_id="heal-1",
        rollback_on_fail=False,
        retry_delay_s=0,
    )
    assert res.status == "PROOF_FAILED"
    assert res.rolled_back is False


async def test_nothing_to_heal_empty_plan():
    res = await _orch().execute(
        heal_plan={"fixes": []}, url=URL, property_id="PR_T", proof_driver=_driver(), correlation_id="heal-1"
    )
    assert res.status == "NOTHING_TO_HEAL"
    assert res.proof_report is None


async def test_tier2_only_is_deployed_unverified():
    # A firing-correction deploys but has no event-presence proof (needs a count-based proof).
    res = await _orch().execute(
        heal_plan=_plan(["aep_duplicate_events"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(),
        correlation_id="heal-1",
        retry_delay_s=0,
    )
    assert res.status == "DEPLOYED_UNVERIFIED"
    assert res.rolled_back is False


async def test_deploy_failure_is_isolated(monkeypatch):
    async def boom(*_a, **_k):
        raise RuntimeError("reactor down")

    monkeypatch.setattr("services.aep_heal_orchestrator.run_aep_heal_fix", boom)
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(),
        correlation_id="heal-1",
    )
    assert res.status == "DEPLOY_FAILED"
    assert res.rolled_back is False


async def test_correlation_id_auto_generated_when_absent():
    res = await _orch().execute(
        heal_plan=_plan(["aep_button_click_tracking"]),
        url=URL,
        property_id="PR_T",
        proof_driver=_driver(),
        retry_delay_s=0,
    )
    assert res.correlation_id  # minted via new_correlation_id()
    assert res.job_id.endswith(res.correlation_id)


def test_job_result_to_dict_smoke():
    d = AepHealJobResult(job_id="j", correlation_id="c", url="u", property_id="p").to_dict()
    assert d["status"] == "PENDING"
    assert d["proof"] is None and d["score_delta"] is None
