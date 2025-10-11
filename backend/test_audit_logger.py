#!/usr/bin/env python3
"""
Test script to verify audit logger database functionality
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.audit_logger import AuditLogger
import time

def test_audit_logger():
    """Test audit logger database functionality"""
    print("Testing Audit Logger Database Functionality")
    print("=" * 50)
    
    # Create audit logger
    audit_logger = AuditLogger("test-session-123", 586)
    
    print("1. Testing basic logging...")
    audit_logger.info("Test info message")
    audit_logger.warning("Test warning message")
    audit_logger.error("Test error message")
    audit_logger.success("Test success message")
    
    print("2. Waiting for database writes...")
    time.sleep(2)
    
    print("3. Checking logs in memory...")
    logs = audit_logger.get_logs()
    print(f"   Found {len(logs)} logs in memory")
    
    for log in logs:
        print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")
    
    print("4. Testing database retrieval...")
    from services.audit_logger import AuditLogManager
    db_logs = AuditLogManager.get_audit_logs("test-session-123")
    print(f"   Found {len(db_logs)} logs in database")
    
    for log in db_logs:
        print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")

if __name__ == "__main__":
    test_audit_logger()
