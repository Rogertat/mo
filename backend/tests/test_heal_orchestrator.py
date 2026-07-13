"""Unit tests for unified HealOrchestrator (Step 2.6)."""

from __future__ import annotations

import asyncio

from core.heal.orchestrator import HealOrchestrator
from core.platform.registry import PlatformRegistry


def test_start_heal_prerequisites_require_config_id():
    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[],
        config={"project_id": 1, "skip_activity_log": True},
    )
    assert result["status"] == "failed"
    assert result["step"] == "prerequisites"


def test_start_heal_resolves_platform_and_delegates_to_plugin(monkeypatch):
    PlatformRegistry.clear_cache()
    calls = {}

    class _FakeHeal:
        def execute(self, heal_rows, config):
            calls["rows"] = list(heal_rows)
            calls["config_id"] = config.get("config_id")
            return {"status": "completed", "ok": True}

    plugin = PlatformRegistry.get("gtm")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())

    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[{"row_key": "r1"}],
        config={
            "config_id": 9,
            "project_id": 3,
            "skip_activity_log": True,
            "skip_publish_proof": True,
        },
    )
    assert result["platform"] == "gtm"
    assert result["status"] == "completed"
    assert calls["rows"] == [{"row_key": "r1"}]
    assert calls["config_id"] == 9
    PlatformRegistry.clear_cache()


def test_start_heal_legacy_execute_async():
    async def _legacy():
        return {"status": "legacy_ok"}

    result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 2,
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "legacy_execute": _legacy,
        },
    )
    assert result["heal"]["status"] == "legacy_ok"
    assert result["platform"] == "launch"


def test_rollback_delegates_to_plugin(monkeypatch):
    PlatformRegistry.clear_cache()

    class _FakeRollback:
        def revert(self, manifest, scope):
            return {"success": True, "manifest_id": manifest.get("id"), "scope": scope}

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "rollback", _FakeRollback())

    result = HealOrchestrator().rollback(
        platform="adobe_launch",
        manifest={"id": "M1"},
        scope={"config_id": 1},
    )
    assert result["success"] is True
    assert result["manifest_id"] == "M1"
    PlatformRegistry.clear_cache()


def test_governance_blocks_pending_deploy_request():
    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "require_deploy_approval": True,
            "deploy_request_status": "pending",
            "skip_activity_log": True,
        },
    )
    assert result["status"] == "failed"
    assert result["step"] == "governance"


def test_proof_defaults_to_off_unless_opt_in(monkeypatch):
    """Step 2 P2 — proof is available but not inline after heal by default."""
    PlatformRegistry.clear_cache()
    proof_calls = []

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {"status": "completed", "ok": True}

    class _FakeProof:
        async def verify(self, url, expected_contract):
            proof_calls.append(url)
            return {"status": "passed"}

    plugin = PlatformRegistry.get("aep_websdk")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())

    # Default path (matches /aep/trigger-implementation): skip_proof stays True
    result = HealOrchestrator().start_heal(
        platform="aep_websdk",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "skip_proof": True,
        },
    )
    assert result["proof"] is None
    assert proof_calls == []

    # Opt-in via run_proof
    result2 = HealOrchestrator().start_heal(
        platform="aep_websdk",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "run_proof": True,
            "url": "https://example.com",
        },
    )
    assert result2["proof"]["status"] == "passed"
    assert proof_calls == ["https://example.com"]
    PlatformRegistry.clear_cache()
