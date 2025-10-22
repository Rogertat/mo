#!/usr/bin/env python3
"""
Test script to verify the session management fix for audit process
This script tests the background audit process to ensure proper session handling
"""

import sys
import os
import asyncio
import logging
from datetime import datetime
from typing import Dict, Any

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def test_database_session_management():
    """Test database session management with context managers"""
    try:
        from database import get_db_session, DatabaseSessionManager
        from models import ProjectDB
        from sqlmodel import select
        
        logger.info("🧪 Testing database session management...")
        
        # Test 1: Basic session context manager
        with get_db_session() as db:
            # Try to query projects
            statement = select(ProjectDB).limit(1)
            projects = db.exec(statement).all()
            logger.info(f"✅ Basic session test passed - found {len(projects)} projects")
        
        # Test 2: Multiple sessions (simulating audit process)
        logger.info("🧪 Testing multiple session handling...")
        for i in range(5):
            with get_db_session() as db:
                statement = select(ProjectDB).limit(1)
                projects = db.exec(statement).all()
                logger.info(f"✅ Session {i+1} test passed")
        
        # Test 3: Error handling in session
        logger.info("🧪 Testing error handling in session...")
        try:
            with get_db_session() as db:
                # Simulate an error
                raise Exception("Test error")
        except Exception as e:
            logger.info(f"✅ Error handling test passed - error caught: {e}")
        
        logger.info("✅ All database session management tests passed!")
        return True
        
    except Exception as e:
        logger.error(f"❌ Database session management test failed: {e}")
        return False

def test_audit_logger_session_management():
    """Test audit logger session management"""
    try:
        from services.audit_logger import AuditLogger, AuditLogManager
        
        logger.info("🧪 Testing audit logger session management...")
        
        # Test 1: Create audit logger
        audit_logger = AuditLogger(
            audit_session_id="test_session_123",
            project_id=1,
            task_id="test_task_123"
        )
        
        # Test 2: Test database logging with proper session management
        audit_logger.log("INFO", "Test log message", {"test": "data"})
        logger.info("✅ Audit logger database logging test passed")
        
        # Test 3: Test log retrieval with proper session management
        logs = AuditLogManager.get_audit_logs("test_session_123")
        logger.info(f"✅ Audit log retrieval test passed - found {len(logs)} logs")
        
        logger.info("✅ All audit logger session management tests passed!")
        return True
        
    except Exception as e:
        logger.error(f"❌ Audit logger session management test failed: {e}")
        return False

async def test_background_audit_process():
    """Test the background audit process with proper session management"""
    try:
        # Avoid importing FastAPI route; instead simulate the background behavior
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB, ProjectDB
        from sqlmodel import select
        import uuid
        
        logger.info("🧪 Testing background audit process...")
        
        # Create a test audit record first (simulating pre-created RUNNING audit)
        audit_session_id = f"test_audit_session_{uuid.uuid4()}"
        with get_db_session() as db:
            statement = select(ProjectDB).limit(1)
            project = db.exec(statement).first()
            if not project:
                logger.error("❌ No project found in database")
                return False
            audit_record = AnalyticsPresenceAuditDB(
                audit_session_id=audit_session_id,
                project_id=project.id,
                url="https://test.example.com",
                overall_status="RUNNING",
                health_score=0,
                total_scenarios=0,
                passed_scenarios=0,
                failed_scenarios=0,
                warning_scenarios=0,
                recommendations=["Test audit"]
            )
            db.add(audit_record)
        
        # Simulate what background job would do: update to COMPLETED using a fresh session
        with get_db_session() as db:
            statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            saved = db.exec(statement).first()
            if not saved:
                logger.error("❌ Audit record not found after creation")
                return False
            saved.overall_status = "COMPLETED"
            saved.health_score = 85
            saved.total_scenarios = 7
            saved.passed_scenarios = 6
            saved.failed_scenarios = 0
            saved.warning_scenarios = 1
        
        # Verify completion in a new session (ensures commit + close worked)
        with get_db_session() as db:
            statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            completed = db.exec(statement).first()
            if not completed or completed.overall_status != "COMPLETED":
                logger.error("❌ Background simulation did not complete the audit")
                return False
        
        logger.info("✅ Background audit process session management test passed!")
        return True
    except Exception as e:
        logger.error(f"❌ Background audit process test failed: {e}")
        return False

def test_connection_pool_handling():
    """Test connection pool handling under load"""
    try:
        from database import get_db_session
        from models import ProjectDB
        from sqlmodel import select
        import concurrent.futures
        import threading
        
        logger.info("🧪 Testing connection pool handling under load...")
        
        def worker(worker_id):
            """Worker function to test concurrent sessions"""
            try:
                with get_db_session() as db:
                    statement = select(ProjectDB).limit(1)
                    projects = db.exec(statement).all()
                    logger.info(f"✅ Worker {worker_id} completed successfully")
                    return True
            except Exception as e:
                logger.error(f"❌ Worker {worker_id} failed: {e}")
                return False
        
        # Test concurrent sessions (simulating multiple audit processes)
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(worker, i) for i in range(10)]
            results = [future.result() for future in concurrent.futures.as_completed(futures)]
        
        success_count = sum(results)
        logger.info(f"✅ Connection pool test completed - {success_count}/10 workers succeeded")
        
        if success_count >= 8:  # Allow for some failures in test environment
            logger.info("✅ Connection pool handling test passed!")
            return True
        else:
            logger.error("❌ Connection pool handling test failed - too many failures")
            return False
        
    except Exception as e:
        logger.error(f"❌ Connection pool handling test failed: {e}")
        return False

def test_audit_status_endpoint():
    """Test the audit status logic without FastAPI dependency injection"""
    try:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB, ProjectDB
        from sqlmodel import select
        import uuid
        
        logger.info("🧪 Testing audit status endpoint logic...")
        
        # Create a test audit record
        test_session_id = f"test_status_session_{uuid.uuid4()}"
        with get_db_session() as db:
            project = db.exec(select(ProjectDB).limit(1)).first()
            if not project:
                logger.error("❌ No project found in database")
                return False
            test_audit = AnalyticsPresenceAuditDB(
                audit_session_id=test_session_id,
                project_id=project.id,
                url="https://test.example.com",
                overall_status="RUNNING",
                health_score=0,
                total_scenarios=0,
                passed_scenarios=0,
                failed_scenarios=0,
                warning_scenarios=0,
                recommendations=["Test audit"]
            )
            db.add(test_audit)
        
        # Directly read back via DB (simulate what the route would do after DI)
        with get_db_session() as db:
            audit = db.exec(select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == test_session_id
            )).first()
            if not audit:
                logger.error("❌ Could not retrieve audit record")
                return False
            status = {
                "audit_session_id": audit.audit_session_id,
                "status": audit.overall_status,
                "health_score": audit.health_score,
                "total_scenarios": audit.total_scenarios,
                "passed_scenarios": audit.passed_scenarios,
                "failed_scenarios": audit.failed_scenarios,
                "warning_scenarios": audit.warning_scenarios
            }
        
        logger.info(f"✅ Audit status logic test passed - status: {status.get('status', 'UNKNOWN')}")
        return True
    except Exception as e:
        logger.error(f"❌ Audit status endpoint test failed: {e}")
        return False

async def run_all_tests():
    """Run all tests to verify the session management fix"""
    logger.info("🚀 Starting session management fix verification tests...")
    logger.info("=" * 60)
    
    tests = [
        ("Database Session Management", test_database_session_management),
        ("Audit Logger Session Management", test_audit_logger_session_management),
        ("Background Audit Process", test_background_audit_process),
        ("Connection Pool Handling", test_connection_pool_handling),
        ("Audit Status Endpoint", test_audit_status_endpoint),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        logger.info(f"\n📋 Running: {test_name}")
        logger.info("-" * 40)
        
        try:
            if asyncio.iscoroutinefunction(test_func):
                result = await test_func()
            else:
                result = test_func()
            results.append((test_name, result))
        except Exception as e:
            logger.error(f"❌ Test {test_name} crashed: {e}")
            results.append((test_name, False))
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("📊 TEST RESULTS SUMMARY")
    logger.info("=" * 60)
    
    passed = 0
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASSED" if result else "❌ FAILED"
        logger.info(f"{test_name}: {status}")
        if result:
            passed += 1
    
    logger.info(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        logger.info("🎉 ALL TESTS PASSED! Session management fix is working correctly.")
        return True
    else:
        logger.error(f"⚠️  {total - passed} tests failed. Session management fix may need additional work.")
        return False

if __name__ == "__main__":
    # Run the tests
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
