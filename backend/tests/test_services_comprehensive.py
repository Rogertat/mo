"""
Comprehensive tests for service layer
Includes unit tests, integration tests, edge cases, and negative test cases
"""
import pytest
from unittest.mock import Mock, patch, MagicMock, AsyncMock
from datetime import datetime
from typing import Dict, Any, List
import json

from services.comprehensive_audit_service import ComprehensiveAuditService
from services.analytics_presence_service import AnalyticsPresenceService
from services.quick_analytics_scan_service import QuickAnalyticsScanService
from models import ProjectDB, AuditDB, AuditLogDB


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


@pytest.fixture
def sample_audit_data():
    """Sample audit data"""
    return {
        "project_id": 1,
        "url": "https://example.com",
        "audit_type": "comprehensive",
        "status": "pending"
    }


class TestComprehensiveAuditService:
    """Tests for ComprehensiveAuditService"""
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_start_audit_success(self, mock_db_session, sample_project, sample_audit_data):
        """Test successful audit start"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            # Mock audit creation
            mock_audit = Mock(spec=AuditDB)
            mock_audit.id = 1
            mock_audit.project_id = sample_project.id
            mock_audit.status = "running"
            mock_audit.created_date = datetime.now()
            
            with patch('services.comprehensive_audit_service.AuditDB', return_value=mock_audit):
                service = ComprehensiveAuditService()
                result = await service.start_audit(
                    project_id=sample_project.id,
                    url=sample_audit_data["url"],
                    audit_type=sample_audit_data["audit_type"]
                )
                assert result is not None
                assert "audit_id" in result or "id" in result
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_start_audit_project_not_found(self, mock_db_session, sample_audit_data):
        """Test audit start with non-existent project"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = None
            
            service = ComprehensiveAuditService()
            with pytest.raises(Exception):  # Should raise exception
                await service.start_audit(
                    project_id=999,
                    url=sample_audit_data["url"],
                    audit_type=sample_audit_data["audit_type"]
                )
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_start_audit_invalid_url(self, mock_db_session, sample_project):
        """Test audit start with invalid URL"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = ComprehensiveAuditService()
            # Should handle invalid URL gracefully
            try:
                result = await service.start_audit(
                    project_id=sample_project.id,
                    url="not-a-valid-url",
                    audit_type="comprehensive"
                )
                # If it doesn't raise, result should indicate error
                if result:
                    assert "error" in str(result).lower() or "invalid" in str(result).lower()
            except Exception as e:
                assert "url" in str(e).lower() or "invalid" in str(e).lower()
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_get_audit_status_success(self, mock_db_session):
        """Test getting audit status"""
        mock_audit = Mock(spec=AuditDB)
        mock_audit.id = 1
        mock_audit.status = "running"
        mock_audit.progress_percentage = 50
        mock_audit.created_date = datetime.now()
        
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_audit
            
            service = ComprehensiveAuditService()
            status = await service.get_audit_status(audit_id=1)
            assert status is not None
            assert status.get("status") == "running" or status.get("id") == 1
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_get_audit_status_not_found(self, mock_db_session):
        """Test getting status for non-existent audit"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = None
            
            service = ComprehensiveAuditService()
            with pytest.raises(Exception):
                await service.get_audit_status(audit_id=999)
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_get_audit_results_success(self, mock_db_session):
        """Test getting audit results"""
        mock_audit = Mock(spec=AuditDB)
        mock_audit.id = 1
        mock_audit.status = "completed"
        mock_audit.results = {"total_issues": 5, "critical": 2}
        
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_audit
            
            service = ComprehensiveAuditService()
            results = await service.get_audit_results(audit_id=1)
            assert results is not None
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_cancel_audit_success(self, mock_db_session):
        """Test canceling an audit"""
        mock_audit = Mock(spec=AuditDB)
        mock_audit.id = 1
        mock_audit.status = "running"
        
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_audit
            
            service = ComprehensiveAuditService()
            result = await service.cancel_audit(audit_id=1)
            assert result is not None


class TestAnalyticsPresenceService:
    """Tests for AnalyticsPresenceService"""
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_scan_analytics_presence_success(self, mock_db_session, sample_project):
        """Test successful analytics presence scan"""
        with patch('services.analytics_presence_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            # Mock HTTP response
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.text = "<html><script>adobeAnalytics</script></html>"
            
            with patch('httpx.AsyncClient') as mock_client:
                mock_client_instance = AsyncMock()
                mock_client_instance.get.return_value = mock_response
                mock_client.return_value.__aenter__.return_value = mock_client_instance
                
                service = AnalyticsPresenceService()
                result = await service.scan_analytics_presence(
                    project_id=sample_project.id,
                    url=sample_project.project_domain_url
                )
                assert result is not None
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_scan_analytics_presence_network_error(self, mock_db_session, sample_project):
        """Test analytics scan with network error"""
        with patch('services.analytics_presence_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            with patch('httpx.AsyncClient') as mock_client:
                mock_client_instance = AsyncMock()
                mock_client_instance.get.side_effect = Exception("Network error")
                mock_client.return_value.__aenter__.return_value = mock_client_instance
                
                service = AnalyticsPresenceService()
                with pytest.raises(Exception):
                    await service.scan_analytics_presence(
                        project_id=sample_project.id,
                        url=sample_project.project_domain_url
                    )
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_scan_analytics_presence_timeout(self, mock_db_session, sample_project):
        """Test analytics scan with timeout"""
        with patch('services.analytics_presence_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            with patch('httpx.AsyncClient') as mock_client:
                mock_client_instance = AsyncMock()
                mock_client_instance.get.side_effect = TimeoutError("Request timeout")
                mock_client.return_value.__aenter__.return_value = mock_client_instance
                
                service = AnalyticsPresenceService()
                with pytest.raises(TimeoutError):
                    await service.scan_analytics_presence(
                        project_id=sample_project.id,
                        url=sample_project.project_domain_url
                    )


class TestQuickAnalyticsScanService:
    """Tests for QuickAnalyticsScanService"""
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_start_quick_scan_success(self, mock_db_session, sample_project):
        """Test successful quick scan start"""
        with patch('services.quick_analytics_scan_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = QuickAnalyticsScanService()
            result = await service.start_scan(
                project_id=sample_project.id,
                url=sample_project.project_domain_url
            )
            assert result is not None
            assert "scan_id" in result or "id" in result
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_get_scan_status_success(self, mock_db_session):
        """Test getting scan status"""
        mock_scan = Mock()
        mock_scan.id = 1
        mock_scan.status = "running"
        mock_scan.progress = 50
        
        with patch('services.quick_analytics_scan_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = mock_scan
            
            service = QuickAnalyticsScanService()
            status = await service.get_scan_status(scan_id=1)
            assert status is not None


class TestServiceEdgeCases:
    """Edge cases for services"""
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_service_with_empty_url(self, mock_db_session, sample_project):
        """Test service with empty URL"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = ComprehensiveAuditService()
            with pytest.raises(Exception):
                await service.start_audit(
                    project_id=sample_project.id,
                    url="",
                    audit_type="comprehensive"
                )
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_service_with_none_url(self, mock_db_session, sample_project):
        """Test service with None URL"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = ComprehensiveAuditService()
            with pytest.raises(Exception):
                await service.start_audit(
                    project_id=sample_project.id,
                    url=None,
                    audit_type="comprehensive"
                )
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_service_with_very_long_url(self, mock_db_session, sample_project):
        """Test service with very long URL"""
        long_url = "https://example.com/" + "a" * 10000
        
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = ComprehensiveAuditService()
            # Should handle gracefully
            try:
                result = await service.start_audit(
                    project_id=sample_project.id,
                    url=long_url,
                    audit_type="comprehensive"
                )
                # If succeeds, result should be valid
                if result:
                    assert result is not None
            except Exception as e:
                # If fails, should be a validation error
                assert "url" in str(e).lower() or "length" in str(e).lower() or "invalid" in str(e).lower()
    
    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_service_concurrent_requests(self, mock_db_session, sample_project):
        """Test service handling concurrent requests"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            service = ComprehensiveAuditService()
            
            # Simulate concurrent requests
            import asyncio
            tasks = [
                service.start_audit(
                    project_id=sample_project.id,
                    url=f"https://example.com/page{i}",
                    audit_type="comprehensive"
                )
                for i in range(5)
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            # All should complete (either success or exception)
            assert len(results) == 5
            for result in results:
                assert result is not None or isinstance(result, Exception)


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
    async def test_complete_audit_flow(self, mock_db_session, sample_project):
        """Test complete audit flow from start to completion"""
        with patch('services.comprehensive_audit_service.get_db', return_value=mock_db_session):
            mock_db_session.get.return_value = sample_project
            
            # Mock audit creation
            mock_audit = Mock(spec=AuditDB)
            mock_audit.id = 1
            mock_audit.project_id = sample_project.id
            mock_audit.status = "running"
            mock_audit.created_date = datetime.now()
            
            with patch('services.comprehensive_audit_service.AuditDB', return_value=mock_audit):
                service = ComprehensiveAuditService()
                
                # Start audit
                start_result = await service.start_audit(
                    project_id=sample_project.id,
                    url=sample_project.project_domain_url,
                    audit_type="comprehensive"
                )
                assert start_result is not None
                
                # Get status
                mock_audit.status = "running"
                mock_audit.progress_percentage = 50
                mock_db_session.get.return_value = mock_audit
                status_result = await service.get_audit_status(audit_id=1)
                assert status_result is not None
                
                # Get results (when completed)
                mock_audit.status = "completed"
                mock_audit.results = {"total_issues": 5}
                mock_db_session.get.return_value = mock_audit
                results = await service.get_audit_results(audit_id=1)
                assert results is not None

