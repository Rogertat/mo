"""Release 6 — unified AEP re-check dispatch (replaces deploy_scheduler branch)."""

from __future__ import annotations

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from core.heal.verification_status import VERIFIED
from core.platform.ids import PLATFORM_AEP_WEBSDK
from core.proof.contracts import ProofResult
from core.proof.recheck import RECHECK_METHOD_PROOF, try_heal_proof_recheck
from models import AutotagConfigureDB, DeployRequestDB, DeployRequestRecheckDB, ProjectDB


def _aep_cd():
    return {
        "flow": "aep_websdk_heal",
        "heal_plan": {
            "fixes": [
                {
                    "scenario_id": "x",
                    "recipe_id": "x",
                    "event_type": "e",
                    "trigger": "click",
                }
            ]
        },
        "correlation_id": "heal-1",
        "heal_url": "https://site.com",
    }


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
                completion_details=_aep_cd(),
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


def test_noop_when_flag_off(monkeypatch, engine):
    monkeypatch.delenv("AEP_HEAL_RECHECK_ENABLED", raising=False)
    monkeypatch.delenv("HEAL_RECHECK_PROOF_ENABLED", raising=False)
    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        assert try_heal_proof_recheck(db, req) is None


def test_noop_when_not_an_aep_heal(monkeypatch, engine):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")
    with Session(engine) as s:
        config = s.get(AutotagConfigureDB, 10)
        config.completion_details = {"flow": "adobe_launch_heal"}
        s.add(config)
        s.commit()
    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        assert try_heal_proof_recheck(db, req) is None


def test_runs_and_persists_when_enabled(monkeypatch, engine):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")

    def fake_runner(request):
        return ProofResult(
            verification_status=VERIFIED,
            driver_result={"status": "ok", "proof": {"all_pass": True}},
            platform=PLATFORM_AEP_WEBSDK,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
        )

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        row = try_heal_proof_recheck(db, req, proof_runner=fake_runner)

    assert row is not None
    assert row.detected["recheck_method"] == RECHECK_METHOD_PROOF
    assert row.status == "passed"


def test_characterization_legacy_completion_without_proof_fields_deserializes(monkeypatch, engine):
    """Release 6 — legacy heals still dispatch when re-check is on."""
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")
    legacy_cd = {
        "flow": "aep_websdk_heal",
        "heal_plan": {
            "fixes": [
                {
                    "scenario_id": "legacy_click",
                    "recipe_id": "legacy_click",
                    "event_type": "web.webinteraction.linkClicks",
                    "trigger": "click",
                }
            ]
        },
        "correlation_id": "heal-legacy-1",
        "heal_url": "https://site.com/subpage",
    }
    with Session(engine) as s:
        config = s.get(AutotagConfigureDB, 10)
        config.completion_details = legacy_cd
        s.add(config)
        s.commit()

    captured = {}

    def fake_runner(request):
        captured["heal_url"] = request.heal_url
        captured["contract"] = request.expected_contract
        return ProofResult(
            verification_status=VERIFIED,
            driver_result={"status": "ok", "proof": {"all_pass": False}},
            platform=PLATFORM_AEP_WEBSDK,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
        )

    with Session(engine) as db:
        req = db.get(DeployRequestDB, 1)
        row = try_heal_proof_recheck(db, req, proof_runner=fake_runner)

    assert row is not None
    assert captured["heal_url"] == "https://site.com/subpage"
    assert captured["contract"]["correlation_id"] == "heal-legacy-1"
