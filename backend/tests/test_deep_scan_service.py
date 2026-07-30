"""Tests for DeepScanService."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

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


class TestDeepScanService:
    @pytest.mark.asyncio
    async def test_run_deep_scan_uses_full_site_depth(self):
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
                ) as mock_stamp:
                    with patch.object(service, "_stamp_discovery_source"):
                        await service.run_deep_scan(request, "audit_deep", 99)

        mock_audit.assert_awaited_once()
        kwargs = mock_audit.await_args.kwargs
        assert kwargs["audit_depth"] == "all"
        assert kwargs["url"].rstrip("/") == "https://example.com"
        assert kwargs["urls"] is None
        mock_stamp.assert_called_once_with(
            audit_id=99,
            audit_session_id="audit_deep",
            scan_type="deep_scan",
        )

    @pytest.mark.asyncio
    async def test_run_deep_scan_skips_when_cancelled(self):
        service = DeepScanService()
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
                    "core.audit.deep_scan.service.stamp_runtime_scan_metadata"
                ) as mock_stamp:
                    await service.run_deep_scan(request, "audit_deep", 99)

        mock_audit.assert_not_awaited()
        mock_stamp.assert_not_called()
