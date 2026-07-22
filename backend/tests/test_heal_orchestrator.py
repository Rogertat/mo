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


# --------------------------------------------------------------------------- #
# Release 0 — characterization (lock current contracts; no behavior changes)
# --------------------------------------------------------------------------- #

_ORCHESTRATOR_RESPONSE_KEYS = {
    "status",
    "platform",
    "heal",
    "heal_plan",
    "publish",
    "proof",
    "manifest",
    "score_delta",
    "verification_status",
}


def _fake_completed_heal(**extra):
    class _FakeHeal:
        def execute(self, heal_rows, config):
            out = {"status": "completed", "ok": True, "heal_rows": list(heal_rows)}
            out.update(extra)
            return out

    return _FakeHeal()


def test_characterization_heal_response_shape_launch_gtm_aep(monkeypatch):
    """Pin the shared HealOrchestrator envelope for Launch, GTM, and AEP."""
    PlatformRegistry.clear_cache()
    for platform in ("launch", "gtm", "aep_websdk"):
        plugin = PlatformRegistry.get(platform)
        monkeypatch.setattr(plugin, "heal", _fake_completed_heal())
        result = HealOrchestrator().start_heal(
            platform=platform,
            heal_rows=[{"row_key": "r1"}],
            config={
                "config_id": 1,
                "project_id": 2,
                "skip_activity_log": True,
                "skip_publish_proof": True,
                "skip_proof": True,
            },
        )
        assert set(result.keys()) == _ORCHESTRATOR_RESPONSE_KEYS
        assert result["platform"] == platform
        assert result["status"] == "completed"
        assert result["proof"] is None
        assert result["verification_status"] == "PUBLISHED_UNVERIFIED"
        assert isinstance(result["heal"], dict)
        assert isinstance(result["heal_plan"], dict)
        assert "heal_rows" in result["heal_plan"]
        assert result["publish"] is None
        assert result["manifest"] is None or isinstance(result["manifest"], dict)
    PlatformRegistry.clear_cache()


def test_characterization_skip_proof_true_for_all_platforms(monkeypatch):
    """Production triggers set skip_proof / skip_publish_proof — proof must stay off."""
    PlatformRegistry.clear_cache()
    proof_calls = []

    class _FakeProof:
        async def verify(self, url, expected_contract):
            proof_calls.append((url, expected_contract))
            return {"status": "passed"}

    for platform in ("launch", "gtm", "aep_websdk"):
        plugin = PlatformRegistry.get(platform)
        monkeypatch.setattr(plugin, "heal", _fake_completed_heal())
        monkeypatch.setattr(plugin, "proof", _FakeProof())
        result = HealOrchestrator().start_heal(
            platform=platform,
            heal_rows=[],
            config={
                "config_id": 1,
                "project_id": 1,
                "skip_activity_log": True,
                "skip_publish_proof": True,
                "skip_proof": True,
                "url": "https://example.com/page",
            },
        )
        assert result["proof"] is None, platform
    assert proof_calls == []
    PlatformRegistry.clear_cache()


def test_skip_proof_blocks_inline_proof_when_auto_verify_in_heal_context(monkeypatch):
    """Deferred Launch heals keep skip_proof=True even when auto_verify is requested."""
    PlatformRegistry.clear_cache()
    proof_calls = []

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {
                "status": "completed",
                "proof_job_id": "job_deferred_1",
                "verification_status": "VERIFYING",
            }

        async def execute_async(self, heal_rows, config):
            return self.execute(heal_rows, config)

    class _FakeProof:
        async def verify(self, url, expected_contract):
            proof_calls.append(url)
            return {"status": "failed"}

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())

    result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[{"row_key": "r1"}],
        config={
            "config_id": 97,
            "project_id": 560,
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "skip_proof": True,
            "heal_context": {
                "auto_verify": True,
                "proof_requested": True,
                "heal_url": "https://xerabank.xerago.com/about.html",
            },
        },
    )

    assert proof_calls == []
    assert result["proof"] is None
    assert result["verification_status"] == "VERIFYING"
    PlatformRegistry.clear_cache()


def test_release1_verification_status_verified_only_when_proof_passes(monkeypatch):
    PlatformRegistry.clear_cache()

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {"status": "completed", "ok": True}

    class _FakeProof:
        async def verify(self, url, expected_contract):
            return {"status": "passed"}

    plugin = PlatformRegistry.get("aep_websdk")
    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FakeProof())

    skipped = HealOrchestrator().start_heal(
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
    assert skipped["status"] == "completed"
    assert skipped["verification_status"] == "PUBLISHED_UNVERIFIED"

    verified = HealOrchestrator().start_heal(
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
    assert verified["proof"]["status"] == "passed"
    assert verified["verification_status"] == "VERIFIED"

    class _FakeInconclusive:
        async def verify(self, url, expected_contract):
            return {"status": "unverifiable"}

    monkeypatch.setattr(plugin, "proof", _FakeInconclusive())
    inconclusive = HealOrchestrator().start_heal(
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
    assert inconclusive["verification_status"] == "PROOF_INCONCLUSIVE"
    PlatformRegistry.clear_cache()


def test_characterization_manifest_and_rollback_payload_keys(monkeypatch):
    """Manifest recording and rollback payload shape stay additive-only for Release 0."""
    PlatformRegistry.clear_cache()

    class _FakeHealWithManifest:
        def execute(self, heal_rows, config):
            return {
                "status": "completed",
                "manifest": {
                    "heal_id": "H1",
                    "platform": "launch",
                    "created": [{"type": "rule", "id": "RL1", "name": "Rule 1"}],
                    "updated": [],
                    "publish": {"library_id": "LB1", "environment": "staging"},
                },
            }

    class _FakeRollback:
        def revert(self, manifest, scope):
            return {
                "success": True,
                "manifest_id": manifest.get("heal_id") or manifest.get("id"),
                "scope": scope,
                "rolled_back": list(manifest.get("created") or []),
            }

    plugin = PlatformRegistry.get("launch")
    monkeypatch.setattr(plugin, "heal", _FakeHealWithManifest())
    monkeypatch.setattr(plugin, "rollback", _FakeRollback())

    heal_result = HealOrchestrator().start_heal(
        platform="launch",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 1,
            "skip_activity_log": True,
            "skip_publish_proof": True,
            "skip_proof": True,
        },
    )
    manifest = heal_result["manifest"]
    assert isinstance(manifest, dict)
    # Existing keys used by rollback / history consumers
    assert "created" in manifest or "heal_id" in manifest or "platform" in manifest

    rollback = HealOrchestrator().rollback(
        platform="launch",
        manifest=manifest,
        scope={"config_id": 1},
    )
    assert rollback["success"] is True
    assert "scope" in rollback
    PlatformRegistry.clear_cache()
