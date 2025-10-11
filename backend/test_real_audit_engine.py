#!/usr/bin/env python3
"""
Test script to verify real audit engine functionality
"""

import sys
import os
import asyncio
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import get_db
from services.real_audit_engine import RealAuditEngine
from services.audit_logger import AuditLogger

async def test_real_audit_engine():
    """Test real audit engine functionality"""
    print("Testing Real Audit Engine")
    print("=" * 50)
    
    try:
        # Get database session
        db = next(get_db())
        
        # Create audit logger
        audit_logger = AuditLogger("test-real-engine-123", 586)
        
        # Create real audit engine
        print("1. Creating real audit engine...")
        real_engine = RealAuditEngine(db)
        print(f"   Loaded {len(real_engine.scenarios)} scenarios")
        
        # Test the comprehensive audit
        print("2. Running comprehensive audit...")
        audit_data = await real_engine.run_comprehensive_audit(586, "https://example.com", audit_logger)
        
        print("3. Audit completed successfully!")
        print(f"   Health score: {audit_data.get('health_score', 'N/A')}")
        print(f"   Total scenarios: {audit_data.get('total_scenarios', 'N/A')}")
        print(f"   Passed scenarios: {audit_data.get('passed_scenarios', 'N/A')}")
        
        # Check logs
        print("4. Checking audit logs...")
        logs = audit_logger.get_logs()
        print(f"   Found {len(logs)} logs")
        
        for log in logs[-5:]:  # Show last 5 logs
            print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")
            
    except Exception as e:
        print(f"Error testing real audit engine: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_real_audit_engine())
