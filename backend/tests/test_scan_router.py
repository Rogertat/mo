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
        from core.audit.audit_thread_runner import run_audit_in_thread

        request = _request(audit_depth="25")
        assert ScanRouter.should_route(request) is False
        assert run_audit_in_thread is not None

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
        schedule.id = 7
        schedule.scan_type = "tag_scan"
        schedule.target_urls_json = None
        schedule.interaction_scope = None

        session = MagicMock()

        def _refresh_tag(obj):
            obj.id = 12

        session.refresh = MagicMock(side_effect=_refresh_tag)

        loop = MagicMock()
        loop.is_running.return_value = True
        request = _request(scan_type="tag_scan")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(scheduler, "try_enqueue_durable_scheduled_scan", return_value=None):
                with patch(
                    "core.jobs.audit_task_config.durable_orchestration_enabled",
                    return_value=True,
                ):
                    with patch(
                        "core.jobs.audit_task_config.schedule_use_inprocess_executor",
                        return_value=True,
                    ):
                        with patch.object(ScanRouter, "should_route", return_value=True):
                            with patch.object(ScanRouter, "schedule_in_executor") as mock_schedule:
                                with patch(
                                    "core.audit.audit_thread_runner.run_audit_in_thread"
                                ) as mock_legacy:
                                    with patch(
                                        "core.audit.scheduler.asyncio.get_running_loop",
                                        return_value=loop,
                                    ):
                                        with patch.object(scheduler, "_stamp_schedule_trigger_meta"):
                                            scheduler._start_scheduled_audit(session, schedule)

        mock_schedule.assert_called_once()
        mock_legacy.assert_not_called()
        loop.run_in_executor.assert_not_called()

    def test_scheduler_tag_scan_durable_enqueue_failure_does_not_fallback(self):
        """Tag Scan fail-loud when durable is on and in-process escape hatch is off."""
        from core.audit import scheduler

        schedule = MagicMock()
        schedule.project_id = 1
        schedule.target_url = "https://example.com"
        schedule.audit_depth = "single"
        schedule.audit_type = "gtm"
        schedule.id = 66
        schedule.scan_type = "tag_scan"
        schedule.target_urls_json = None
        schedule.interaction_scope = None

        session = MagicMock()

        def _refresh_tag(obj):
            obj.id = 1500

        session.refresh = MagicMock(side_effect=_refresh_tag)
        request = _request(scan_type="tag_scan")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(scheduler, "try_enqueue_durable_scheduled_scan", return_value=None):
                with patch(
                    "core.jobs.audit_task_config.durable_orchestration_enabled",
                    return_value=True,
                ):
                    with patch(
                        "core.jobs.audit_task_config.schedule_use_inprocess_executor",
                        return_value=False,
                    ):
                        with patch.object(
                            scheduler, "_fail_scheduled_durable_enqueue"
                        ) as mock_fail:
                            with patch.object(
                                scheduler, "_dispatch_in_background"
                            ) as mock_dispatch:
                                session_id = scheduler._start_scheduled_audit(
                                    session, schedule
                                )

        assert session_id["ok"] is False
        assert session_id["audit_session_id"].startswith("audit_")
        mock_fail.assert_called_once()
        assert mock_fail.call_args.kwargs.get("scan_type") == "tag_scan"
        mock_dispatch.assert_not_called()

    def test_scheduler_deep_scan_durable_enqueue_failure_does_not_fallback(self):
        """Deep Scan must not take fragile Beat in-process when durable is on."""
        from core.audit import scheduler

        schedule = MagicMock()
        schedule.project_id = 1
        schedule.target_url = "https://example.com"
        schedule.audit_depth = "entire"
        schedule.audit_type = "launch"
        schedule.id = 67
        schedule.scan_type = "deep_scan"
        schedule.target_urls_json = None
        schedule.interaction_scope = None

        session = MagicMock()

        def _refresh_deep(obj):
            obj.id = 1501

        session.refresh = MagicMock(side_effect=_refresh_deep)
        request = _request(scan_type="deep_scan", audit_depth="entire")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(scheduler, "try_enqueue_durable_scheduled_scan", return_value=None):
                with patch(
                    "core.jobs.audit_task_config.durable_orchestration_enabled",
                    return_value=True,
                ):
                    with patch.object(
                        scheduler, "_fail_scheduled_durable_enqueue"
                    ) as mock_fail:
                        with patch.object(
                            scheduler, "_dispatch_in_background"
                        ) as mock_dispatch:
                            session_id = scheduler._start_scheduled_audit(
                                session, schedule
                            )

        assert session_id["ok"] is False
        assert session_id["audit_session_id"].startswith("audit_")
        mock_fail.assert_called_once()
        assert mock_fail.call_args.kwargs.get("scan_type") == "deep_scan"
        mock_dispatch.assert_not_called()

    def test_scheduler_page_scan_durable_enqueue_failure_does_not_fallback(self):
        """Page Scan must not take in-process PageScanService when durable is on."""
        from core.audit import scheduler

        schedule = MagicMock()
        schedule.project_id = 1
        schedule.target_url = "https://example.com"
        schedule.audit_depth = "single"
        schedule.audit_type = "aep_websdk"
        schedule.id = 65
        schedule.scan_type = "page_scan"
        schedule.target_urls_json = ["https://example.com"]
        schedule.interaction_scope = ["scroll", "click"]

        session = MagicMock()

        def _refresh_page(obj):
            obj.id = 1498

        session.refresh = MagicMock(side_effect=_refresh_page)
        request = _request(scan_type="page_scan", audit_depth="single")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(scheduler, "try_enqueue_durable_scheduled_scan", return_value=None):
                with patch(
                    "core.jobs.audit_task_config.durable_orchestration_enabled",
                    return_value=True,
                ):
                    with patch.object(
                        scheduler, "_fail_scheduled_durable_enqueue"
                    ) as mock_fail:
                        with patch.object(
                            scheduler, "_dispatch_in_background"
                        ) as mock_dispatch:
                            with patch.object(ScanRouter, "schedule_in_executor") as mock_schedule:
                                session_id = scheduler._start_scheduled_audit(
                                    session, schedule
                                )

        assert session_id["ok"] is False
        assert session_id["audit_session_id"].startswith("audit_")
        mock_fail.assert_called_once()
        assert mock_fail.call_args.kwargs.get("scan_type") == "page_scan"
        mock_dispatch.assert_not_called()
        mock_schedule.assert_not_called()

    def test_scheduler_durable_enqueue_skips_fastapi_loop(self):
        from core.audit import scheduler

        schedule = MagicMock()
        schedule.project_id = 1
        schedule.target_url = "https://example.com"
        schedule.audit_depth = "entire"
        schedule.audit_type = "launch"
        schedule.id = 3
        schedule.scan_type = "deep_scan"
        schedule.target_urls_json = None
        schedule.interaction_scope = None

        session = MagicMock()

        def _refresh_deep(obj):
            obj.id = 44

        session.refresh = MagicMock(side_effect=_refresh_deep)
        request = _request(scan_type="deep_scan", audit_depth="entire")

        with patch.object(scheduler, "AnalyticsPresenceAuditRequest", return_value=request):
            with patch.object(
                scheduler, "try_enqueue_durable_scheduled_scan", return_value="celery-task-1"
            ) as mock_enqueue:
                with patch.object(ScanRouter, "schedule_in_executor") as mock_schedule:
                    with patch(
                        "core.audit.scheduler.asyncio.get_running_loop",
                        side_effect=RuntimeError("no loop"),
                    ):
                        session_id = scheduler._start_scheduled_audit(session, schedule)

        assert session_id["ok"] is True
        assert session_id["audit_session_id"].startswith("audit_")
        assert session_id["celery_task_id"] == "celery-task-1"
        mock_enqueue.assert_called_once()
        mock_schedule.assert_not_called()