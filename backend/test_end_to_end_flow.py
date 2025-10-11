#!/usr/bin/env python3
"""
End-to-End Test Script for Analytics Presence Audit System
Tests the complete flow from frontend to backend to database
"""

import sys
import os
import asyncio
import requests
import json
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

from database import get_db
from models import ProjectDB, AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from services.analytics_presence_service import AnalyticsPresenceService
from services.audit_logger import AuditLogManager
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EndToEndTester:
    """Test the complete end-to-end flow"""
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.test_project_id = None
        self.test_audit_id = None
        self.test_audit_session_id = None
    
    async def run_all_tests(self):
        """Run all end-to-end tests"""
        logger.info("🧪 Starting End-to-End Tests")
        logger.info("=" * 60)
        
        try:
            # Test 1: Database Setup
            await self.test_database_setup()
            
            # Test 2: Create Test Project
            await self.test_create_project()
            
            # Test 3: Run Analytics Presence Audit
            await self.test_run_audit()
            
            # Test 4: Verify Database Storage
            await self.test_database_storage()
            
            # Test 5: Test API Endpoints
            await self.test_api_endpoints()
            
            # Test 6: Test Logging System
            await self.test_logging_system()
            
            # Test 7: Test Frontend Integration
            await self.test_frontend_integration()
            
            logger.info("🎉 All End-to-End Tests Passed!")
            return True
            
        except Exception as e:
            logger.error(f"❌ End-to-End Test Failed: {e}")
            return False
    
    async def test_database_setup(self):
        """Test database setup and connection"""
        logger.info("📋 Test 1: Database Setup")
        
        try:
            db = next(get_db())
            
            # Test connection
            result = db.execute("SELECT 1").fetchone()
            assert result[0] == 1, "Database connection failed"
            
            # Test table existence
            tables = db.execute("SHOW TABLES").fetchall()
            table_names = [table[0] for table in tables]
            
            required_tables = [
                'projects',
                'analytics_presence_audits',
                'analytics_presence_scenarios'
            ]
            
            for table in required_tables:
                assert table in table_names, f"Required table {table} not found"
            
            logger.info("✅ Database setup verified")
            
        except Exception as e:
            logger.error(f"❌ Database setup test failed: {e}")
            raise
    
    async def test_create_project(self):
        """Test project creation"""
        logger.info("📋 Test 2: Create Test Project")
        
        try:
            db = next(get_db())
            
            # Create test project
            test_project = ProjectDB(
                title="End-to-End Test Project",
                project_name="e2e-test-project",
                project_description="Test project for end-to-end testing",
                project_domain_url="https://www.adobe.com",
                project_analytics_tool="Adobe Analytics",
                project_platform="Web",
                project_environment="Test"
            )
            
            db.add(test_project)
            db.commit()
            db.refresh(test_project)
            
            self.test_project_id = test_project.id
            logger.info(f"✅ Created test project with ID: {self.test_project_id}")
            
        except Exception as e:
            logger.error(f"❌ Project creation test failed: {e}")
            raise
    
    async def test_run_audit(self):
        """Test running analytics presence audit"""
        logger.info("📋 Test 3: Run Analytics Presence Audit")
        
        try:
            db = next(get_db())
            service = AnalyticsPresenceService(db)
            
            # Run audit
            result = await service.run_audit(
                project_id=self.test_project_id,
                url="https://www.adobe.com",
                enable_proxy_rotation=False
            )
            
            self.test_audit_session_id = result["audit_session_id"]
            self.test_audit_id = result.get("audit_id")
            
            logger.info(f"✅ Audit completed:")
            logger.info(f"   Session ID: {self.test_audit_session_id}")
            logger.info(f"   Audit ID: {self.test_audit_id}")
            logger.info(f"   Status: {result['status']}")
            logger.info(f"   Health Score: {result.get('health_score', 'N/A')}")
            
        except Exception as e:
            logger.error(f"❌ Audit execution test failed: {e}")
            raise
    
    async def test_database_storage(self):
        """Test database storage of audit results"""
        logger.info("📋 Test 4: Verify Database Storage")
        
        try:
            db = next(get_db())
            
            # Verify audit record
            audit = db.get(AnalyticsPresenceAuditDB, self.test_audit_id)
            assert audit is not None, "Audit record not found in database"
            assert audit.audit_session_id == self.test_audit_session_id, "Session ID mismatch"
            assert audit.project_id == self.test_project_id, "Project ID mismatch"
            
            logger.info(f"✅ Audit record verified:")
            logger.info(f"   ID: {audit.id}")
            logger.info(f"   URL: {audit.url}")
            logger.info(f"   Health Score: {audit.health_score}")
            logger.info(f"   Total Scenarios: {audit.total_scenarios}")
            
            # Verify scenario records
            scenarios = db.exec(
                f"SELECT * FROM analytics_presence_scenarios WHERE audit_id = {audit.id}"
            ).fetchall()
            
            assert len(scenarios) > 0, "No scenario records found"
            logger.info(f"✅ Found {len(scenarios)} scenario records")
            
            # Verify scenario details
            for scenario in scenarios:
                logger.info(f"   Scenario: {scenario[2]} - {scenario[4]}")
            
        except Exception as e:
            logger.error(f"❌ Database storage test failed: {e}")
            raise
    
    async def test_api_endpoints(self):
        """Test API endpoints"""
        logger.info("📋 Test 5: Test API Endpoints")
        
        try:
            # Test audit summary endpoint
            response = requests.get(f"{self.base_url}/api/analytics-presence-audit/summary")
            assert response.status_code == 200, f"Summary endpoint failed: {response.status_code}"
            summary = response.json()
            logger.info(f"✅ Summary endpoint: {summary['total_audits']} total audits")
            
            # Test get audit by session ID
            response = requests.get(f"{self.base_url}/api/analytics-presence-audit/{self.test_audit_session_id}")
            assert response.status_code == 200, f"Get audit endpoint failed: {response.status_code}"
            audit_data = response.json()
            logger.info(f"✅ Get audit endpoint: {audit_data['url']}")
            
            # Test get scenarios
            if self.test_audit_id:
                response = requests.get(f"{self.base_url}/api/analytics-presence-audit/{self.test_audit_id}/scenarios")
                assert response.status_code == 200, f"Get scenarios endpoint failed: {response.status_code}"
                scenarios = response.json()
                logger.info(f"✅ Get scenarios endpoint: {len(scenarios)} scenarios")
            
            # Test project audits
            response = requests.get(f"{self.base_url}/api/projects/{self.test_project_id}/analytics-presence-audits")
            assert response.status_code == 200, f"Project audits endpoint failed: {response.status_code}"
            project_audits = response.json()
            logger.info(f"✅ Project audits endpoint: {project_audits['count']} audits")
            
        except Exception as e:
            logger.error(f"❌ API endpoints test failed: {e}")
            raise
    
    async def test_logging_system(self):
        """Test logging system"""
        logger.info("📋 Test 6: Test Logging System")
        
        try:
            # Get audit logs
            logs = AuditLogManager.get_audit_logs(self.test_audit_session_id)
            assert len(logs) > 0, "No audit logs found"
            
            logger.info(f"✅ Found {len(logs)} audit log entries")
            
            # Verify log structure
            for log in logs[:3]:  # Check first 3 logs
                assert "timestamp" in log or "message" in log, "Invalid log structure"
                logger.info(f"   Log: {log.get('message', log.get('timestamp', 'Unknown'))}")
            
            # Test API endpoint for logs
            response = requests.get(f"{self.base_url}/api/analytics-presence-audit/{self.test_audit_session_id}/logs")
            assert response.status_code == 200, f"Get logs endpoint failed: {response.status_code}"
            api_logs = response.json()
            logger.info(f"✅ API logs endpoint: {api_logs['count']} logs")
            
        except Exception as e:
            logger.error(f"❌ Logging system test failed: {e}")
            raise
    
    async def test_frontend_integration(self):
        """Test frontend integration points"""
        logger.info("📋 Test 7: Test Frontend Integration")
        
        try:
            # Test projects endpoint (used by frontend)
            response = requests.get(f"{self.base_url}/api/projects")
            assert response.status_code == 200, f"Projects endpoint failed: {response.status_code}"
            projects = response.json()
            
            # Find our test project
            test_project = next((p for p in projects if p['id'] == self.test_project_id), None)
            assert test_project is not None, "Test project not found in projects list"
            
            logger.info(f"✅ Frontend integration verified:")
            logger.info(f"   Project: {test_project['title']}")
            logger.info(f"   URL: {test_project.get('project_domain_url', 'N/A')}")
            
            # Test audit data structure for frontend
            response = requests.get(f"{self.base_url}/api/analytics-presence-audit/{self.test_audit_session_id}")
            audit_data = response.json()
            
            # Verify required fields for frontend
            required_fields = ['id', 'audit_session_id', 'url', 'overall_status', 'health_score', 'created_date']
            for field in required_fields:
                assert field in audit_data, f"Missing required field: {field}"
            
            logger.info(f"✅ Frontend data structure verified")
            
        except Exception as e:
            logger.error(f"❌ Frontend integration test failed: {e}")
            raise
    
    def cleanup(self):
        """Clean up test data"""
        logger.info("🧹 Cleaning up test data...")
        
        try:
            db = next(get_db())
            
            # Delete test audit scenarios
            if self.test_audit_id:
                db.exec(f"DELETE FROM analytics_presence_scenarios WHERE audit_id = {self.test_audit_id}")
            
            # Delete test audit
            if self.test_audit_id:
                db.exec(f"DELETE FROM analytics_presence_audits WHERE id = {self.test_audit_id}")
            
            # Delete test project
            if self.test_project_id:
                db.exec(f"DELETE FROM projects WHERE id = {self.test_project_id}")
            
            db.commit()
            logger.info("✅ Test data cleaned up")
            
        except Exception as e:
            logger.error(f"❌ Cleanup failed: {e}")

async def main():
    """Main test function"""
    logger.info("🎯 End-to-End Analytics Presence Audit Test")
    logger.info("=" * 80)
    
    tester = EndToEndTester()
    
    try:
        success = await tester.run_all_tests()
        
        if success:
            logger.info("\n✅ End-to-End Test Summary")
            logger.info("=" * 80)
            logger.info("📋 Completed Tests:")
            logger.info("   ✅ Database setup and connection")
            logger.info("   ✅ Project creation and management")
            logger.info("   ✅ Analytics presence audit execution")
            logger.info("   ✅ Database storage and retrieval")
            logger.info("   ✅ API endpoints functionality")
            logger.info("   ✅ Logging system operation")
            logger.info("   ✅ Frontend integration points")
            logger.info("\n🎯 System Status: READY FOR PRODUCTION")
            logger.info("\n📋 Next Steps:")
            logger.info("   1. Start the backend server: uvicorn main:app --reload")
            logger.info("   2. Start the frontend: npm run dev")
            logger.info("   3. Navigate to /audit to test the UI")
            logger.info("   4. Run real analytics presence audits")
        else:
            logger.error("❌ End-to-End tests failed!")
            return False
            
    finally:
        # Clean up test data
        tester.cleanup()
    
    return success

if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
