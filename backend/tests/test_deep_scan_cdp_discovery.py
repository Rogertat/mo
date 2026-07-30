"""Tests for Deep Scan CDP discovery flag + service wiring."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.audit.deep_scan.cdp_bfs_crawler import cdp_deep_discovery_enabled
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


def test_cdp_deep_discovery_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY", raising=False)
    assert cdp_deep_discovery_enabled() is False


def test_cdp_deep_discovery_enabled_flag(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    assert cdp_deep_discovery_enabled() is True


@pytest.mark.asyncio
async def test_deep_scan_default_uses_legacy_crawler_path(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY", raising=False)
    service = DeepScanService()
    request = _request()

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
            new_callable=AsyncMock,
        ) as mock_audit:
            with patch(
                "core.audit.deep_scan.service.stamp_runtime_scan_metadata"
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
async def test_deep_scan_uses_cdp_urls_when_flagged(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
    service = DeepScanService()
    request = _request()
    discovered = ["https://example.com/", "https://example.com/about"]

    with patch(
        "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
        return_value=False,
    ):
        with patch(
            "core.browser.nodriver_pool.nodriver_enabled",
            return_value=True,
        ):
            with patch(
                "core.audit.deep_scan.cdp_bfs_crawler.discover_urls_cdp_bfs",
                new_callable=AsyncMock,
                return_value=discovered,
            ):
                with patch(
                    "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                    new_callable=AsyncMock,
                ) as mock_audit:
                    with patch(
                        "core.audit.deep_scan.service.stamp_runtime_scan_metadata"
                    ):
                        with patch.object(service, "_stamp_discovery_source") as mock_src:
                            await service.run_deep_scan(
                                request,
                                "audit_deep",
                                99,
                                interaction_scope=["page_load"],
                            )

    kwargs = mock_audit.await_args.kwargs
    assert kwargs["urls"] == discovered
    assert mock_src.call_args.kwargs["discovery_source"] == "cdp_bfs"
    assert mock_src.call_args.kwargs["discovered_count"] == 2


@pytest.mark.asyncio
async def test_deep_scan_passes_reconciled_seed_sources_to_cdp_discovery(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true")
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
                    "core.audit.deep_scan.cdp_bfs_crawler.discover_urls_cdp_bfs",
                    new_callable=AsyncMock,
                    return_value=["https://example.com/"],
                ) as mock_discover:
                    with patch(
                        "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                        new_callable=AsyncMock,
                    ):
                        with patch(
                            "core.audit.deep_scan.service.stamp_runtime_scan_metadata"
                        ):
                            with patch.object(service, "_stamp_discovery_source"):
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
