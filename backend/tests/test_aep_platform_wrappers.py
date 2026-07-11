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
