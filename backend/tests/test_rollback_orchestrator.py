"""Unit tests for RollbackOrchestrator + heal proof/auto-rollback (Step 2.7)."""

from __future__ import annotations

from core.heal.orchestrator import HealOrchestrator
from core.platform.registry import PlatformRegistry
from core.rollback.orchestrator import RollbackOrchestrator


def test_rollback_orchestrator_delegates_to_plugin(monkeypatch):
    PlatformRegistry.clear_cache()

    class _FakeRollback:
        def revert(self, manifest, scope):
            return {"ok": True, "id": manifest.get("id"), "cfg": scope.get("config_id")}

    plugin = PlatformRegistry.get("gtm")
    monkeypatch.setattr(plugin, "rollback", _FakeRollback())

    result = RollbackOrchestrator().rollback(
        platform="gtm",
        manifest={"id": "M-GTM"},
        scope={"config_id": 42},
    )
    assert result["ok"] is True
    assert result["id"] == "M-GTM"
    assert result["cfg"] == 42
    assert result["platform"] == "gtm"
    PlatformRegistry.clear_cache()


def test_rollback_orchestrator_async_revert(monkeypatch):
    PlatformRegistry.clear_cache()

    class _FakeRollback:
        async def revert_async(self, manifest, scope):
            return {"async": True, "property_id": scope.get("property_id")}

        def revert(self, manifest, scope):
            raise AssertionError("sync revert should not be used when revert_async exists")

    plugin = PlatformRegistry.get("aep_websdk")
    monkeypatch.setattr(plugin, "rollback", _FakeRollback())

    import asyncio

    result = asyncio.run(
        RollbackOrchestrator().rollback_async(
            platform="aep",
            manifest={},
            scope={"property_id": "PR1"},
        )
    )
    assert result["async"] is True
    assert result["property_id"] == "PR1"
    assert result["platform"] == "aep_websdk"
    PlatformRegistry.clear_cache()


def test_heal_runs_proof_when_run_proof_true(monkeypatch):
    PlatformRegistry.clear_cache()

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {"status": "completed", "manifest": {"m": 1}}

    class _FakeProof:
        async def verify(self, url, expected):
            return {"status": "passed", "url": url}

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())

    result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 2,
            "url": "https://example.com",
            "run_proof": True,
            "skip_publish": True,
            "skip_activity_log": True,
        },
    )
    assert result["proof"]["status"] == "passed"
    assert result["proof"]["url"] == "https://example.com"
    PlatformRegistry.clear_cache()


def test_heal_auto_rollback_on_proof_failure(monkeypatch):
    PlatformRegistry.clear_cache()
    rb_calls = {}

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {"status": "completed", "manifest": {"id": "M1"}}

    class _FakeProof:
        async def verify(self, url, expected):
            return {"status": "failed", "summary": {"FAIL": 1}}

    class _FakeRollback:
        def revert(self, manifest, scope):
            rb_calls["manifest"] = dict(manifest)
            rb_calls["scope_config"] = scope.get("config_id")
            return {"rolled_back": True}

    plugin = PlatformRegistry.get("gtm")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())
    monkeypatch.setattr(plugin, "rollback", _FakeRollback())

    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[],
        config={
            "config_id": 7,
            "project_id": 3,
            "run_proof": True,
            "rollback_on_fail": True,
            "skip_publish": True,
            "skip_activity_log": True,
        },
    )
    assert result["heal"]["rolled_back"] is True
    assert result["heal"]["status"] == "PROOF_FAILED_ROLLED_BACK"
    assert rb_calls["manifest"]["id"] == "M1"
    assert rb_calls["scope_config"] == 7
    PlatformRegistry.clear_cache()


def test_heal_skips_proof_by_default(monkeypatch):
    PlatformRegistry.clear_cache()
    proof_called = {"n": 0}

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {"status": "completed"}

    class _FakeProof:
        async def verify(self, url, expected):
            proof_called["n"] += 1
            return {"status": "passed"}

    plugin = PlatformRegistry.get("gtm")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())

    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish_proof": True,
        },
    )
    assert result["proof"] is None
    assert proof_called["n"] == 0
    PlatformRegistry.clear_cache()
