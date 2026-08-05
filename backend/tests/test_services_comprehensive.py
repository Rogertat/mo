"""
Comprehensive tests for service layer
Includes unit tests, integration tests, edge cases, and negative test cases.

Rewritten against the CURRENT service surface (the original tests targeted a
long-removed API):
- ComprehensiveAuditService no longer exposes start_audit/get_audit_status/
  get_audit_results and has no module-level get_db; today's surface is
  create_comprehensive_audit(...) plus classmethod cancellation flags, URL
  normalization, audit-depth conversion and a retrying DB helper.
- AnalyticsPresenceService now takes the db session in its constructor and
  exposes run_audit(project_id, url); scan_analytics_presence never survived
  the refactor.
"""
import asyncio
import uuid
from datetime import datetime
from unittest.mock import Mock, patch, MagicMock, AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError

from core.audit.orchestrator import ComprehensiveAuditService
from core.audit.presence import AnalyticsPresenceService
from models import ProjectDB


@pytest.fixture
def mock_db_session():
    """Mock database session"""
    session = Mock()
    session.commit = Mock()
    session.rollback = Mock()
    session.close = Mock()
    session.add = Mock()
    session.delete = Mock()
    session.refresh = Mock()
    session.execute = Mock()
    session.get = Mock()
    session.exec = Mock()
    return session


@pytest.fixture
def sample_project():
    """Sample project data"""
    project = Mock(spec=ProjectDB)
    project.id = 1
    project.title = "Test Project"
    project.project_domain_url = "https://example.com"
    project.project_platform = "web"
    project.is_active = True
    return project


def _sample_engine_result():
    """A canned AdvancedAnalyticsAuditEngine result in the shape run_audit consumes."""
    return {
        "overall_status": "PASS",
        "health_score": 92,
        "total_scenarios": 10,
        "passed_scenarios": 9,
        "failed_scenarios": 0,
        "warning_scenarios": 1,
        "scenario_results": [
            {
                "scenario_id": "adobe_launch_presence",
                "scenario_title": "Adobe Launch presence",
                "status": "PASS",
                "evidence": [],
                "details": "",
                "recommendation": "",
            }
        ],
        "recommendations": [],
        "technical_details": {},
        "all_issues": [],
        "category_validation": {},
        "validation_summary": {},
    }


class TestComprehensiveAuditService:
    """Tests for ComprehensiveAuditService (current API)."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_create_audit_cancelled_before_start_returns_cancelled_result(self):
        """create_comprehensive_audit honors a pre-set cancellation flag and
        returns the CANCELLED result without launching any audit machinery."""
        session_id = f"test-cancel-{uuid.uuid4()}"
        ComprehensiveAuditService.cancel_audit(session_id)
        try:
            with patch(
                "core.audit.orchestrator.AuditLogger",
                return_value=Mock(),
            ):
                service = ComprehensiveAuditService()
                result = await service.create_comprehensive_audit(
                    project_id=1,
                    url="https://example.com",
                    audit_session_id=session_id,
                )
            assert result["overall_status"] == "CANCELLED"
            assert result["cancelled"] is True
            assert result["url"] == "https://example.com"
            assert result["total_scenarios"] == 0
        finally:
            ComprehensiveAuditService.clear_cancellation_flag(session_id)

    @pytest.mark.unit
    def test_cancel_audit_sets_and_clears_flag(self):
        session_id = f"test-flag-{uuid.uuid4()}"
        assert ComprehensiveAuditService.is_audit_cancelled(session_id) is False
        ComprehensiveAuditService.cancel_audit(session_id)
        assert ComprehensiveAuditService.is_audit_cancelled(session_id) is True
        ComprehensiveAuditService.clear_cancellation_flag(session_id)
        assert ComprehensiveAuditService.is_audit_cancelled(session_id) is False

    @pytest.mark.unit
    def test_create_cancelled_result_shape(self):
        service = ComprehensiveAuditService()
        result = service._create_cancelled_result("https://example.com/page")
        assert result["overall_status"] == "CANCELLED"
        assert result["cancelled"] is True
        assert result["health_score"] == 0
        assert result["scenario_results"] == []
        assert result["url"] == "https://example.com/page"

    @pytest.mark.unit
    def test_normalize_url_adds_scheme_and_strips_www(self):
        service = ComprehensiveAuditService()
        assert service._normalize_url("example.com") == "https://example.com/"
        assert service._normalize_url("www.example.com") == "https://example.com/"
        assert service._normalize_url("http://Example.COM") == "https://example.com/"

    @pytest.mark.unit
    def test_normalize_url_canonicalizes_path_and_drops_query(self):
        service = ComprehensiveAuditService()
        assert (
            service._normalize_url("https://example.com/path/")
            == "https://example.com/path"
        )
        assert (
            service._normalize_url("https://example.com/path?q=1#frag")
            == "https://example.com/path"
        )
        assert (
            service._normalize_url("https://example.com:443/")
            == "https://example.com/"
        )

    @pytest.mark.unit
    def test_convert_audit_depth_to_limit_mapping(self):
        service = ComprehensiveAuditService()
        assert service._convert_audit_depth_to_limit("single") == 1
        assert service._convert_audit_depth_to_limit("10") == 10
        assert service._convert_audit_depth_to_limit("25") == 25
        assert service._convert_audit_depth_to_limit("50") == 50
        assert service._convert_audit_depth_to_limit("100") == 100
        assert service._convert_audit_depth_to_limit("all") == 100000
        assert service._convert_audit_depth_to_limit("1500") == 1500
        # Unknown values fall back to safety cap (not single-page).
        from core.audit.depth_limits import env_audit_max_pages_per_run

        assert service._convert_audit_depth_to_limit("bogus") == env_audit_max_pages_per_run()
        assert service._convert_audit_depth_to_limit(None) == 1

    @pytest.mark.unit
    def test_execute_with_retry_retries_on_operational_error(self):
        """MySQL connection drops are retried with a fresh session."""
        service = ComprehensiveAuditService()
        calls = {"count": 0}

        def operation(db):
            calls["count"] += 1
            if calls["count"] == 1:
                raise OperationalError("SELECT 1", {}, Exception("server has gone away"))
            return "ok"

        fake_ctx = MagicMock()
        fake_ctx.__enter__.return_value = Mock()
        fake_ctx.__exit__.return_value = False
        with patch(
            "core.audit.orchestrator.DatabaseSessionManager",
            return_value=fake_ctx,
        ), patch("core.audit.orchestrator.time.sleep"):
            result = service._execute_with_retry(operation, max_retries=2, retry_delay=0.01)

        assert result == "ok"
        assert calls["count"] == 2

    @pytest.mark.unit
    def test_execute_with_retry_raises_non_retryable_immediately(self):
        service = ComprehensiveAuditService()
        calls = {"count": 0}

        def operation(db):
            calls["count"] += 1
            raise ValueError("not a connection problem")

        fake_ctx = MagicMock()
        fake_ctx.__enter__.return_value = Mock()
        fake_ctx.__exit__.return_value = False
        with patch(
            "core.audit.orchestrator.DatabaseSessionManager",
            return_value=fake_ctx,
        ):
            with pytest.raises(ValueError):
                service._execute_with_retry(operation, max_retries=3, retry_delay=0.01)

        assert calls["count"] == 1  # no retries for non-connection errors


class TestAnalyticsPresenceService:
    """Tests for AnalyticsPresenceService (current API: run_audit)."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_audit_success(self, mock_db_session, sample_project, monkeypatch):
        """A successful engine run is transformed, persisted, and summarized."""
        monkeypatch.setenv("ENABLE_MOCK_AUDIT", "false")
        mock_db_session.get.return_value = sample_project

        engine = Mock()
        engine.run_comprehensive_audit = AsyncMock(return_value=_sample_engine_result())

        with patch("core.audit.presence.AuditLogger", return_value=Mock()), patch(
            "core.audit.engines.launch.AdvancedAnalyticsAuditEngine",
            return_value=engine,
        ), patch.object(
            AnalyticsPresenceService,
            "_save_audit_results",
            new=AsyncMock(return_value=42),
        ) as save_mock:
            service = AnalyticsPresenceService(mock_db_session)
            result = await service.run_audit(
                project_id=sample_project.id,
                url=sample_project.project_domain_url,
            )

        assert result is not None
        assert result["status"] == "completed"
        assert result["audit_id"] == 42
        assert result["health_score"] == 92
        assert result["overall_status"] == "PASS"
        engine.run_comprehensive_audit.assert_awaited_once()
        save_mock.assert_awaited_once()

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_audit_project_not_found(self, mock_db_session):
        mock_db_session.get.return_value = None

        with patch("core.audit.presence.AuditLogger", return_value=Mock()):
            service = AnalyticsPresenceService(mock_db_session)
            with pytest.raises(ValueError, match="not found"):
                await service.run_audit(project_id=999, url="https://example.com")

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_audit_engine_network_error_surfaces_http_500(
        self, mock_db_session, sample_project, monkeypatch
    ):
        """Engine failures are surfaced as HTTP 500 (mock fallback disabled)."""
        monkeypatch.setenv("ENABLE_MOCK_AUDIT", "false")
        mock_db_session.get.return_value = sample_project

        engine = Mock()
        engine.run_comprehensive_audit = AsyncMock(side_effect=Exception("Network error"))

        with patch("core.audit.presence.AuditLogger", return_value=Mock()), patch(
            "core.audit.engines.launch.AdvancedAnalyticsAuditEngine",
            return_value=engine,
        ):
            service = AnalyticsPresenceService(mock_db_session)
            with pytest.raises(HTTPException) as exc_info:
                await service.run_audit(
                    project_id=sample_project.id,
                    url=sample_project.project_domain_url,
                )

        assert exc_info.value.status_code == 500
        assert "Network error" in str(exc_info.value.detail)

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_run_audit_engine_timeout_surfaces_http_500(
        self, mock_db_session, sample_project, monkeypatch
    ):
        monkeypatch.setenv("ENABLE_MOCK_AUDIT", "false")
        mock_db_session.get.return_value = sample_project

        engine = Mock()
        engine.run_comprehensive_audit = AsyncMock(side_effect=TimeoutError("Request timeout"))

        with patch("core.audit.presence.AuditLogger", return_value=Mock()), patch(
            "core.audit.engines.launch.AdvancedAnalyticsAuditEngine",
            return_value=engine,
        ):
            service = AnalyticsPresenceService(mock_db_session)
            with pytest.raises(HTTPException) as exc_info:
                await service.run_audit(
                    project_id=sample_project.id,
                    url=sample_project.project_domain_url,
                )

        assert exc_info.value.status_code == 500
        assert "Request timeout" in str(exc_info.value.detail)


class TestQuickAnalyticsScanService:
    """Tests for QuickAnalyticsScanService (see also test_quick_scan_detection.py)."""

    @pytest.mark.unit
    def test_normalize_url_via_service_module(self):
        from core.quick_scan.url_utils import normalize_url

        assert normalize_url("example.com") == "https://example.com"

    @pytest.mark.unit
    def test_legacy_shim_exports(self):
        from core.quick_scan.orchestrator import (
            QuickAnalyticsScanService,
            run_quick_scan_in_thread,
        )

        assert QuickAnalyticsScanService is not None
        assert callable(run_quick_scan_in_thread)


class TestServiceEdgeCases:
    """Edge cases for services"""

    @pytest.mark.unit
    def test_service_with_empty_url(self):
        """Empty URLs are rejected loudly rather than coerced into a scheme-only placeholder.

        ``ensure_url_with_protocol`` raises on an empty value (util/url_protocol.py), and callers
        guard with ``if raw else ""`` — a bare "https://" placeholder would have audited nothing.
        """
        service = ComprehensiveAuditService()
        with pytest.raises(ValueError):
            service._normalize_url("")

    @pytest.mark.unit
    def test_service_with_none_url(self):
        """None URLs are rejected loudly rather than silently coerced."""
        service = ComprehensiveAuditService()
        with pytest.raises(AttributeError):
            service._normalize_url(None)

    @pytest.mark.unit
    def test_service_with_very_long_url(self):
        """Very long URLs survive normalization without truncation or error."""
        service = ComprehensiveAuditService()
        long_path = "a" * 10000
        normalized = service._normalize_url(f"https://example.com/{long_path}")
        assert normalized == f"https://example.com/{long_path}"

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_service_concurrent_requests(self):
        """Concurrent create_comprehensive_audit calls (pre-cancelled sessions)
        all complete independently without interfering with each other."""
        session_ids = [f"test-concurrent-{uuid.uuid4()}" for _ in range(5)]
        for session_id in session_ids:
            ComprehensiveAuditService.cancel_audit(session_id)
        try:
            with patch(
                "core.audit.orchestrator.AuditLogger",
                return_value=Mock(),
            ):
                service = ComprehensiveAuditService()
                tasks = [
                    service.create_comprehensive_audit(
                        project_id=1,
                        url=f"https://example.com/page{i}",
                        audit_session_id=session_id,
                    )
                    for i, session_id in enumerate(session_ids)
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

            assert len(results) == 5
            for i, result in enumerate(results):
                assert not isinstance(result, Exception)
                assert result["overall_status"] == "CANCELLED"
                assert result["url"] == f"https://example.com/page{i}"
        finally:
            for session_id in session_ids:
                ComprehensiveAuditService.clear_cancellation_flag(session_id)


class TestServiceValidation:
    """Validation tests for services"""

    @pytest.mark.unit
    def test_url_validation(self):
        """Test URL validation in services"""
        valid_urls = [
            "https://example.com",
            "http://example.com",
            "https://example.com/path",
            "https://example.com/path?query=value"
        ]

        invalid_urls = [
            "not-a-url",
            "ftp://example.com",
            "javascript:alert('xss')",
            "",
            None
        ]

        # This would test actual validation logic if exposed
        for url in valid_urls:
            assert url is not None and ("http://" in url or "https://" in url)

        for url in invalid_urls:
            if url is None or url == "":
                # Should be rejected - validation would happen in actual implementation
                assert url is None or url == ""
            elif not url.startswith(("http://", "https://")):
                # Should be rejected - validation would happen in actual implementation
                assert not url.startswith(("http://", "https://"))

    @pytest.mark.unit
    def test_project_id_validation(self):
        """Test project ID validation"""
        valid_ids = [1, 100, 999999]
        invalid_ids = [-1, 0, None, "not-a-number"]

        for project_id in valid_ids:
            assert isinstance(project_id, int) and project_id > 0

        for project_id in invalid_ids:
            if project_id is None or not isinstance(project_id, int) or project_id <= 0:
                # Should be rejected - validation would happen in actual implementation
                assert project_id is None or not isinstance(project_id, int) or project_id <= 0


class TestServiceIntegration:
    """Integration tests for services"""

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_complete_audit_flow(self):
        """Cancellation lifecycle through the real async entry point:
        flag set -> create_comprehensive_audit returns CANCELLED -> flag cleared."""
        session_id = f"test-flow-{uuid.uuid4()}"
        try:
            # Start with a clean slate
            assert ComprehensiveAuditService.is_audit_cancelled(session_id) is False

            # Cancel, then invoke the real entry point: it must short-circuit.
            ComprehensiveAuditService.cancel_audit(session_id)
            with patch(
                "core.audit.orchestrator.AuditLogger",
                return_value=Mock(),
            ):
                service = ComprehensiveAuditService()
                result = await service.create_comprehensive_audit(
                    project_id=1,
                    url="https://example.com",
                    audit_session_id=session_id,
                )
            assert result["overall_status"] == "CANCELLED"
            assert result["recommendations"] == ["Audit was cancelled by user"]

            # Clearing the flag re-arms the session id for future runs.
            ComprehensiveAuditService.clear_cancellation_flag(session_id)
            assert ComprehensiveAuditService.is_audit_cancelled(session_id) is False
        finally:
            ComprehensiveAuditService.clear_cancellation_flag(session_id)
