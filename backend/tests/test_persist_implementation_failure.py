"""Early heal-gate failures must leave a failed implementation status for the UI."""

from __future__ import annotations

from types import SimpleNamespace

import core.deploy.orchestrator as orchestrator


class _FakeDbCtx:
    def __init__(self, config):
        self._config = config

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, _model, _config_id):
        return self._config

    def add(self, _obj):
        return None


def test_persist_implementation_failure_seeds_prepare_step_when_empty(monkeypatch):
    config = SimpleNamespace(
        implementation_results=None,
        error_details=None,
        auto_tag_status="implementing",
        updated_at=None,
    )
    monkeypatch.setattr(
        orchestrator,
        "DatabaseSessionManager",
        lambda: _FakeDbCtx(config),
    )
    monkeypatch.setattr(
        "core.heal.launch.core.history.load_adobe_manifest_from_config",
        lambda *_a, **_k: None,
    )

    orchestrator.persist_implementation_failure(
        config_id=156,
        implementation_id="adobe_impl_156_test",
        error_message="contract_provenance_not_authorized",
    )

    import json

    results = json.loads(config.implementation_results)
    assert results["status"] == "error"
    assert results["error"] == "contract_provenance_not_authorized"
    assert results["implementation_id"] == "adobe_impl_156_test"
    assert results["steps"]
    assert results["steps"][0]["id"] == "prepare"
    assert results["steps"][0]["status"] == "error"
    assert "contract_provenance_not_authorized" in results["steps"][0]["error"]
