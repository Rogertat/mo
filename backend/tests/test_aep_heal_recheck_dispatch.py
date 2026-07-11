"""Phase 5 — scheduled re-check AEP dispatch (`deploy_scheduler._maybe_run_aep_heal_proof`).

Tests the selection + dispatch logic with a fake DB/config (no SQLite, no browser): the branch is
dark unless AEP_HEAL_RECHECK_ENABLED is on AND the request's config is an AEP heal; when it runs it
persists the proof and signals the caller to skip the Analytics scan re-check.
"""

from __future__ import annotations

import pytest

from core.governance.deploy_scheduler import _maybe_run_aep_heal_proof


class _FakeConfig:
    def __init__(self, completion_details):
        self.completion_details = completion_details


class _FakeDB:
    def __init__(self, config):
        self._config = config
        self.added = []
        self.committed = 0

    def get(self, _model, _cid):
        return self._config

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed += 1


class _FakeReq:
    config_id = 10


def _aep_cd():
    return {
        "flow": "aep_websdk_heal",
        "heal_plan": {"fixes": [{"scenario_id": "x", "recipe_id": "x", "event_type": "e", "trigger": "click"}]},
        "correlation_id": "heal-1",
        "heal_url": "https://site.com",
    }


def test_noop_when_flag_off(monkeypatch):
    monkeypatch.delenv("AEP_HEAL_RECHECK_ENABLED", raising=False)
    db = _FakeDB(_FakeConfig(_aep_cd()))
    assert _maybe_run_aep_heal_proof(db, _FakeReq(), page_factory=None) is None
    assert db.committed == 0  # nothing persisted, no proof run


def test_noop_when_not_an_aep_heal(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")
    db = _FakeDB(_FakeConfig({"flow": "adobe_launch_heal"}))
    assert _maybe_run_aep_heal_proof(db, _FakeReq(), page_factory=None) is None


def test_runs_and_persists_when_enabled(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_RECHECK_ENABLED", "true")

    async def fake_proof(_cd, *, page_factory):
        return {"status": "ok", "proof": {"all_pass": True}, "negative_control": {"ok": True}}

    monkeypatch.setattr("core.heal.aep.proof_service.run_aep_heal_proof_for_config", fake_proof)
    config = _FakeConfig(_aep_cd())
    db = _FakeDB(config)

    out = _maybe_run_aep_heal_proof(db, _FakeReq(), page_factory=lambda: None)
    assert out["status"] == "ok"
    assert config.completion_details["recheck_proof"]["status"] == "ok"  # persisted onto the config
    assert db.committed == 1
