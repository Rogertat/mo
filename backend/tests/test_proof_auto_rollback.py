"""Phase 1 — deferred proof auto-rollback must be real (db + manifest + honest flag)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from core.heal.verification_status import PROOF_FAILED, PROOF_INCONCLUSIVE, ROLLED_BACK
from core.platform.ids import PLATFORM_LAUNCH
from core.proof.contracts import AttemptPolicy, ProofRequest, should_auto_rollback
from core.proof.orchestrator import run_proof
from core.proof.persistence import InMemoryProofStore
from core.rollback.errors import RollbackUnavailableError
from core.rollback.scope import RollbackScope, rollback_result_indicates_success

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
        row_keys=["https://example.com::Click::cta::0"],
        rollback_on_fail=True,
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1, retry_delay_s=0),
    )
    base.update(overrides)
    return ProofRequest(**base)


def test_rollback_result_indicates_success_rejects_skipped():
    assert rollback_result_indicates_success({"skipped": True, "reason": "missing_db"}) is False
    assert rollback_result_indicates_success({"success": False}) is False
    assert rollback_result_indicates_success({"success": True}) is True
    assert rollback_result_indicates_success({"status": "rolled_back"}) is True


def test_inconclusive_never_calls_rollback():
    assert (
        should_auto_rollback(
            verification_status=PROOF_INCONCLUSIVE, rollback_on_fail=True
        )
        is False
    )


@pytest.mark.asyncio
async def test_rolled_back_false_when_rollback_skipped():
    store = InMemoryProofStore()

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return json.loads((FIXTURES / "proof_fail_payload.json").read_text(encoding="utf-8"))

    async def skipped_rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        return {"success": False, "skipped": True, "reason": "missing_db_in_scope"}

    result = await run_proof(
        _request(),
        store=store,
        verify_fn=fail,
        rollback_fn=skipped_rb,
    )
    assert result.verification_status == PROOF_FAILED
    assert result.rolled_back is False
    assert "rollback_error" in result.evidence or result.evidence.get("rollback", {}).get(
        "skipped"
    )


@pytest.mark.asyncio
async def test_scenario_ids_forwarded_to_rollback_scope():
    store = InMemoryProofStore()
    seen: Dict[str, Any] = {}

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "failed"}

    async def rb(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        scope = RollbackScope.from_proof_request(req, full_rollback=False)
        seen["scenario_ids"] = list(scope.scenario_ids)
        seen["row_keys"] = list(scope.row_keys)
        seen["full_rollback"] = scope.full_rollback
        return {"success": True, "status": "rolled_back"}

    result = await run_proof(
        _request(scenario_ids=["cta_click_1"], row_keys=["row-a"]),
        store=store,
        verify_fn=fail,
        rollback_fn=rb,
    )
    assert seen["scenario_ids"] == ["cta_click_1"]
    assert seen["row_keys"] == ["row-a"]
    assert seen["full_rollback"] is False
    assert result.rolled_back is True
    assert result.verification_status == ROLLED_BACK


@pytest.mark.asyncio
async def test_default_rollback_opens_db_and_loads_manifest(monkeypatch):
    """Default path must open a DB session and load a durable manifest."""
    store = InMemoryProofStore()
    calls: Dict[str, Any] = {"db": 0, "load": 0, "rollback": 0}
    manifest = json.loads(
        (FIXTURES / "launch_heal_manifest_completed.json").read_text(encoding="utf-8")
    )

    class _FakeDbCtx:
        def __enter__(self):
            calls["db"] += 1
            return object()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        "database.DatabaseSessionManager",
        lambda: _FakeDbCtx(),
    )
    def _load(*_a, **_k):
        calls["load"] += 1
        return manifest

    monkeypatch.setattr(
        "core.heal.manifest_store.load_heal_manifest_for_implementation",
        _load,
    )

    async def fake_rollback_async(self, *, platform, manifest, scope):
        calls["rollback"] += 1
        calls["scope"] = dict(scope)
        calls["manifest_id"] = manifest.get("implementation_id")
        assert scope.get("db") is not None
        assert scope.get("full_rollback") is False
        assert "cta_click_1" in (scope.get("scenario_ids") or [])
        return {"success": True, "status": "rolled_back"}

    monkeypatch.setattr(
        "core.rollback.orchestrator.RollbackOrchestrator.rollback_async",
        fake_rollback_async,
    )

    # Persistence sync opens a second DB session; ignore that for this assertion.
    monkeypatch.setattr(
        "core.proof.persistence._sync_launch_proof_to_heal_history",
        lambda *a, **k: None,
    )

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "failed"}

    result = await run_proof(
        _request(),
        store=store,
        verify_fn=fail,
        rollback_fn=None,
    )
    assert calls["db"] >= 1
    assert calls["load"] == 1
    assert calls["rollback"] == 1
    assert calls["manifest_id"] == "adobe_impl_fixture_1"
    assert result.rolled_back is True


@pytest.mark.asyncio
async def test_default_rollback_fails_loud_without_manifest(monkeypatch):
    store = InMemoryProofStore()

    class _FakeDbCtx:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("database.DatabaseSessionManager", lambda: _FakeDbCtx())
    monkeypatch.setattr(
        "core.heal.manifest_store.load_heal_manifest_for_implementation",
        lambda *a, **k: None,
    )

    async def fail(url: str, expected_contract: Any) -> Dict[str, Any]:
        return {"status": "failed"}

    result = await run_proof(
        _request(),
        store=store,
        verify_fn=fail,
        rollback_fn=None,
    )
    assert result.rolled_back is False
    assert result.verification_status == PROOF_FAILED
    assert "manifest_not_found" in str(result.evidence.get("rollback_error") or "")
