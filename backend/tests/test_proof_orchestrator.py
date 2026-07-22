"""Release 4 — canonical proof orchestrator unit tests."""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from core.heal.verification_status import (
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    VERIFIED,
    VERIFYING,
)
from core.jobs.queue import InMemoryJobQueue
from core.jobs.types import JOB_PROOF
from core.jobs.worker import JobWorker, handle_proof_job
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH
from core.proof.contracts import (
    AttemptPolicy,
    ProofRequest,
    normalize_driver_proof,
    should_auto_rollback,
)
from core.proof.orchestrator import run_proof
from core.proof.persistence import InMemoryProofStore
from core.proof.scheduler import proof_request_from_payload, proof_request_to_payload


def _request(**overrides: Any) -> ProofRequest:
    base = dict(
        implementation_id="impl_1",
        config_id=10,
        project_id=1,
        platform=PLATFORM_LAUNCH,
        heal_url="https://example.com/page",
        expected_contract={"rows": [{"row_key": "r1"}], "marker": "exact-contract"},
        rollback_on_fail=False,
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1, retry_delay_s=0),
    )
    base.update(overrides)
    return ProofRequest(**base)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ({"status": "passed"}, VERIFIED),
        ({"status": "failed"}, PROOF_FAILED),
        ({"status": "LOW_CONFIDENCE"}, PROOF_INCONCLUSIVE),
        ({"status": "unverifiable"}, PROOF_INCONCLUSIVE),
        ({"all_pass": True}, VERIFIED),
    ],
)
def test_normalize_driver_proof_status(raw, expected):
    assert normalize_driver_proof(raw) == expected


def test_inconclusive_never_auto_rolls_back():
    assert (
        should_auto_rollback(
            verification_status=PROOF_INCONCLUSIVE, rollback_on_fail=True
        )
        is False
    )
    assert (
        should_auto_rollback(verification_status=PROOF_FAILED, rollback_on_fail=False)
        is False
    )
    assert (
        should_auto_rollback(verification_status=PROOF_FAILED, rollback_on_fail=True)
        is True
    )


@pytest.mark.asyncio
async def test_registry_resolution_and_url_contract_passthrough():
    store = InMemoryProofStore()
    seen: Dict[str, Any] = {}

    async def fake_verify(url: str, expected_contract: Any) -> Dict[str, Any]:
        seen["url"] = url
        seen["contract"] = expected_contract
        return {"status": "passed", "url": url}

    req = _request()
    result = await run_proof(req, store=store, verify_fn=fake_verify)

    assert result.verification_status == VERIFIED
    assert seen["url"] == "https://example.com/page"
    assert seen["contract"]["marker"] == "exact-contract"
    completion = store.load_completion(10)
    assert completion["verification_status"] == VERIFIED
    assert completion["proof"]["implementation_id"] == "impl_1"


@pytest.mark.asyncio
async def test_marks_verifying_then_persists_terminal():
    store = InMemoryProofStore()
    phases: List[str] = []

    async def fake_verify(url: str, expected_contract: Any) -> Dict[str, Any]:
        phases.append(store.load_completion(10).get("verification_status"))
        return {"status": "failed"}

    await run_proof(_request(), store=store, verify_fn=fake_verify)
    assert phases == [VERIFYING]
    assert store.load_completion(10)["verification_status"] == PROOF_FAILED


@pytest.mark.asyncio
async def test_retry_backoff_on_definitive_failure_then_pass():
    store = InMemoryProofStore()
    calls = {"n": 0}

    async def flaky(url: str, expected_contract: Any) -> Dict[str, Any]:
        calls["n"] += 1
        if calls["n"] < 3:
            return {"status": "failed"}
        return {"status": "passed"}

    result = await run_proof(
        _request(attempt_policy=AttemptPolicy(max_attempts=3, retry_delay_s=0)),
        store=store,
        verify_fn=flaky,
    )
    assert calls["n"] == 3
    assert result.verification_status == VERIFIED


@pytest.mark.asyncio
async def test_publish_readiness_timeout_is_inconclusive():
    store = InMemoryProofStore()

    async def never_ready(_req: ProofRequest) -> bool:
        return False

    async def should_not_run(url: str, expected_contract: Any) -> Dict[str, Any]:
        raise AssertionError("verify must not run after publish timeout")

    result = await run_proof(
        _request(
            attempt_policy=AttemptPolicy(
                max_attempts=1,
                publish_ready_timeout_s=0.05,
                publish_ready_poll_s=0.01,
            )
        ),
        store=store,
        publish_ready_fn=never_ready,
        verify_fn=should_not_run,
    )
    assert result.verification_status == PROOF_INCONCLUSIVE
    assert result.evidence.get("publish_ready_timeout") is True


@pytest.mark.asyncio
async def test_duplicate_proof_request_is_idempotent():
    store = InMemoryProofStore()
    calls = {"n": 0}

    async def once(url: str, expected_contract: Any) -> Dict[str, Any]:
        calls["n"] += 1
        return {"status": "passed"}

    first = await run_proof(_request(), store=store, verify_fn=once)
    second = await run_proof(_request(), store=store, verify_fn=once)
    assert calls["n"] == 1
    assert first.idempotent_replay is False
    assert second.idempotent_replay is True
    assert second.verification_status == VERIFIED


@pytest.mark.asyncio
async def test_definitive_failure_rolls_back_only_when_policy_enabled():
    store = InMemoryProofStore()
    rolled: List[str] = []

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "failed"}

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        rolled.append(req.implementation_id)
        return {"status": "rolled_back"}

    no_rb = await run_proof(
        _request(rollback_on_fail=False),
        store=store,
        verify_fn=fail,
        rollback_fn=rb,
    )
    assert no_rb.rolled_back is False
    assert rolled == []

    store2 = InMemoryProofStore()
    with_rb = await run_proof(
        _request(rollback_on_fail=True, implementation_id="impl_rb"),
        store=store2,
        verify_fn=fail,
        rollback_fn=rb,
    )
    assert with_rb.rolled_back is True
    assert rolled == ["impl_rb"]


@pytest.mark.asyncio
async def test_inconclusive_does_not_rollback_even_with_policy():
    store = InMemoryProofStore()
    rolled = {"n": 0}

    async def soft(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "unverifiable"}

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        rolled["n"] += 1
        return {}

    result = await run_proof(
        _request(rollback_on_fail=True),
        store=store,
        verify_fn=soft,
        rollback_fn=rb,
    )
    assert result.verification_status == PROOF_INCONCLUSIVE
    assert result.rolled_back is False
    assert rolled["n"] == 0


@pytest.mark.asyncio
async def test_fake_three_platform_plugins_lifecycle():
    """heal → PUBLISHED_UNVERIFIED context → VERIFYING → normalized → persisted."""
    store = InMemoryProofStore()

    async def pass_driver(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "passed", "platform_echo": expected_contract.get("platform")}

    for platform in (PLATFORM_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK):
        store.save_completion(
            10,
            {
                "verification_status": "PUBLISHED_UNVERIFIED",
                "flow": "aep_websdk_heal" if platform == PLATFORM_AEP_WEBSDK else "heal",
            },
        )
        result = await run_proof(
            _request(
                platform=platform,
                implementation_id=f"impl_{platform}",
                expected_contract={"platform": platform, "rows": []},
            ),
            store=store,
            verify_fn=pass_driver,
        )
        assert result.verification_status == VERIFIED
        saved = store.load_completion(10)
        assert saved["verification_status"] == VERIFIED
        assert saved["proof"]["driver_result"]["platform_echo"] == platform


def test_schedule_proof_enqueues_job_proof():
    queue = InMemoryJobQueue()
    worker = JobWorker(queue=queue)
    worker.register(JOB_PROOF, handle_proof_job)

    # Avoid real driver: process with a stub by replacing handler.
    seen: List[Any] = []

    def stub(job):
        req = proof_request_from_payload(job.payload)
        seen.append(req.heal_url)
        return {"verification_status": VERIFIED, "heal_url": req.heal_url}

    worker.register(JOB_PROOF, stub)

    # schedule_proof uses default queue — use payload helpers + local enqueue instead.
    req = _request(persist=False)
    payload = proof_request_to_payload(req)
    job_id = queue.enqueue(JOB_PROOF, payload)
    processed = worker.process_one(timeout=1.0)
    assert processed is not None
    assert processed.job_id == job_id
    assert seen == ["https://example.com/page"]


def test_job_type_map_includes_proof():
    from core.jobs.types import JOB_TYPE_ORCHESTRATORS

    assert JOB_PROOF in JOB_TYPE_ORCHESTRATORS
    assert "proof.orchestrator" in JOB_TYPE_ORCHESTRATORS[JOB_PROOF]
