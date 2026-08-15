"""Phase 3.2 — GtmProofDriver.verify (g/collect + dataLayer) in the heal loop."""

from __future__ import annotations

import asyncio

import pytest

from core.heal.orchestrator import HealOrchestrator
from core.platform.capabilities import get_capabilities, supports
from core.platform.gtm.heal_proof_driver import GtmProofDriver
from core.platform.interfaces import IProofDriver
from core.platform.registry import PlatformRegistry


def test_gtm_proof_capability_enabled():
    caps = get_capabilities("gtm")
    assert caps["proof"] is True
    assert supports("gtm", "proof") is True


def test_gtm_proof_driver_is_iprotocol():
    assert isinstance(GtmProofDriver(), IProofDriver)


@pytest.mark.asyncio
async def test_gtm_proof_passes_with_page_view_and_expected_event():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "expected_events": ["cta_click"],
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "page_view"}, {"event": "cta_click"}],
                "ga4_events": [
                    {"event_name": "page_view"},
                    {"en": "cta_click"},
                ],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "passed"
    assert result["evidence"]["gtm_present"] is True
    assert "cta_click" in result["evidence"]["observed_events"]


@pytest.mark.asyncio
async def test_gtm_heal_proof_unverifiable_when_only_interaction_events():
    """Post-heal page collect cannot prove clicks/forms — must not claim VERIFIED."""
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "click.cta",
                        "expected_contract": {"datalayer_event_name": "cta_click"},
                    }
                ]
            },
            "deploy_manifest": {"event_names": ["page_view", "cta_click", "form_submit"]},
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "gtm.js"}, {"event": "page_view"}],
                "ga4_events": [{"event_name": "page_view"}],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "unverifiable"
    assert result["evidence"]["heal_proof"] is True
    assert "cta_click" in result["evidence"]["skipped_interaction_events"]
    assert result["reason"] == "interaction_events_not_provable_via_page_collect"


@pytest.mark.asyncio
async def test_gtm_heal_proof_passes_when_swipe_event_observed():
    """Swipe heals are driven during collect — observed en=swipe is a definitive PASS."""
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cdp_gtm_swipe_1",
                        "interaction_filter_key": "swipe",
                        "expected_contract": {"datalayer_event_name": "swipe"},
                    }
                ]
            },
            "expected_events": ["swipe"],
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "swipe"}],
                "ga4_events": [{"en": "swipe"}],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "passed"
    assert "swipe" in result["evidence"]["required_events"]
    assert "swipe" not in result["evidence"]["skipped_interaction_events"]


@pytest.mark.asyncio
async def test_gtm_heal_proof_passes_when_hamburger_event_observed():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cdp_gtm_hamburger_menu_1",
                        "interaction_filter_key": "hamburger_menu",
                        "expected_contract": {"datalayer_event_name": "hamburger_menu"},
                    }
                ]
            },
            "expected_events": ["hamburger_menu"],
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "hamburger_menu"}],
                "ga4_events": [{"en": "hamburger_menu"}],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "passed"
    assert "hamburger_menu" in result["evidence"]["required_events"]


def test_gtm_proof_actions_include_navigation_filter_keys():
    from core.platform.gtm.heal_proof_driver import _proof_actions_from_contract

    actions = _proof_actions_from_contract(
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cdp_gtm_hamburger_menu_1",
                        "interaction_filter_key": "hamburger_menu",
                        "expected_contract": {"datalayer_event_name": "hamburger_menu"},
                    }
                ]
            },
            "expected_events": ["hamburger_menu"],
        }
    )
    assert "hamburger_menu" in actions

    derived = _proof_actions_from_contract(
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cdp_gtm_hamburger_menu_1",
                        "category": "Tag Presence Audit",
                    }
                ]
            },
        }
    )
    assert "hamburger_menu" in derived
    assert "clickinteraction" not in derived


@pytest.mark.asyncio
async def test_gtm_heal_proof_fails_when_swipe_event_missing():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "flow": "gtm_heal",
            "expected_events": ["swipe"],
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "page_view"}],
                "ga4_events": [{"event_name": "page_view"}],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "failed"
    assert result["evidence"]["missing_expected_events"] == ["swipe"]


@pytest.mark.asyncio
async def test_gtm_proof_fails_when_expected_event_missing():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "event_names": ["form_submit"],
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "page_view"}],
                "ga4_events": [{"event_name": "page_view"}],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "failed"
    assert result["reason"] == "proof_checks_failed"
    assert result["evidence"]["missing_expected_events"] == ["form_submit"]


@pytest.mark.asyncio
async def test_gtm_proof_fails_when_gtm_absent():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/home",
        {
            "page_data": {
                "detected": False,
                "gtm_container_detected": False,
                "data_layer": [],
                "ga4_events": [],
                "formtype": [{"Form": "No"}],
            },
        },
    )
    assert result["status"] == "failed"
    assert result["reason"] == "gtm_or_ga4_not_detected"


@pytest.mark.asyncio
async def test_gtm_proof_uses_injectable_collector():
    async def collector(url, cfg):
        return {
            "detected": True,
            "gtm_container_detected": True,
            "data_layer": [{"event": "page_view"}],
            "ga4_events": [{"en": "page_view"}, {"en": "nav_click"}],
            "formtype": [{"Form": "No"}],
        }

    driver = GtmProofDriver(collector=collector)
    result = await driver.verify(
        "https://example.com/",
        {"expected_events": ["nav_click"]},
    )
    assert result["status"] == "passed"
    assert result["evidence"]["ga4_hit_count"] == 2


@pytest.mark.asyncio
async def test_gtm_proof_collect_consent_block_is_inconclusive():
    async def consent_blocked_collector(url, cfg):
        raise RuntimeError("Consent banner blocked page interaction")

    driver = GtmProofDriver(collector=consent_blocked_collector)
    result = await driver.verify(
        "https://example.com/",
        {"expected_events": ["page_view"]},
    )
    assert result["status"] == "unverifiable"
    assert "consent" in result["reason"].lower()


def test_heal_orchestrator_gtm_proof_and_auto_rollback(monkeypatch):
    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("gtm")

    class _FakeHeal:
        def execute(self, heal_rows, config):
            return {
                "status": "completed",
                "manifest": {"created": [], "updated": []},
            }

    class _FailProof:
        async def verify(self, url, expected_contract):
            return {"status": "failed", "reason": "no_hits", "url": url}

    class _FakeRollback:
        async def rollback_async(self, *, platform, manifest, scope=None):
            return {"success": True, "platform": platform}

    monkeypatch.setattr(plugin, "heal", _FakeHeal())
    monkeypatch.setattr(plugin, "proof", _FailProof())

    import core.rollback.auto as auto_rb

    async def _fake_auto_rb(req, proof=None):
        return {"success": True, "platform": "gtm"}

    monkeypatch.setattr(auto_rb, "run_auto_rollback_for_proof", _fake_auto_rb)

    result = HealOrchestrator().start_heal(
        platform="gtm",
        heal_rows=[],
        config={
            "config_id": 1,
            "project_id": 2,
            "implementation_id": "gtm_impl_1",
            "url": "https://example.com",
            "skip_activity_log": True,
            "skip_publish": True,
            "run_proof": True,
            "rollback_on_fail": True,
            "page_data": {"detected": False},  # unused — proof stubbed
            "heal_context": {"scenario_ids": ["cta_1"], "row_keys": ["r1"]},
        },
    )
    assert result["proof"]["status"] == "failed"
    assert result["heal"]["rolled_back"] is True
    assert result["status"] == "PROOF_FAILED_ROLLED_BACK"
    assert result["manifest"]["proof"]["status"] == "failed"
    PlatformRegistry.clear_cache()


def test_registry_gtm_proof_no_longer_not_implemented():
    PlatformRegistry.clear_cache()
    plugin = PlatformRegistry.get("gtm")
    result = asyncio.run(
        plugin.proof.verify(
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
    PlatformRegistry.clear_cache()
