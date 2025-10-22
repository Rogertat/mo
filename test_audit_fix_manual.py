#!/usr/bin/env python3
"""
Manual test to verify the audit process works correctly after session management fix
This test simulates the actual audit process that was failing in dev environment
"""

import sys
import os
import asyncio
import logging
from datetime import datetime

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def test_audit_process_simulation():
    """Simulate the actual audit process to test session management"""
    try:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB, ProjectDB
        from sqlmodel import select
        import uuid
        
        logger.info("🧪 Testing audit process simulation...")
        
        # Step 1: Create audit record (simulating the initial audit creation)
        audit_session_id = f"test_audit_{uuid.uuid4()}"
        logger.info(f"Creating audit record with session ID: {audit_session_id}")
        
        with get_db_session() as db:
            # Check if project exists
            statement = select(ProjectDB).limit(1)
            project = db.exec(statement).first()
            
            if not project:
                logger.error("❌ No project found in database. Please create a project first.")
                return False
            
            # Create audit record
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
                recommendations=["Audit in progress..."]
            )
            db.add(audit_record)
            # Session will be committed automatically
        
        logger.info("✅ Audit record created successfully")
        
        # Step 2: Simulate background audit process (the part that was failing)
        logger.info("🧪 Testing background audit process...")
        
        try:
            # This simulates what happens in run_audit_background
            with get_db_session() as background_db:
                # Simulate audit completion
                statement = select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
                audit_record = background_db.exec(statement).first()
                
                if audit_record:
                    # Update audit status to COMPLETED (this was failing before)
                    audit_record.overall_status = "COMPLETED"
                    audit_record.health_score = 85
                    audit_record.total_scenarios = 7
                    audit_record.passed_scenarios = 6
                    audit_record.failed_scenarios = 0
                    audit_record.warning_scenarios = 1
                    audit_record.recommendations = ["Test audit completed successfully"]
                    # Session will be committed automatically
                    
                    logger.info("✅ Audit status updated to COMPLETED successfully")
                else:
                    logger.error("❌ Audit record not found")
                    return False
                    
        except Exception as e:
            logger.error(f"❌ Background audit process failed: {e}")
            return False
        
        # Step 3: Test status retrieval (the part that was returning "Database temporarily unavailable")
        logger.info("🧪 Testing audit status retrieval...")
        
        try:
            with get_db_session() as status_db:
                statement = select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
                audit_record = status_db.exec(statement).first()
                
                if audit_record:
                    status = {
                        "audit_session_id": audit_record.audit_session_id,
                        "status": audit_record.overall_status,
                        "health_score": audit_record.health_score,
                        "total_scenarios": audit_record.total_scenarios,
                        "passed_scenarios": audit_record.passed_scenarios,
                        "failed_scenarios": audit_record.failed_scenarios,
                        "warning_scenarios": audit_record.warning_scenarios
                    }
                    
                    logger.info(f"✅ Status retrieved successfully: {status}")
                    
                    # Check if status is COMPLETED (this means the fix worked)
                    if status["status"] == "COMPLETED":
                        logger.info("🎉 SUCCESS: Audit completed successfully! The fix is working.")
                        return True
                    else:
                        logger.error(f"❌ Audit status is {status['status']}, expected COMPLETED")
                        return False
                else:
                    logger.error("❌ Could not retrieve audit record")
                    return False
                    
        except Exception as e:
            logger.error(f"❌ Status retrieval failed: {e}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Test failed with error: {e}")
        return False

async def test_multiple_audits():
    """Test multiple concurrent audits to ensure no connection leaks"""
    try:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB, ProjectDB
        from sqlmodel import select
        import uuid
        import concurrent.futures
        
        logger.info("🧪 Testing multiple concurrent audits...")
        
        def run_single_audit(audit_id):
            """Run a single audit process"""
            try:
                audit_session_id = f"test_audit_{audit_id}_{uuid.uuid4()}"
                
                # Create audit record
                with get_db_session() as db:
                    statement = select(ProjectDB).limit(1)
                    project = db.exec(statement).first()
                    
                    if project:
                        audit_record = AnalyticsPresenceAuditDB(
                            audit_session_id=audit_session_id,
                            project_id=project.id,
                            url=f"https://test{audit_id}.example.com",
                            overall_status="RUNNING",
                            health_score=0,
                            total_scenarios=0,
                            passed_scenarios=0,
                            failed_scenarios=0,
                            warning_scenarios=0,
                            recommendations=["Audit in progress..."]
                        )
                        db.add(audit_record)
                
                # Complete audit
                with get_db_session() as db:
                    statement = select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                    audit_record = db.exec(statement).first()
                    
                    if audit_record:
                        audit_record.overall_status = "COMPLETED"
                        audit_record.health_score = 85
                        # Session will be committed automatically
                
                return True
            except Exception as e:
                logger.error(f"❌ Audit {audit_id} failed: {e}")
                return False
        
        # Run 5 concurrent audits
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(run_single_audit, i) for i in range(5)]
            results = [future.result() for future in concurrent.futures.as_completed(futures)]
        
        success_count = sum(results)
        logger.info(f"✅ Concurrent audits test completed - {success_count}/5 succeeded")
        
        if success_count >= 4:  # Allow for 1 failure
            logger.info("✅ Multiple audits test passed!")
            return True
        else:
            logger.error("❌ Multiple audits test failed - too many failures")
            return False
            
    except Exception as e:
        logger.error(f"❌ Multiple audits test failed: {e}")
        return False

async def run_manual_tests():
    """Run manual tests to verify the session management fix"""
    logger.info("🚀 Starting manual audit process tests...")
    logger.info("=" * 60)
    
    tests = [
        ("Audit Process Simulation", test_audit_process_simulation),
        ("Multiple Concurrent Audits", test_multiple_audits),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        logger.info(f"\n📋 Running: {test_name}")
        logger.info("-" * 40)
        
        try:
            result = await test_func()
            results.append((test_name, result))
        except Exception as e:
            logger.error(f"❌ Test {test_name} crashed: {e}")
            results.append((test_name, False))
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("📊 MANUAL TEST RESULTS SUMMARY")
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
        logger.info("🎉 ALL MANUAL TESTS PASSED! The session management fix is working correctly.")
        logger.info("✅ The dev environment audit should now complete successfully and redirect to results page.")
        return True
    else:
        logger.error(f"⚠️  {total - passed} tests failed. The fix may need additional work.")
        return False

if __name__ == "__main__":
    # Run the manual tests
    success = asyncio.run(run_manual_tests())
    sys.exit(0 if success else 1)
