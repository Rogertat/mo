#!/usr/bin/env python3
"""
Test API endpoint directly
"""

import sys
import os
import asyncio
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import get_db
from services.comprehensive_audit_service import ComprehensiveAuditService

async def test_api_direct():
    """Test the API endpoint logic directly"""
    print("Testing API Endpoint Logic Directly")
    print("=" * 50)
    
    try:
        # Get database session
        db = next(get_db())
        
        # Create comprehensive audit service (same as API endpoint)
        service = ComprehensiveAuditService(db)
        
        # Run audit (same parameters as API call)
        print("1. Running audit with API parameters...")
        result = await service.create_comprehensive_audit(
            project_id=586,
            url="https://www.axisbank.com",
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
            
            if logs:
                print("   Recent logs:")
                for log in logs[-3:]:  # Show last 3 logs
                    print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")
            else:
                print("   No logs found - this indicates the issue")
        
    except Exception as e:
        print(f"Error testing API logic: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_api_direct())
