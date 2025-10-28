#!/usr/bin/env python3
"""
End-to-end integration test for form tracking with advanced analytics audit engine
"""

import asyncio
import sys
import os
from typing import Dict, Any

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine

# Mock database session
class MockSession:
    pass

# Mock logger
class MockAuditLogger:
    def __init__(self):
        self.audit_session_id = "test-session-123"
        self.logs = []
    
    def info(self, msg):
        self.logs.append(("INFO", msg))
        print(f"[INFO] {msg}")
    
    def error(self, msg):
        self.logs.append(("ERROR", msg))
        print(f"[ERROR] {msg}")
    
    def warning(self, msg):
        self.logs.append(("WARNING", msg))
        print(f"[WARNING] {msg}")


async def test_integration():
    """Test full integration with advanced analytics audit engine"""
    print("="*60)
    print("FULL INTEGRATION TEST")
    print("="*60)
    
    db = MockSession()
    audit_logger = MockAuditLogger()
    
    # Initialize engine
    engine = AdvancedAnalyticsAuditEngine(db)
    
    try:
        # Run comprehensive audit on a test page
        print("\nRunning comprehensive audit with form tracking...")
        print("Note: This will attempt to load a real page with Playwright")
        print("If internet connection is not available, this test may fail")
        
        # Note: In production, this would use a real URL
        # For testing, we use a simple test
        test_url = "https://example.com"
        
        result = await engine.run_comprehensive_audit(
            project_id=1,
            url=test_url,
            audit_logger=audit_logger,
            audit_depth="single"
        )
        
        print("\n" + "="*60)
        print("AUDIT RESULTS")
        print("="*60)
        
        # Check if result has expected structure
        required_keys = [
            'audit_session_id',
            'url',
            'overall_status',
            'health_score',
            'total_scenarios',
            'passed_scenarios',
            'failed_scenarios',
            'warning_scenarios',
            'evidence_summary',
            'recommendations',
            'technical_details',
            'scenario_results'
        ]
        
        print("\nChecking result structure...")
        missing_keys = [k for k in required_keys if k not in result]
        
        if missing_keys:
            print(f"❌ Missing keys: {missing_keys}")
        else:
            print("✅ All required keys present")
        
        # Check for form tracking scenarios
        print("\nChecking for form tracking scenarios...")
        form_scenarios = [
            s for s in result.get('scenario_results', [])
            if 'form' in s.get('scenario_id', '').lower() or 'form' in s.get('scenario_title', '').lower()
        ]
        
        print(f"Found {len(form_scenarios)} form-related scenarios")
        for scenario in form_scenarios:
            print(f"  - {scenario.get('scenario_title', 'Unknown')}: {scenario.get('status', 'UNKNOWN')}")
        
        # Check technical details for form tracking
        print("\nChecking technical details for form tracking...")
        tech_details = result.get('technical_details', {})
        if 'form_tracking_analysis' in tech_details:
            form_analysis = tech_details['form_tracking_analysis']
            print("✅ Form tracking analysis data found in technical details")
            print(f"   Forms found: {form_analysis.get('forms_found', 0)}")
            print(f"   Total scenarios: {form_analysis.get('total_scenarios', 0)}")
            print(f"   Passed scenarios: {form_analysis.get('passed_scenarios', 0)}")
        else:
            print("⚠️  Form tracking analysis not found in technical details")
        
        # Check evidence summary for form tracking
        print("\nChecking evidence summary for form tracking...")
        evidence = result.get('evidence_summary', {})
        form_evidence_keys = [k for k in evidence.keys() if 'form' in k.lower()]
        
        if form_evidence_keys:
            print("✅ Form tracking data found in evidence summary:")
            for key in form_evidence_keys:
                print(f"   {key}: {evidence[key]}")
        else:
            print("⚠️  Form tracking data not found in evidence summary")
        
        print("\n" + "="*60)
        print("INTEGRATION TEST SUMMARY")
        print("="*60)
        print(f"Overall Status: {result.get('overall_status', 'UNKNOWN')}")
        print(f"Health Score: {result.get('health_score', 0)}%")
        print(f"Total Scenarios: {result.get('total_scenarios', 0)}")
        print(f"Passed: {result.get('passed_scenarios', 0)}")
        print(f"Failed: {result.get('failed_scenarios', 0)}")
        print(f"Warnings: {result.get('warning_scenarios', 0)}")
        print("="*60)
        
        return True
        
    except Exception as e:
        print(f"\n❌ Integration test failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """Main test runner"""
    success = await test_integration()
    
    if success:
        print("\n✅ Integration test completed!")
        return 0
    else:
        print("\n❌ Integration test failed!")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

