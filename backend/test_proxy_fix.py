#!/usr/bin/env python3
"""
Test script to verify proxy rotation fix
Tests both with and without proxy rotation
"""

import asyncio
import logging
from playwright.async_api import async_playwright
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine
from services.audit_logger import AuditLogger
from sqlalchemy.orm import Session
from database import engine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_proxy_fix():
    """Test the proxy rotation fix"""
    
    print("🧪 Testing Proxy Rotation Fix")
    print("=" * 50)
    
    # Create database session
    db = Session(engine)
    
    try:
        # Test 1: With proxy rotation disabled
        print("\n📋 TEST 1: Proxy Rotation DISABLED")
        print("-" * 40)
        
        audit_engine = AdvancedAnalyticsAuditEngine(db)
        audit_logger = AuditLogger("test_no_proxy")
        
        test_url = "https://www.citibank.ae/wealth-management/citigold-private-client/apply-now"
        
        try:
            result = await audit_engine.run_comprehensive_audit(
                project_id=594,
                url=test_url,
                audit_logger=audit_logger,
                audit_depth="single",
                enable_proxy_rotation=False  # Disable proxy rotation
            )
            
            print(f"✅ Test 1 Result:")
            print(f"   Status: {result.get('overall_status', 'Unknown')}")
            print(f"   Scenarios: {result.get('total_scenarios', 0)}")
            print(f"   Passed: {result.get('passed_scenarios', 0)}")
            print(f"   Failed: {result.get('failed_scenarios', 0)}")
            print(f"   Health Score: {result.get('health_score', 0)}")
            
            if result.get('total_scenarios', 0) > 0:
                print("✅ SUCCESS: Audit completed with scenarios tested")
            else:
                print("❌ FAILED: No scenarios tested")
                
        except Exception as e:
            print(f"❌ Test 1 Error: {e}")
        
        # Test 2: With proxy rotation enabled (should fail gracefully)
        print("\n📋 TEST 2: Proxy Rotation ENABLED")
        print("-" * 40)
        
        audit_logger2 = AuditLogger("test_with_proxy")
        
        try:
            result2 = await audit_engine.run_comprehensive_audit(
                project_id=594,
                url=test_url,
                audit_logger=audit_logger2,
                audit_depth="single",
                enable_proxy_rotation=True  # Enable proxy rotation
            )
            
            print(f"✅ Test 2 Result:")
            print(f"   Status: {result2.get('overall_status', 'Unknown')}")
            print(f"   Scenarios: {result2.get('total_scenarios', 0)}")
            print(f"   Passed: {result2.get('passed_scenarios', 0)}")
            print(f"   Failed: {result2.get('failed_scenarios', 0)}")
            print(f"   Health Score: {result2.get('health_score', 0)}")
            
            if result2.get('total_scenarios', 0) > 0:
                print("✅ SUCCESS: Audit completed with scenarios tested")
            else:
                print("❌ FAILED: No scenarios tested")
                
        except Exception as e:
            print(f"❌ Test 2 Error: {e}")
        
        print("\n" + "=" * 50)
        print("🔍 PROXY FIX TEST COMPLETE")
        print("=" * 50)
        
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(test_proxy_fix())
