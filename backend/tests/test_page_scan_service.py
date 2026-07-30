"""Tests for PageScanService (ScanRouter page_scan pipeline)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.audit.page_scan.service import PageScanService
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
        "scan_type": "page_scan",
        "audit_depth": "single",
        "audit_type": "launch",
        "urls": ["https://example.com", "https://example.com/about"],
    }
    payload.update(overrides)
    return AnalyticsPresenceAuditRequest(**payload)


class TestPageScanService:
    @pytest.mark.asyncio
    async def test_run_page_scan_preserves_urls_and_depth(self):
        service = PageScanService()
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
                    "core.audit.page_scan.service.stamp_runtime_scan_metadata"
                ) as mock_stamp:
                    await service.run_page_scan(
                        request,
                        "audit_page",
                        55,
                        interaction_scope=["page_load", "button_click"],
                    )

        mock_audit.assert_awaited_once()
        kwargs = mock_audit.await_args.kwargs
        assert kwargs["audit_depth"] == "single"
        assert kwargs["urls"] == ["https://example.com", "https://example.com/about"]
        assert kwargs["interaction_scope"] == ["page_load", "button_click"]
        assert kwargs["audit_session_id"] == "audit_page"
        assert kwargs["audit_id"] == 55
        mock_stamp.assert_called_once_with(
            audit_id=55,
            audit_session_id="audit_page",
            scan_type="page_scan",
        )

    @pytest.mark.asyncio
    async def test_run_page_scan_full_site_uses_all_depth(self):
        service = PageScanService()
        request = _request(audit_depth="all", urls=None)

        with patch(
            "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
            return_value=False,
        ):
            with patch(
                "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                new_callable=AsyncMock,
            ) as mock_audit:
                with patch("core.audit.page_scan.service.stamp_runtime_scan_metadata"):
                    await service.run_page_scan(request, "audit_page_all", 56)

        kwargs = mock_audit.await_args.kwargs
        assert kwargs["audit_depth"] == "all"

    @pytest.mark.asyncio
    async def test_run_page_scan_skips_when_cancelled(self):
        service = PageScanService()
        request = _request()

        with patch(
            "core.audit.orchestrator.AuditOrchestrator.is_audit_cancelled",
            return_value=True,
        ):
            with patch(
                "core.audit.orchestrator.AuditOrchestrator.create_comprehensive_audit",
                new_callable=AsyncMock,
            ) as mock_audit:
                with patch(
                    "core.audit.page_scan.service.stamp_runtime_scan_metadata"
                ) as mock_stamp:
                    await service.run_page_scan(request, "audit_cancelled", 1)

        mock_audit.assert_not_awaited()
        mock_stamp.assert_not_called()
