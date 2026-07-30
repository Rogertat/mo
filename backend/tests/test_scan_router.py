"""Tests for ScanRouter routing behavior."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.scan_router import ScanRouter
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
    }
    payload.update(overrides)
    return AnalyticsPresenceAuditRequest(**payload)


class TestScanRouter:
    def test_legacy_request_does_not_route(self):
        request = _request(audit_depth="single")
        assert ScanRouter.should_route(request) is False

    def test_explicit_tag_scan_routes(self):
        request = _request(scan_type="tag_scan")
        assert ScanRouter.should_route(request) is True

    def test_explicit_deep_scan_routes(self):
        request = _request(scan_type="deep_scan")
        assert ScanRouter.should_route(request) is True

    def test_explicit_page_scan_routes(self):
        request = _request(
            scan_type="page_scan",
            urls=["https://example.com"],
        )
        assert ScanRouter.should_route(request) is True

    @pytest.mark.asyncio
    async def test_start_scan_dispatches_tag_scan_service(self):
        request = _request(scan_type="tag_scan", audit_type="launch")
        with patch(
            "core.audit.tag_scan.service.TagScanService.run_tag_scan",
            new_callable=AsyncMock,
        ) as mock_run:
            await ScanRouter.start_scan(request, "audit_test", 42)
            mock_run.assert_awaited_once_with(
                request,
                "audit_test",
                42,
                actor_user_id=None,
                actor_email=None,
                interaction_scope=None,
                show_infrastructure_issues=False,
            )

    @pytest.mark.asyncio
    async def test_start_scan_dispatches_deep_scan_service(self):
        request = _request(scan_type="deep_scan", audit_type="launch")
        with patch(
            "core.audit.deep_scan.service.DeepScanService.run_deep_scan",
            new_callable=AsyncMock,
        ) as mock_run:
            await ScanRouter.start_scan(request, "audit_test", 42)
            mock_run.assert_awaited_once_with(
                request,
                "audit_test",
                42,
                actor_user_id=None,
                actor_email=None,
                interaction_scope=None,
                show_infrastructure_issues=False,
            )

    @pytest.mark.asyncio
    async def test_start_scan_dispatches_page_scan_service(self):
        request = _request(
            scan_type="page_scan",
            urls=["https://example.com"],
            audit_type="launch",
        )
        with patch(
            "core.audit.page_scan.service.PageScanService.run_page_scan",
            new_callable=AsyncMock,
        ) as mock_run:
            await ScanRouter.start_scan(request, "audit_test", 42)
            mock_run.assert_awaited_once_with(
                request,
                "audit_test",
                42,
                actor_user_id=None,
                actor_email=None,
                interaction_scope=None,
                show_infrastructure_issues=False,
            )

    @pytest.mark.asyncio
    async def test_start_scan_rejects_unhandled_scan_type(self):
        request = MagicMock()
        request.scan_type = "unknown_scan"
        # Bypass pydantic; force an unsupported type through resolve_scan_type
        with patch(
            "core.audit.scan_router.resolve_scan_type",
            return_value="unknown_scan",
        ):
            with pytest.raises(ValueError, match="does not handle scan_type"):
                await ScanRouter.start_scan(request, "audit_test", 7)

    def test_schedule_in_executor_uses_scan_router_thread(self):
        request = _request(scan_type="tag_scan")
        loop = MagicMock()
        with patch("core.audit.scan_router.ScanRouter._run_in_thread") as mock_thread:
            ScanRouter.schedule_in_executor(loop, request, "audit_sched", 99)
            loop.run_in_executor.assert_called_once()
            args = loop.run_in_executor.call_args[0]
            assert args[1] is ScanRouter._run_in_thread
            assert args[2] is request
            assert args[3] == "audit_sched"
            assert args[4] == 99
            mock_thread.assert_not_called()

    def test_controller_legacy_path_unchanged(self):
        from controllers import base_controller

        request = _request(audit_depth="25")
        assert ScanRouter.should_route(request) is False
        assert base_controller._run_audit_in_thread is not None

    def test_scheduler_legacy_path_unchanged(self):
        request = _request(audit_depth="single")
        assert ScanRouter.should_route(request) is False

    def test_scheduler_tag_scan_uses_scan_router(self):
        from core.audit import scheduler

        schedule = MagicMock()
        schedule.project_id = 1
        schedule.target_url = "https://example.com"
        schedule.audit_depth = "single"
        schedule.audit_type = "launch"

        session = MagicMock()
        audit_record = MagicMock()
        audit_record.id = 12
        session.refresh = MagicMock()

        loop = MagicMock()
        request = _request(scan_type="tag_scan")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(ScanRouter, "should_route", return_value=True):
                with patch.object(ScanRouter, "schedule_in_executor") as mock_schedule:
                    with patch(
                        "controllers.base_controller._run_audit_in_thread"
                    ) as mock_legacy:
                        with patch(
                            "core.audit.scheduler.asyncio.get_running_loop",
                            return_value=loop,
                        ):
                            scheduler._start_scheduled_audit(session, schedule)

        mock_schedule.assert_called_once()
        mock_legacy.assert_not_called()
        loop.run_in_executor.assert_not_called()
