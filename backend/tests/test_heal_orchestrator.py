"""Unit tests for unified HealOrchestrator (Step 2.6)."""

from __future__ import annotations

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
    """legacy_execute remains supported for transitional callers."""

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


def test_start_heal_launch_uses_plugin_heal_not_legacy(monkeypatch):
    """Phase 2.6 P1 — Launch production path goes through LaunchHealExecutor."""
    PlatformRegistry.clear_cache()
    calls = {}

    class _FakeLaunchHeal:
        def execute(self, heal_rows, config):
            raise AssertionError("sync execute should not be used when execute_async exists")

        async def execute_async(self, heal_rows, config):
            calls["rows"] = list(heal_rows)
            calls["config_id"] = config.get("config_id")
            calls["has_legacy"] = "legacy_execute" in config
            calls["has_impl_req"] = config.get("implementation_request") is not None
            return {"status": "completed", "platform": "launch", "flow": "adobe_launch_heal"}

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "heal", _FakeLaunchHeal())

    result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[{"row_key": "r1"}],
        config={
            "config_id": 11,
            "project_id": 4,
            "implementation_request": object(),
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "skip_proof": True,
        },
    )
    assert result["platform"] == "launch"
    assert result["status"] == "completed"
    assert result["heal"]["flow"] == "adobe_launch_heal"
    assert calls["config_id"] == 11
    assert calls["has_legacy"] is False
    assert calls["has_impl_req"] is True
    PlatformRegistry.clear_cache()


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


def test_publish_defaults_off_and_skips_when_already_published(monkeypatch):
    """Step 2.6 P3 — no double-publish; skip_publish default; already_published short-circuit."""
    PlatformRegistry.clear_cache()
    publish_calls = []

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {
                "status": "completed",
                "manifest": {"publish": {"status": "published", "library_id": "LB1"}},
            }

    class _FakePublish:
        def publish(self, manifest, environment):
            publish_calls.append(environment)
            return {"status": "published", "environment": environment}

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "publish", _FakePublish())

    # Default production path: skip_publish stays True → registry publish not called
    result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish_proof": True,
        },
    )
    assert result["publish"] is None
    assert publish_calls == []

    # Opt-in but already published in heal result → no second publish call
    class _FakeHealPublished:
        def execute(self, heal_rows, config):
            return {
                "status": "completed",
                "publish": {"status": "published", "library_id": "LB9"},
                "manifest": {"created": []},
            }

    monkeypatch.setattr(plugin, "heal", _FakeHealPublished())
    result2 = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish": False,
        },
    )
    assert result2["publish"]["status"] == "published"
    assert result2["publish"]["library_id"] == "LB9"
    assert publish_calls == []
    PlatformRegistry.clear_cache()
