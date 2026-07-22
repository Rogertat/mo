"""Release 6 — unified manual/scheduled heal re-check via canonical proof."""

from __future__ import annotations

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from core.heal.verification_status import PROOF_FAILED, PROOF_INCONCLUSIVE, VERIFIED
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_LAUNCH
from core.proof.contracts import ProofRequest, ProofResult
from core.proof.persistence import InMemoryProofStore, persist_proof_result
from core.proof.recheck import (
    RECHECK_METHOD_PRESENCE,
    RECHECK_METHOD_PROOF,
    HealRecheckContext,
    build_recheck_proof_request,
    detect_regression,
    has_heal_proof_contract,
    load_heal_recheck_context,
    presence_recheck_verdict,
    proof_result_to_recheck_verdict,
    try_heal_proof_recheck,
)
from core.proof.recheck_policy import heal_recheck_proof_enabled
from core.deploy.recheck_runner import run_recheck_for_request
from models import AutotagConfigureDB, DeployRequestDB, DeployRequestRecheckDB, ProjectDB


def test_recheck_policy_aep_legacy_alias(monkeypatch):
    monkeypatch.delenv("HEAL_RECHECK_PROOF_ENABLED", raising=False)
    monkeypatch.delenv("HEAL_PROOF_ENABLED", raising=False)
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")
    assert heal_recheck_proof_enabled(platform=PLATFORM_AEP_WEBSDK) is True
    assert heal_recheck_proof_enabled(platform=PLATFORM_LAUNCH) is False


def test_recheck_policy_requires_master_and_platform_flags(monkeypatch):
    monkeypatch.setenv("HEAL_RECHECK_PROOF_ENABLED", "true")
    monkeypatch.setenv("HEAL_PROOF_ENABLED", "true")
    monkeypatch.setenv("LAUNCH_HEAL_PROOF_ENABLED", "true")
    assert heal_recheck_proof_enabled(platform=PLATFORM_LAUNCH) is True
    monkeypatch.setenv("LAUNCH_HEAL_PROOF_ENABLED", "false")
    assert heal_recheck_proof_enabled(platform=PLATFORM_LAUNCH) is False


def test_has_heal_proof_contract_requires_row_contract():
    ctx = HealRecheckContext(
        platform=PLATFORM_AEP_WEBSDK,
        config_id=1,
        project_id=1,
        implementation_id="impl_1",
        completion={"flow": "aep_websdk_heal"},
        heal_context={},
        heal_rows=[],
    )
    assert has_heal_proof_contract(ctx) is False
    ctx.completion = {
        "flow": "aep_websdk_heal",
        "heal_plan": {"fixes": [{"scenario_id": "click"}]},
    }
    assert has_heal_proof_contract(ctx) is True


def test_detect_regression_from_verified_to_failed():
    assert detect_regression(prior_status=VERIFIED, new_status=PROOF_FAILED) is True
    assert detect_regression(prior_status=PROOF_INCONCLUSIVE, new_status=PROOF_FAILED) is False
    assert detect_regression(prior_status=VERIFIED, new_status=VERIFIED) is False


def test_proof_result_to_recheck_verdict_regression_summary():
    result = ProofResult(
        verification_status=PROOF_FAILED,
        driver_result={"status": "failed"},
        platform=PLATFORM_AEP_WEBSDK,
        implementation_id="impl_1",
        config_id=10,
        heal_url="https://site.com/page",
    )
    verdict = proof_result_to_recheck_verdict(
        result,
        platform=PLATFORM_AEP_WEBSDK,
        prior_verification_status=VERIFIED,
    )
    assert verdict.status == "failed"
    assert verdict.detected["regression_detected"] is True
    assert "Regression detected" in verdict.summary
    assert verdict.detected["recheck_method"] == RECHECK_METHOD_PROOF


def test_presence_recheck_verdict_labels_legacy_scan():
    verdict = presence_recheck_verdict("adobe", {"websdk_detected": True})
    assert verdict.status == "passed"
    assert verdict.detected["recheck_method"] == RECHECK_METHOD_PRESENCE
    assert verdict.summary.startswith("[Presence-only]")


def test_build_recheck_proof_request_force_refresh(monkeypatch):
    monkeypatch.setattr(
        "core.proof.recheck.env_heal_proof_rollback_on_fail",
        lambda: False,
    )
    ctx = HealRecheckContext(
        platform=PLATFORM_AEP_WEBSDK,
        config_id=10,
        project_id=1,
        implementation_id="impl_1",
        completion={
            "flow": "aep_websdk_heal",
            "heal_plan": {"fixes": [{"scenario_id": "x"}]},
            "heal_url": "https://site.com/sub",
        },
        heal_context={"row_keys": ["k1"]},
        heal_rows=[{"scenario_id": "x"}],
        heal_url="https://site.com/sub",
    )
    req = build_recheck_proof_request(ctx, source="scheduled_recheck")
    assert req.force_refresh is True
    assert req.recheck_source == "scheduled_recheck"
    assert req.heal_url == "https://site.com/sub"


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (ProjectDB, AutotagConfigureDB, DeployRequestDB, DeployRequestRecheckDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="P1", project_domain_url="https://root.example/"))
        s.add(
            AutotagConfigureDB(
                id=10,
                project_id=1,
                implementation_id="aep_impl_1",
                completion_details={
                    "flow": "aep_websdk_heal",
                    "heal_plan": {
                        "fixes": [
                            {
                                "scenario_id": "click",
                                "event_type": "web.webinteraction.linkClicks",
                                "trigger": "click",
                            }
                        ]
                    },
                    "correlation_id": "heal-1",
                    "heal_url": "https://site.com/subpage",
                    "verification_status": VERIFIED,
                    "proof": {"verification_status": VERIFIED},
                },
            )
        )
        s.add(
            DeployRequestDB(
                id=1,
                project_id=1,
                config_id=10,
                deployment_type="aep",
                status="approved",
                implementation_id="aep_impl_1",
                action="heal",
            )
        )
        s.commit()
    yield eng
    eng.dispose()


def test_load_heal_recheck_context_prefers_heal_url(engine):
    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        ctx = load_heal_recheck_context(db, req)
    assert ctx is not None
    assert ctx.heal_url == "https://site.com/subpage"
    assert ctx.platform == PLATFORM_AEP_WEBSDK


def test_try_heal_proof_recheck_persists_row(monkeypatch, engine):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")

    def fake_runner(request):
        store = InMemoryProofStore()
        store._by_config[request.config_id] = {
            "flow": "aep_websdk_heal",
            "proof": {"verification_status": VERIFIED},
            "verification_status": VERIFIED,
        }
        from core.proof.orchestrator import run_proof_sync

        return run_proof_sync(
            request,
            store=store,
            verify_fn=lambda _url, _contract: {"status": "ok", "all_pass": True},
        )

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        row = try_heal_proof_recheck(
            db,
            req,
            source="manual_recheck",
            proof_runner=fake_runner,
        )
        assert row is not None
        assert row.detected["recheck_method"] == RECHECK_METHOD_PROOF
        assert row.url == "https://site.com/subpage"
        assert row.status == "passed"


def test_legacy_request_without_proof_context_uses_presence_fallback(monkeypatch, engine):
    monkeypatch.delenv("AEP_HEAL_RECHECK_ENABLED", raising=False)
    monkeypatch.delenv("HEAL_RECHECK_PROOF_ENABLED", raising=False)
    with Session(engine) as s:
        config = s.get(AutotagConfigureDB, 10)
        config.completion_details = {"flow": "adobe_launch_heal"}
        s.add(config)
        req = s.get(DeployRequestDB, 1)
        req.deployment_type = "adobe"
        s.add(req)
        s.commit()

    def scan_runner(url, scan_session_id):
        assert url == "https://root.example/"
        return {"websdk_detected": True}

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        row = run_recheck_for_request(db, req, scan_runner=scan_runner)
    assert row.detected["recheck_method"] == RECHECK_METHOD_PRESENCE
    assert row.status == "passed"
    assert row.summary.startswith("[Presence-only]")


def test_manual_and_scheduled_produce_same_normalized_shape(monkeypatch, engine):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")

    def fake_runner(request):
        return ProofResult(
            verification_status=PROOF_FAILED,
            driver_result={"status": "failed"},
            platform=PLATFORM_AEP_WEBSDK,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
        )

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        manual = try_heal_proof_recheck(
            db, req, source="manual_recheck", proof_runner=fake_runner
        )
        scheduled = try_heal_proof_recheck(
            db, req, source="scheduled_recheck", proof_runner=fake_runner
        )
        rows = [
            {
                "method": manual.detected.get("recheck_method"),
                "status": manual.detected.get("verification_status"),
                "regression": manual.detected.get("regression_detected"),
            },
            {
                "method": scheduled.detected.get("recheck_method"),
                "status": scheduled.detected.get("verification_status"),
                "regression": scheduled.detected.get("regression_detected"),
            },
        ]

    for row in rows:
        assert row["method"] == RECHECK_METHOD_PROOF
        assert row["status"] == PROOF_FAILED
        assert "regression" in row


def test_repeated_recheck_is_idempotent(monkeypatch, engine):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")
    calls = {"n": 0}

    def fake_runner(request):
        calls["n"] += 1
        return ProofResult(
            verification_status=VERIFIED,
            driver_result={"status": "ok", "all_pass": True},
            platform=PLATFORM_AEP_WEBSDK,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
        )

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        first = try_heal_proof_recheck(db, req, proof_runner=fake_runner)
        second = try_heal_proof_recheck(db, req, proof_runner=fake_runner)
        first_id = first.id
        second_id = second.id
        first_status = first.status
        second_status = second.status

    assert first_id != second_id
    assert calls["n"] == 2
    assert first_status == second_status == "passed"


def test_proof_history_appended_without_deleting_prior():
    store = InMemoryProofStore()
    store.save_completion(
        10,
        {
            "flow": "aep_websdk_heal",
            "verification_status": VERIFIED,
            "proof": {"verification_status": VERIFIED, "completed_at": "2026-01-01T00:00:00+00:00"},
        },
    )
    request = ProofRequest(
        implementation_id="impl_1",
        config_id=10,
        project_id=1,
        platform=PLATFORM_AEP_WEBSDK,
        heal_url="https://site.com",
        expected_contract={"flow": "aep_websdk_heal"},
        recheck_source="scheduled_recheck",
        force_refresh=True,
    )
    result = ProofResult(
        verification_status=PROOF_FAILED,
        driver_result={"status": "failed"},
        platform=PLATFORM_AEP_WEBSDK,
        implementation_id="impl_1",
        config_id=10,
        heal_url="https://site.com",
    )
    completion = persist_proof_result(request, result, store=store)
    history = completion.get("proof_history") or []
    assert len(history) == 1
    assert history[0]["verification_status"] == PROOF_FAILED
    assert history[0]["regression_detected"] is True
    assert completion["proof"]["verification_status"] == PROOF_FAILED
    assert completion["regression_detected"] is True
