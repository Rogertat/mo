#!/usr/bin/env python3
"""
Debug test for scroll depth detection with comprehensive logging
"""
import asyncio
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

from backend.services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine
from backend.services.audit_logger import AuditLogger
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

async def test_scroll_debug():
    """Test scroll depth detection with debug logging"""
    
    print("🔍 DEBUG: Scroll Depth Detection Test")
    print("=" * 60)
    
    # Create a simple in-memory database for testing
    engine = create_engine('sqlite:///:memory:')
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    # Create audit engine instance
    audit_engine = AdvancedAnalyticsAuditEngine(db)
    
    # Create audit logger
    audit_logger = AuditLogger(audit_session_id="debug_scroll_test", project_id=1)
    
    test_url = "https://www.hlb.com.my/en/personal-banking/home.html"
    
    print(f"Testing URL: {test_url}")
    print("Expected: Should detect GA4 scroll events with debug logging")
    print()
    
    try:
        # Run the audit
        results = await audit_engine.run_comprehensive_audit(
            project_id=1,
            url=test_url,
            audit_logger=audit_logger,
            audit_depth="single"
        )
        
        print("\n" + "=" * 60)
        print("🎯 AUDIT RESULTS:")
        print(f"Health Score: {results.get('health_score', 'N/A')}")
        print(f"Overall Status: {results.get('overall_status', 'N/A')}")
        print(f"Total Scenarios: {len(results.get('scenario_results', []))}")
        
        # Find scroll depth tracking scenario
        scroll_scenario = None
        for scenario in results.get('scenario_results', []):
            if scenario.get('scenario_id') == 'scroll_depth_tracking':
                scroll_scenario = scenario
                break
        
        if scroll_scenario:
            print(f"\n📊 SCROLL DEPTH TRACKING RESULTS:")
            print(f"Status: {scroll_scenario.get('status', 'N/A')}")
            print(f"Details: {scroll_scenario.get('details', 'N/A')}")
            print(f"Evidence Count: {len(scroll_scenario.get('evidence', []))}")
            
            if scroll_scenario.get('evidence'):
                print(f"\nEvidence:")
                for i, evidence in enumerate(scroll_scenario.get('evidence', []), 1):
                    print(f"  {i}. {evidence}")
        else:
            print("\n❌ No scroll depth tracking scenario found")
        
    except Exception as e:
        print(f"❌ Error during audit: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        db.close()
    
    print("\n" + "=" * 60)
    print("✅ Debug test completed!")

if __name__ == "__main__":
    asyncio.run(test_scroll_debug())
