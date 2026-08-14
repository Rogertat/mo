"""Phase 2 — heal manifest status honesty across deploy → proof → rollback."""

from __future__ import annotations

import json
from pathlib import Path

from core.heal.launch.core.history import build_heal_manifest_from_completion
from core.heal.verification_status import (
    PROOF_FAILED,
    PUBLISHED_UNVERIFIED,
    ROLLED_BACK,
    VERIFIED,
    normalize_verification_status,
)
from core.proof.contracts import AttemptPolicy, ProofRequest, ProofResult
from core.proof.persistence import InMemoryProofStore, persist_proof_result

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"


def test_launch_manifest_after_deploy_is_published_unverified():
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
        healed_by_email="healer@example.com",
    )
    assert normalize_verification_status(manifest.get("status")) == PUBLISHED_UNVERIFIED
    assert str(manifest.get("status") or "").lower() != "verified"


def test_proof_pass_restamps_verified():
    store = InMemoryProofStore()
    store.save_completion(10, {"verification_status": PUBLISHED_UNVERIFIED})
    req = ProofRequest(
        implementation_id="impl_1",
        config_id=10,
        project_id=1,
        platform="launch",
        heal_url="https://example.com",
        expected_contract={},
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1),
    )
    result = ProofResult(
        verification_status=VERIFIED,
        driver_result={"status": "passed"},
        platform=req.platform,
        implementation_id=req.implementation_id,
        config_id=req.config_id,
        heal_url=req.heal_url,
        rolled_back=False,
        evidence={},
    )
    completion = persist_proof_result(req, result, store=store)
    assert completion["verification_status"] == VERIFIED


def test_proof_fail_restamps_proof_failed():
    store = InMemoryProofStore()
    store.save_completion(11, {"verification_status": PUBLISHED_UNVERIFIED})
    req = ProofRequest(
        implementation_id="impl_2",
        config_id=11,
        project_id=1,
        platform="launch",
        heal_url="https://example.com",
        expected_contract={},
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1),
    )
    result = ProofResult(
        verification_status=PROOF_FAILED,
        driver_result={"status": "failed"},
        platform=req.platform,
        implementation_id=req.implementation_id,
        config_id=req.config_id,
        heal_url=req.heal_url,
        rolled_back=False,
        evidence={},
    )
    completion = persist_proof_result(req, result, store=store)
    assert completion["verification_status"] == PROOF_FAILED


def test_rollback_success_sets_rolled_back_status():
    """Orchestrator sets ROLLED_BACK on the ProofResult before persist."""
    store = InMemoryProofStore()
    store.save_completion(12, {"verification_status": PROOF_FAILED})
    req = ProofRequest(
        implementation_id="impl_3",
        config_id=12,
        project_id=1,
        platform="launch",
        heal_url="https://example.com",
        expected_contract={},
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1),
    )
    result = ProofResult(
        verification_status=ROLLED_BACK,
        driver_result={"status": "failed"},
        platform=req.platform,
        implementation_id=req.implementation_id,
        config_id=req.config_id,
        heal_url=req.heal_url,
        rolled_back=True,
        evidence={"rollback": {"success": True}},
    )
    completion = persist_proof_result(req, result, store=store)
    assert completion["verification_status"] == ROLLED_BACK
    assert completion["proof"]["verification_status"] == ROLLED_BACK
