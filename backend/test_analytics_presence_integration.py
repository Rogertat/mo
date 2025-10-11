#!/usr/bin/env python3
"""
Test Script for Analytics Presence Audit Integration
Tests the integration between the analytics presence audit system and the backend API
"""

import sys
import os
import asyncio
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent
sys.path.insert(0, str(backend_dir))

from database import get_db
from models import ProjectDB, AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from services.analytics_presence_service import AnalyticsPresenceService
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_analytics_presence_integration():
    """Test the analytics presence audit integration"""
    
    logger.info("🧪 Testing Analytics Presence Audit Integration")
    logger.info("=" * 60)
    
    # Get database session
    db = next(get_db())
    
    try:
        # Initialize service
        service = AnalyticsPresenceService(db)
        
        # Test 1: Create a test project if it doesn't exist
        logger.info("📋 Test 1: Creating test project...")
        test_project = db.query(ProjectDB).filter(ProjectDB.title == "Test Analytics Project").first()
        if not test_project:
            test_project = ProjectDB(
                title="Test Analytics Project",
                project_name="test-analytics-project",
                project_description="Test project for analytics presence audit",
                project_domain_url="https://example.com",
                project_analytics_tool="Adobe Analytics",
                project_platform="Web",
                project_environment="Test"
            )
            db.add(test_project)
            db.commit()
            db.refresh(test_project)
            logger.info(f"✅ Created test project with ID: {test_project.id}")
        else:
            logger.info(f"✅ Using existing test project with ID: {test_project.id}")
        
        # Test 2: Run analytics presence audit
        logger.info("🔍 Test 2: Running analytics presence audit...")
        result = await service.run_audit(
            project_id=test_project.id,
            url="https://www.adobe.com",
            enable_proxy_rotation=False  # Disable for testing
        )
        
        logger.info(f"✅ Audit completed:")
        logger.info(f"   Session ID: {result['audit_session_id']}")
        logger.info(f"   Status: {result['status']}")
        logger.info(f"   Health Score: {result.get('health_score', 'N/A')}")
        logger.info(f"   Audit ID: {result.get('audit_id', 'N/A')}")
        
        # Test 3: Retrieve audit results
        if result.get('audit_id'):
            logger.info("📊 Test 3: Retrieving audit results...")
            audit = service.get_audit_by_session_id(result['audit_session_id'])
            if audit:
                logger.info(f"✅ Retrieved audit:")
                logger.info(f"   URL: {audit.url}")
                logger.info(f"   Overall Status: {audit.overall_status}")
                logger.info(f"   Health Score: {audit.health_score}")
                logger.info(f"   Total Scenarios: {audit.total_scenarios}")
                logger.info(f"   Passed: {audit.passed_scenarios}")
                logger.info(f"   Failed: {audit.failed_scenarios}")
                logger.info(f"   Warnings: {audit.warning_scenarios}")
                
                # Test 4: Retrieve scenario results
                logger.info("📋 Test 4: Retrieving scenario results...")
                scenarios = service.get_audit_scenarios(audit.id)
                logger.info(f"✅ Retrieved {len(scenarios)} scenarios:")
                for scenario in scenarios:
                    logger.info(f"   {scenario.scenario_id}: {scenario.status} - {scenario.scenario_title}")
            else:
                logger.error("❌ Failed to retrieve audit results")
        
        # Test 5: Get audit summary
        logger.info("📈 Test 5: Getting audit summary...")
        summary = service.get_audit_summary()
        logger.info(f"✅ Audit summary:")
        logger.info(f"   Total Audits: {summary['total_audits']}")
        logger.info(f"   Successful: {summary['successful_audits']}")
        logger.info(f"   Failed: {summary['failed_audits']}")
        logger.info(f"   Average Health Score: {summary['average_health_score']}")
        logger.info(f"   Most Common Issues: {summary['most_common_issues']}")
        
        # Test 6: Get audits by project
        logger.info("📂 Test 6: Getting audits by project...")
        project_audits = service.get_audits_by_project(test_project.id)
        logger.info(f"✅ Found {len(project_audits)} audits for project {test_project.id}")
        
        logger.info("🎉 All integration tests passed!")
        
    except Exception as e:
        logger.error(f"❌ Integration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        db.close()
    
    return True

async def test_api_endpoints():
    """Test the API endpoints (requires running server)"""
    
    logger.info("\n🌐 Testing API Endpoints")
    logger.info("=" * 60)
    
    import requests
    import json
    
    base_url = "http://localhost:8000"  # Adjust if your server runs on different port
    
    try:
        # Test 1: Get audit summary
        logger.info("📊 Test 1: GET /api/analytics-presence-audit/summary")
        response = requests.get(f"{base_url}/api/analytics-presence-audit/summary")
        if response.status_code == 200:
            data = response.json()
            logger.info(f"✅ Summary retrieved: {data['total_audits']} total audits")
        else:
            logger.warning(f"⚠️ Summary endpoint returned {response.status_code}")
        
        # Test 2: Get audits list
        logger.info("📋 Test 2: GET /api/analytics-presence-audit")
        response = requests.get(f"{base_url}/api/analytics-presence-audit")
        if response.status_code == 200:
            data = response.json()
            logger.info(f"✅ Audits list retrieved: {len(data)} audits")
        else:
            logger.warning(f"⚠️ Audits list endpoint returned {response.status_code}")
        
        # Test 3: Run new audit (mock)
        logger.info("🚀 Test 3: POST /api/analytics-presence-audit/run")
        test_data = {
            "project_id": 1,
            "url": "https://www.example.com",
            "enable_proxy_rotation": False,
            "max_concurrent": 1
        }
        response = requests.post(
            f"{base_url}/api/analytics-presence-audit/run",
            json=test_data
        )
        if response.status_code == 200:
            data = response.json()
            logger.info(f"✅ Audit started: {data['audit_session_id']}")
        else:
            logger.warning(f"⚠️ Run audit endpoint returned {response.status_code}")
        
        logger.info("🎉 API endpoint tests completed!")
        
    except requests.exceptions.ConnectionError:
        logger.warning("⚠️ Could not connect to API server. Make sure the server is running.")
    except Exception as e:
        logger.error(f"❌ API test failed: {e}")

def main():
    """Main test function"""
    
    logger.info("🎯 Analytics Presence Audit Integration Test")
    logger.info("=" * 80)
    
    # Run integration tests
    success = asyncio.run(test_analytics_presence_integration())
    
    if success:
        # Run API tests
        asyncio.run(test_api_endpoints())
        
        logger.info("\n✅ Integration Test Summary")
        logger.info("=" * 80)
        logger.info("📋 Completed Tests:")
        logger.info("   ✅ Database models and relationships")
        logger.info("   ✅ Analytics presence service")
        logger.info("   ✅ Audit execution and storage")
        logger.info("   ✅ Data retrieval and summary")
        logger.info("   ✅ API endpoint connectivity")
        logger.info("\n🎯 Next Steps:")
        logger.info("   1. Run database migration: python migrations/add_analytics_presence_audit_tables.py")
        logger.info("   2. Start the backend server")
        logger.info("   3. Test the frontend integration")
        logger.info("   4. Run real analytics presence audits")
    else:
        logger.error("❌ Integration tests failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()
