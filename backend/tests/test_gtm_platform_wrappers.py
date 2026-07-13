"""Unit tests for GTM plugin wrappers (Step 2.4)."""

from __future__ import annotations

import asyncio

from core.platform.gtm.heal_executor import GtmHealExecutor
from core.platform.gtm.heal_proof_driver import GtmProofDriver
from core.platform.gtm.rollback_executor import GtmRollback
from core.platform.interfaces import IHealExecutor, IProofDriver, IRollback
from core.platform.registry import PlatformRegistry


def test_gtm_wrappers_satisfy_protocols():
    assert isinstance(GtmHealExecutor(), IHealExecutor)
    assert isinstance(GtmRollback(), IRollback)
    assert isinstance(GtmProofDriver(), IProofDriver)


def test_registry_gtm_uses_concrete_wrappers():
    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("gtm")
    assert isinstance(plugin.heal, GtmHealExecutor)
    assert isinstance(plugin.rollback, GtmRollback)
    assert isinstance(plugin.proof, GtmProofDriver)
    PlatformRegistry.clear_cache()


def test_gtm_proof_driver_passes_with_injected_page_data():
    result = asyncio.run(
        GtmProofDriver().verify(
            "https://example.com",
            {
                "page_data": {
                    "detected": True,
                    "gtm_container_detected": True,
                    "data_layer": [{"event": "page_view"}],
                    "ga4_events": [{"event_name": "page_view"}],
                    "formtype": [{"Form": "No"}],
                }
            },
        )
    )
    assert result["status"] == "passed"
    assert result["reason"] == "g_collect_and_datalayer_ok"


def test_gtm_rollback_missing_db_skips():
    result = GtmRollback().revert({"event_names": ["formLoad"]}, {})
    assert result["skipped"] is True
    assert result["reason"] == "missing_db_in_scope"
