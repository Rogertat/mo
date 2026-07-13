"""Unit tests for PlatformRegistry + capabilities (Step 2.2)."""

from __future__ import annotations

import asyncio

import pytest

from core.platform.capabilities import all_capabilities, get_capabilities, supports
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_GTM, PLATFORM_LAUNCH
from core.platform.interfaces import (
    IAuditAdapter,
    IDeployClient,
    IHealExecutor,
    IProofDriver,
    IPublishService,
    IRollback,
    IScanDetector,
)
from core.platform.registry import PlatformPlugin, PlatformRegistry


@pytest.fixture(autouse=True)
def _clear_registry_cache():
    PlatformRegistry.clear_cache()
    yield
    PlatformRegistry.clear_cache()


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("launch", PLATFORM_LAUNCH),
        ("adobe_launch", PLATFORM_LAUNCH),
        ("gtm", PLATFORM_GTM),
        ("aep", PLATFORM_AEP_WEBSDK),
        ("websdk", PLATFORM_AEP_WEBSDK),
    ],
)
def test_registry_get_normalizes_aliases(raw, expected):
    plugin = PlatformRegistry.get(raw)
    assert isinstance(plugin, PlatformPlugin)
    assert plugin.id == expected


def test_registry_get_unknown_raises():
    with pytest.raises(ValueError):
        PlatformRegistry.get("unknown_platform")


def test_registry_try_get_unknown_returns_none():
    assert PlatformRegistry.try_get("unknown_platform") is None


def test_plugin_exposes_all_interfaces():
    plugin = PlatformRegistry.get("launch")
    assert isinstance(plugin.audit, IAuditAdapter)
    assert isinstance(plugin.scan, IScanDetector)
    assert isinstance(plugin.deploy, IDeployClient)
    assert isinstance(plugin.heal, IHealExecutor)
    assert isinstance(plugin.publish, IPublishService)
    assert isinstance(plugin.proof, IProofDriver)
    assert isinstance(plugin.rollback, IRollback)


@pytest.mark.parametrize("platform_id", ["launch", "gtm", "aep_websdk"])
def test_registry_audit_adapters_are_wired(platform_id):
    from core.platform.registry import _NotImplementedAuditAdapter

    plugin = PlatformRegistry.get(platform_id)
    assert not isinstance(plugin.audit, _NotImplementedAuditAdapter)
    assert hasattr(plugin.audit, "create_engine")
    assert isinstance(plugin.audit, IAuditAdapter)
    engine = plugin.audit.create_engine(None, None, None)
    assert engine is not None
    # Protocol surface accepts injected scenario_results without running Playwright
    assert plugin.audit.run("https://example.com", None, {"scenario_results": [{"id": "x"}]}) == [
        {"id": "x"}
    ]


def test_publish_services_are_wired_not_stubs():
    """Step 2.6 P3 — real IPublishService wrappers (not Option B stub)."""
    from core.platform.aep_websdk.publish import AepPublishService
    from core.platform.gtm.publish import GtmPublishService
    from core.platform.launch.publish import LaunchPublishService
    from core.platform.registry import _NotImplementedPublishService

    mapping = {
        "launch": LaunchPublishService,
        "gtm": GtmPublishService,
        "aep_websdk": AepPublishService,
    }
    for pid, cls in mapping.items():
        plugin = PlatformRegistry.get(pid)
        assert not isinstance(plugin.publish, _NotImplementedPublishService)
        assert isinstance(plugin.publish, cls)
        assert isinstance(plugin.publish, IPublishService)
        # Missing context → skipped (no crash); already-published → idempotent.
        skipped = plugin.publish.publish({}, "staging")
        assert skipped["status"] == "skipped"
        assert skipped["reason"] == "missing_publish_context"
        already = plugin.publish.publish(
            {"publish": {"status": "published", "library_id": "LB1"}},
            "staging",
        )
        assert already["status"] == "already_published"


@pytest.mark.parametrize("platform_id", ["launch", "gtm", "aep_websdk"])
def test_registry_deploy_and_scan_are_wired(platform_id):
    from core.platform.registry import (
        _NotImplementedDeployClient,
        _NotImplementedScanDetector,
    )

    plugin = PlatformRegistry.get(platform_id)
    assert not isinstance(plugin.deploy, _NotImplementedDeployClient)
    assert not isinstance(plugin.scan, _NotImplementedScanDetector)
    assert isinstance(plugin.deploy, IDeployClient)
    assert isinstance(plugin.scan, IScanDetector)
    configured = plugin.deploy.configure({"access_token": "tok", "bearer_token": "tok"})
    assert configured["status"] == "configured"
    assert configured["platform"] in {platform_id, "launch", "gtm", "aep_websdk"}
    scanned = plugin.scan.detect({"detected": True, "hasSatellite": True, "hasDataLayer": True, "hasAlloy": True})
    assert scanned["detected"] is True
    assert scanned["platform"] == plugin.id


def test_registry_caches_singleton_per_platform():
    a = PlatformRegistry.get("launch")
    b = PlatformRegistry.get("adobe_launch")
    assert a is b


def test_honest_capabilities_launch():
    caps = get_capabilities("adobe_launch")
    assert caps["audit"] is True
    assert caps["heal"] is True
    assert caps["publish"] is True
    assert caps["proof"] is True
    assert caps["rollback"] is True


def test_honest_capabilities_gtm_proof_true():
    caps = get_capabilities("gtm")
    assert caps["audit"] is True
    assert caps["heal"] is True
    assert caps["publish"] is True
    assert caps["proof"] is True
    assert supports("gtm", "proof") is True


def test_honest_capabilities_aep_heal_true():
    caps = get_capabilities("aep_websdk")
    assert caps["audit"] is True
    assert caps["heal"] is True
    assert caps["proof"] is True
    assert caps["rollback"] is True
    assert supports("aep_websdk", "heal") is True
    assert supports("aep", "proof") is True


def test_plugin_capabilities_matches_matrix():
    plugin = PlatformRegistry.get("gtm")
    assert plugin.capabilities() == get_capabilities("gtm")


def test_all_capabilities_covers_three_platforms():
    matrix = all_capabilities()
    assert set(matrix.keys()) == {PLATFORM_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK}


def test_gtm_proof_driver_runs_with_injected_page_data():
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
