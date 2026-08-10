"""Mock-vendor proof → auto-rollback wiring (Launch / GTM / AEP fakes)."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest

# fixtures/ is not a package; load fakes by path sibling to this file.
_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"
sys.path.insert(0, str(_FIXTURES))
from fake_platform_clients import (  # noqa: E402
    FakeAepTagsClient,
    FakeGtmApiClient,
    FakeReactorClient,
)

from core.platform.ids import PLATFORM_GTM, PLATFORM_LAUNCH
from core.proof.contracts import AttemptPolicy, ProofRequest
from core.proof.orchestrator import run_proof
from core.proof.persistence import InMemoryProofStore
from core.rollback.scope import RollbackScope


def _fail_proof(**_: Any) -> Dict[str, Any]:
    return {
        "all_pass": False,
        "verification_status": "proof_failed",
        "rows": [{"row_key": "r1", "status": "FAIL"}],
        "summary": {"PASS": 0, "FAIL": 1, "SKIP": 0},
    }


@pytest.mark.asyncio
async def test_launch_proof_fail_invokes_reactor_disable_via_rollback_fn():
    reactor = FakeReactorClient()
    store = InMemoryProofStore()

    async def verify_fn(url: str, expected_contract: Any) -> Dict[str, Any]:
        return _fail_proof()

    async def rollback_fn(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        scope = RollbackScope.from_proof_request(req, full_rollback=False)
        assert scope.scenario_ids == ["cta_click_1"]
        assert scope.full_rollback is False
        reactor.disable_rule("RL_HEALED_1")
        return {"success": True, "status": "rolled_back", "disabled_rules": list(reactor.disabled_rules)}

    req = ProofRequest(
        implementation_id="adobe_impl_1",
        config_id=10,
        project_id=1,
        platform=PLATFORM_LAUNCH,
        heal_url="https://example.com/",
        expected_contract={"rows": [{"row_key": "r1"}]},
        scenario_ids=["cta_click_1"],
        row_keys=["row-1"],
        rollback_on_fail=True,
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1, retry_delay_s=0),
    )
    result = await run_proof(req, store=store, verify_fn=verify_fn, rollback_fn=rollback_fn)
    assert result.rolled_back is True
    assert reactor.disabled_rules == ["RL_HEALED_1"]


@pytest.mark.asyncio
async def test_gtm_proof_fail_invokes_tag_delete_via_rollback_fn():
    gtm = FakeGtmApiClient()
    store = InMemoryProofStore()

    async def verify_fn(url: str, expected_contract: Any) -> Dict[str, Any]:
        return _fail_proof()

    async def rollback_fn(req: ProofRequest, proof: Dict[str, Any]) -> Dict[str, Any]:
        gtm.delete_tag("TAG_1")
        gtm.republish(workspace_id="WS1")
        return {"success": True, "status": "rolled_back", "deleted_tags": list(gtm.deleted_tags)}

    req = ProofRequest(
        implementation_id="gtm_impl_1",
        config_id=11,
        project_id=1,
        platform=PLATFORM_GTM,
        heal_url="https://example.com/",
        expected_contract={"rows": [{"row_key": "r1"}]},
        scenario_ids=["page_view"],
        rollback_on_fail=True,
        persist=True,
        attempt_policy=AttemptPolicy(max_attempts=1, retry_delay_s=0),
    )
    result = await run_proof(req, store=store, verify_fn=verify_fn, rollback_fn=rollback_fn)
    assert result.rolled_back is True
    assert gtm.deleted_tags == ["TAG_1"]
    assert gtm.republish_calls


def test_fake_aep_client_records_disable():
    client = FakeAepTagsClient()
    client.disable_rule("RL_AEP_1")
    client.republish(library_id="LB1")
    assert client.disabled_rules == ["RL_AEP_1"]
    assert client.republish_calls
