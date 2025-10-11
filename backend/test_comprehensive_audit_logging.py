#!/usr/bin/env python3
"""
Test comprehensive audit service logging
"""

import sys
import os
import asyncio
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import get_db
from services.comprehensive_audit_service import ComprehensiveAuditService

async def test_comprehensive_audit_logging():
    """Test comprehensive audit service logging"""
    print("Testing Comprehensive Audit Service Logging")
    print("=" * 50)
    
    try:
        # Get database session
        db = next(get_db())
        
        # Create comprehensive audit service
        service = ComprehensiveAuditService(db)
        
        # Run a comprehensive audit
        print("1. Running comprehensive audit...")
        result = await service.create_comprehensive_audit(
            project_id=586,
            url="https://example.com",
            audit_depth="0-10"
        )
        
        print("2. Audit completed!")
        print(f"   Session ID: {result.get('audit_session_id', 'N/A')}")
        print(f"   Status: {result.get('status', 'N/A')}")
        
        # Check logs for this session
        session_id = result.get('audit_session_id')
        if session_id:
            print(f"3. Checking logs for session: {session_id}")
            
            from services.audit_logger import AuditLogManager
            logs = AuditLogManager.get_audit_logs(session_id)
            print(f"   Found {len(logs)} logs")
            
            for log in logs[-5:]:  # Show last 5 logs
                print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")
        
    except Exception as e:
        print(f"Error testing comprehensive audit: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_comprehensive_audit_logging())
