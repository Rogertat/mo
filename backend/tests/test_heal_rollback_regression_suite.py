"""Phase 7 — regression gate for heal → prove → rollback closed loop."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from core.heal.launch.core.history import build_heal_manifest_from_completion
from core.heal.verification_status import (
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    PUBLISHED_UNVERIFIED,
    ROLLED_BACK,
    VERIFIED,
    normalize_verification_status,
)
from core.platform.ids import PLATFORM_LAUNCH
from core.proof.contracts import AttemptPolicy, ProofRequest, should_auto_rollback
from core.proof.orchestrator import run_proof
from core.proof.persistence import InMemoryProofStore
from core.rollback.scope import rollback_result_indicates_success

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"


def _request(**overrides: Any) -> ProofRequest:
    base = dict(
        implementation_id="adobe_impl_fixture_1",
        config_id=10,
        project_id=1,
        platform=PLATFORM_LAUNCH,
        heal_url="https://example.com/page",
        expected_contract={"rows": [{"row_key": "r1"}]},
        scenario_ids=["cta_click_1"],
        rollback_on_fail=False,
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1, retry_delay_s=0),
    )
    base.update(overrides)
    return ProofRequest(**base)


def test_deploy_only_status_is_published_unverified():
    fixture = json.loads(
        (FIXTURES / "launch_heal_manifest_completed.json").read_text(encoding="utf-8")
    )
    manifest = build_heal_manifest_from_completion(
        heal_context=fixture["heal_context"],
        completion_details={
            "property_id": fixture["property_id"],
            "deploy_manifest": {
                "created": {"rules": fixture["created"], "data_elements": []},
                "updated": {"rules": [], "data_elements": []},
            },
        },
        property_id=fixture["property_id"],
    )
    assert normalize_verification_status(manifest.get("status")) == PUBLISHED_UNVERIFIED


@pytest.mark.asyncio
async def test_proof_pass_is_verified():
    store = InMemoryProofStore()

    async def ok(url: str, expected_contract: Any) -> Dict[str, Any]:
        return json.loads((FIXTURES / "proof_pass_payload.json").read_text(encoding="utf-8"))

    result = await run_proof(_request(), store=store, verify_fn=ok)
    assert result.verification_status == VERIFIED
    assert result.rolled_back is False


@pytest.mark.asyncio
async def test_proof_fail_with_rollback_on_fail_rolls_back():
    store = InMemoryProofStore()

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return json.loads((FIXTURES / "proof_fail_payload.json").read_text(encoding="utf-8"))

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        return {"success": True, "status": "rolled_back"}

    result = await run_proof(
        _request(rollback_on_fail=True),
        store=store,
        verify_fn=fail,
        rollback_fn=rb,
    )
    assert result.rolled_back is True
    assert result.verification_status == ROLLED_BACK
    assert rollback_result_indicates_success(result.evidence.get("rollback"))


@pytest.mark.asyncio
async def test_proof_fail_rollback_error_keeps_proof_failed():
    store = InMemoryProofStore()

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "failed"}

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        return {"success": False, "skipped": True, "reason": "missing_db_in_scope"}

    result = await run_proof(
        _request(rollback_on_fail=True),
        store=store,
        verify_fn=fail,
        rollback_fn=rb,
    )
    assert result.verification_status == PROOF_FAILED
    assert result.rolled_back is False


@pytest.mark.asyncio
async def test_inconclusive_never_auto_rolls_back():
    store = InMemoryProofStore()
    calls = {"n": 0}

    async def soft(url: str, expected_contract: Any) -> Dict[str, Any]:
        return json.loads(
            (FIXTURES / "proof_inconclusive_payload.json").read_text(encoding="utf-8")
        )

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        calls["n"] += 1
        return {"success": True}

    result = await run_proof(
        _request(rollback_on_fail=True),
        store=store,
        verify_fn=soft,
        rollback_fn=rb,
    )
    assert result.verification_status == PROOF_INCONCLUSIVE
    assert result.rolled_back is False
    assert calls["n"] == 0
    assert should_auto_rollback(
        verification_status=PROOF_INCONCLUSIVE, rollback_on_fail=True
    ) is False


def test_click_row_without_element_context_fixture_present():
    row = json.loads(
        (FIXTURES / "heal_row_click_metric_match_no_context.json").read_text(encoding="utf-8")
    )
    assert "element_context" not in row
