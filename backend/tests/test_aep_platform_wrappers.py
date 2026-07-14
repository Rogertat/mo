"""Unit tests for AEP plugin wrappers (Step 2.5)."""

from __future__ import annotations

import asyncio

from core.platform.aep_websdk.heal_proof_driver import AepProofDriver
from core.platform.aep_websdk.plugin_heal_executor import AepHealExecutor
from core.platform.aep_websdk.rollback_executor import AepRollback
from core.platform.interfaces import IHealExecutor, IProofDriver, IRollback
from core.platform.registry import PlatformRegistry


def test_aep_wrappers_satisfy_protocols():
    assert isinstance(AepHealExecutor(), IHealExecutor)
    assert isinstance(AepRollback(), IRollback)
    assert isinstance(AepProofDriver(), IProofDriver)


def test_registry_aep_uses_concrete_wrappers():
    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("aep")
    assert isinstance(plugin.heal, AepHealExecutor)
    assert isinstance(plugin.rollback, AepRollback)
    assert isinstance(plugin.proof, AepProofDriver)
    PlatformRegistry.clear_cache()


def test_aep_rollback_missing_client_skips():
    result = AepRollback().revert({"property_id": "PR1"}, {})
    assert result["skipped"] is True
    assert result["reason"] == "missing_tags_client_in_scope"


def test_aep_heal_executor_precomputed():
    result = AepHealExecutor().execute(
        [],
        {"_precomputed_result": {"status": "HEALED", "platform": "aep_websdk"}},
    )
    assert result["status"] == "HEALED"


def test_aep_proof_unverifiable_without_contract():
    result = asyncio.run(AepProofDriver().verify("https://example.com", None))
    assert result["status"] == "unverifiable"


def test_aep_heal_executor_production_path_calls_implement(monkeypatch):
    """Phase 3.3 — config_id + credentials routes through execute_implementation."""
    from types import SimpleNamespace

    calls = {}

    async def _fake_impl(implementation_id, request, config_id):
        calls["implementation_id"] = implementation_id
        calls["config_id"] = config_id
        calls["property_id"] = request.existing_property_id
        calls["marker"] = (request.xdr_config or {}).get("aep_websdk_heal")

    def _fake_completion(config_id):
        return {
            "flow": "aep_websdk_heal",
            "heal_plan": {"fixes": [{"scenario_id": "aep_button_click_tracking"}]},
            "aep_heal_manifest": {"created": [], "platform": "aep_websdk"},
            "correlation_id": "c1",
            "heal_url": "https://site.example",
        }

    monkeypatch.setattr(
        "core.deploy.orchestrator.execute_implementation",
        _fake_impl,
    )
    monkeypatch.setattr(
        "core.platform.aep_websdk.plugin_heal_executor._load_completion_details",
        _fake_completion,
    )

    impl_req = SimpleNamespace(
        credentials=SimpleNamespace(),
        xdr_config={"aep_websdk_heal": "aep web sdk heal"},
        heal_context={"scenario_ids": ["aep_button_click_tracking"]},
        existing_property_id="PR123",
        healed_by_email=None,
        healed_by_user_id=None,
    )

    result = asyncio.run(
        AepHealExecutor().execute_async(
            [],
            {
                "config_id": 42,
                "implementation_id": "aep_impl_42",
                "project_id": 7,
                "implementation_request": impl_req,
                "heal_context": {"scenario_ids": ["aep_button_click_tracking"]},
                "skip_activity_log": True,
                "skip_proof": True,
            },
        )
    )
    assert calls["implementation_id"] == "aep_impl_42"
    assert calls["config_id"] == 42
    assert calls["property_id"] == "PR123"
    assert result["status"] == "completed"
    assert result["platform"] == "aep_websdk"
    assert result["flow"] == "aep_websdk_heal"
    assert isinstance(result.get("manifest"), dict)
