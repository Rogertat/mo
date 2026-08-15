"""Tests for Deep Scan CDP discovery flag + service wiring."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.deep_scan.cdp_bfs_crawler import (
    DiscoveryResult,
    cdp_deep_discovery_enabled,
)
from core.audit.deep_scan.service import DeepScanService
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
        "scan_type": "deep_scan",
        "audit_depth": "all",
        "audit_type": "launch",
    }
    payload.update(overrides)
    return AnalyticsPresenceAuditRequest(**payload)


def test_cdp_deep_discovery_enabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY", raising=False)
    assert cdp_deep_discovery_enabled() is True


def test_cdp_deep_discovery_can_be_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
    assert cdp_deep_discovery_enabled() is False


def test_cdp_deep_discovery_enabled_flag(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    assert cdp_deep_discovery_enabled() is True


@pytest.mark.asyncio
async def test_deep_scan_default_uses_legacy_when_nodriver_off(monkeypatch):
    """Feature-flagged CDP default still requires nodriver; else legacy crawler."""
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
    service = DeepScanService()
    request = _request()

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=False,
        ):
            with patch(
                "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                new_callable=AsyncMock,
            ) as mock_audit:
                with patch(
                    "core.audit.deep_scan.service.RuntimeScanSession"
                ):
                    with patch(
                        "core.audit.coverage.stamp.stamp_live_progress_counters",
                        return_value=True,
                    ):
                        with patch.object(service, "_stamp_discovery_source") as mock_src:
                            await service.run_deep_scan(
                                request,
                                "audit_deep",
                                99,
                                interaction_scope=["page_load"],
                            )

    kwargs = mock_audit.await_args.kwargs
    assert kwargs["urls"] is None
    assert kwargs["audit_depth"] == "all"
    mock_src.assert_called_once()
    assert mock_src.call_args.kwargs["discovery_source"] == "legacy_http_crawler"


@pytest.mark.asyncio
async def test_deep_scan_explicit_false_forces_legacy(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
    service = DeepScanService()
    request = _request()

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=True,
        ):
            with patch(
                "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                new_callable=AsyncMock,
            ) as mock_audit:
                with patch("core.audit.deep_scan.service.RuntimeScanSession"):
                    with patch.object(service, "_stamp_discovery_source") as mock_src:
                        await service.run_deep_scan(
                            request,
                            "audit_deep",
                            99,
                            interaction_scope=["page_load"],
                        )

    assert mock_audit.await_args.kwargs["urls"] is None
    assert mock_src.call_args.kwargs["discovery_source"] == "legacy_http_crawler"


@pytest.mark.asyncio
async def test_deep_scan_uses_cdp_urls_when_flagged(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
    service = DeepScanService()
    request = _request()
    discovered = DiscoveryResult(
        urls=["https://example.com/", "https://example.com/about"],
        frontier_empty=True,
        visited=["https://example.com/", "https://example.com/about"],
    )

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=True,
        ):
            with patch(
                "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery",
                new_callable=AsyncMock,
                return_value=discovered,
            ):
                with patch(
                    "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                    new_callable=AsyncMock,
                ) as mock_audit:
                    with patch(
                        "core.audit.deep_scan.service.RuntimeScanSession"
                    ):
                        with patch.object(service, "_stamp_discovery_source") as mock_src:
                            with patch.object(
                                service,
                                "_persist_discovery_ledger",
                                return_value={"pages_written": 2},
                            ) as mock_ledger:
                                await service.run_deep_scan(
                                    request,
                                    "audit_deep",
                                    99,
                                    interaction_scope=["page_load"],
                                )

    kwargs = mock_audit.await_args.kwargs
    assert kwargs["urls"] == discovered.urls
    assert mock_src.call_args.kwargs["discovery_source"] == "cdp_bfs"
    assert mock_src.call_args.kwargs["discovered_count"] == 2
    mock_ledger.assert_called_once()


@pytest.mark.asyncio
async def test_deep_scan_passes_reconciled_seed_sources_to_cdp_discovery(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
    service = DeepScanService()
    request = _request(inventory_seeds=["https://example.com/promo"])

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=True,
        ):
            with patch(
                "core.audit.deep_scan.inventory_reconciler.collect_seed_inventory",
                new_callable=AsyncMock,
                return_value={
                    "entry": ["https://example.com/"],
                    "inventory_seeds": ["https://example.com/promo"],
                    "sitemap": ["https://example.com/sitemap-only"],
                    "historical": ["https://example.com/old"],
                },
            ):
                with patch(
                    "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery",
                    new_callable=AsyncMock,
                    return_value=DiscoveryResult(
                        urls=["https://example.com/"],
                        frontier_empty=True,
                    ),
                ) as mock_discover:
                    with patch(
                        "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                        new_callable=AsyncMock,
                    ):
                        with patch(
                            "core.audit.deep_scan.service.RuntimeScanSession"
                        ):
                            with patch.object(service, "_stamp_discovery_source"):
                                with patch.object(
                                    service,
                                    "_persist_discovery_ledger",
                                    return_value={"pages_written": 1},
                                ):
                                    await service.run_deep_scan(
                                        request,
                                        "audit_deep",
                                        99,
                                        interaction_scope=["page_load"],
                                    )

    assert mock_discover.await_args.kwargs["seed_urls"] == [
        "https://example.com/promo",
        "https://example.com/sitemap-only",
        "https://example.com/old",
    ]


@pytest.mark.asyncio
async def test_deep_scan_persists_orphan_seeds_in_inventory(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
    service = DeepScanService()
    request = _request(inventory_seeds=["https://example.com/orphan"])

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=True,
        ):
            with patch(
                "core.audit.deep_scan.inventory_reconciler.collect_seed_inventory",
                new_callable=AsyncMock,
                return_value={
                    "entry": ["https://example.com/"],
                    "inventory_seeds": ["https://example.com/orphan"],
                    "sitemap": [],
                    "historical": [],
                },
            ):
                with patch(
                    "core.audit.deep_scan.cdp_bfs_crawler.run_cdp_bfs_discovery",
                    new_callable=AsyncMock,
                    return_value=DiscoveryResult(
                        urls=["https://example.com/"],
                        frontier_empty=True,
                    ),
                ):
                    with patch(
                        "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                        new_callable=AsyncMock,
                    ) as mock_audit:
                        with patch(
                            "core.audit.deep_scan.service.RuntimeScanSession"
                        ):
                            with patch.object(service, "_stamp_discovery_source") as mock_src:
                                with patch.object(
                                    service,
                                    "_persist_discovery_ledger",
                                    return_value={"pages_written": 2, "orphans": 1},
                                ):
                                    await service.run_deep_scan(
                                        request,
                                        "audit_deep",
                                        99,
                                        interaction_scope=["page_load"],
                                    )

    urls = mock_audit.await_args.kwargs["urls"]
    assert "https://example.com/" in urls
    assert "https://example.com/orphan" in urls
    meta = mock_src.call_args.kwargs["reconciliation_meta"]
    assert meta["orphan_candidate_count"] == 1
    assert meta["bfs_frontier_empty"] is True
