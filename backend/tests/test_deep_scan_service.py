"""Tests for DeepScanService."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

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
    async def test_run_deep_scan_uses_full_site_depth(self, monkeypatch):
        monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
        monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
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
                    "core.audit.deep_scan.service.RuntimeScanSession"
                ) as mock_session_cls:
                    mock_session = MagicMock()
                    mock_session_cls.return_value = mock_session
                    with patch(
                        "core.audit.coverage.stamp.stamp_live_progress_counters",
                        return_value=True,
                    ):
                        with patch.object(service, "_stamp_discovery_source"):
                            await service.run_deep_scan(request, "audit_deep", 99)

        mock_audit.assert_awaited_once()
        kwargs = mock_audit.await_args.kwargs
        assert kwargs["audit_depth"] == "all"
        assert kwargs["url"].rstrip("/") == "https://example.com"
        assert kwargs["urls"] is None
        mock_session.finish.assert_called_once()
        mock_session.stamp_request_metadata.assert_called()

    @pytest.mark.asyncio
    async def test_deep_scan_ignores_manual_interaction_scope(self, monkeypatch):
        """Deep Scan is discovery-driven — manual interaction picker must not apply."""
        monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
        monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "false")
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
                    "core.audit.deep_scan.service.RuntimeScanSession"
                ) as mock_session_cls:
                    mock_session_cls.return_value = MagicMock()
                    with patch(
                        "core.audit.coverage.stamp.stamp_live_progress_counters",
                        return_value=True,
                    ):
                        with patch.object(service, "_stamp_discovery_source"):
                            await service.run_deep_scan(
                                request,
                                "audit_deep",
                                99,
                                interaction_scope=["page_load", "button_click"],
                            )

        assert mock_audit.await_args.kwargs.get("interaction_scope") is None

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
                with patch("core.audit.deep_scan.service.RuntimeScanSession"):
                    await service.run_deep_scan(request, "audit_deep", 99)

        mock_audit.assert_not_awaited()
