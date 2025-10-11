#!/usr/bin/env python3
"""
Test script to verify real audit logs are being captured
"""

import requests
import json
import time

BASE_URL = "http://localhost:8000"

def test_real_audit_flow():
    """Test the complete audit flow with real logging"""
    print("Testing Real Audit Flow with Logging")
    print("=" * 50)
    
    # Step 1: Run a new audit
    print("\n1. Running new audit...")
    audit_data = {
        "project_id": 586,  # Use existing project
        "url": "https://www.axisbank.com",
        "enable_proxy_rotation": True,
        "max_concurrent": 3,
        "audit_depth": "0-10"
    }
    
    response = requests.post(f"{BASE_URL}/api/analytics-presence-audit/run", json=audit_data)
    
    if response.status_code == 200:
        result = response.json()
        audit_session_id = result.get("audit_session_id")
        print(f"   Audit started with session ID: {audit_session_id}")
        
        # Step 2: Wait a bit for logs to be generated
        print("\n2. Waiting for logs to be generated...")
        time.sleep(5)
        
        # Step 3: Check logs
        print("\n3. Checking audit logs...")
        logs_response = requests.get(f"{BASE_URL}/api/analytics-presence-audit/{audit_session_id}/logs")
        
        if logs_response.status_code == 200:
            logs_data = logs_response.json()
            logs = logs_data.get("logs", [])
            print(f"   Found {len(logs)} log entries")
            
            if logs:
                print("   Recent logs:")
                for log in logs[-5:]:  # Show last 5 logs
                    print(f"     [{log.get('timestamp', 'N/A')}] {log.get('level', 'INFO')}: {log.get('message', 'N/A')}")
            else:
                print("   No logs found - this might indicate a logging issue")
        else:
            print(f"   Failed to get logs: {logs_response.status_code}")
            print(f"   Error: {logs_response.text}")
    else:
        print(f"   Failed to start audit: {response.status_code}")
        print(f"   Error: {response.text}")

if __name__ == "__main__":
    test_real_audit_flow()
