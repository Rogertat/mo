#!/usr/bin/env python3
"""
Test script to verify audit API endpoints
"""

import requests
import json
import time
import sys
import os

# Add the backend directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

BASE_URL = "http://localhost:8000"

def test_endpoint(method, endpoint, data=None, expected_status=200):
    """Test an API endpoint"""
    url = f"{BASE_URL}{endpoint}"
    
    try:
        if method.upper() == "GET":
            response = requests.get(url)
        elif method.upper() == "POST":
            response = requests.post(url, json=data)
        elif method.upper() == "DELETE":
            response = requests.delete(url)
        else:
            print(f"Unsupported method: {method}")
            return False
            
        print(f"Testing {method} {endpoint}")
        print(f"   Status: {response.status_code}")
        
        if response.status_code == expected_status:
            print(f"   Success")
            if response.content:
                try:
                    result = response.json()
                    print(f"   Response: {json.dumps(result, indent=2)[:200]}...")
                except:
                    print(f"   Response: {response.text[:200]}...")
            return True
        else:
            print(f"   Failed - Expected {expected_status}, got {response.status_code}")
            print(f"   Error: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print(f"   Connection Error - Is the backend server running?")
        return False
    except Exception as e:
        print(f"   Error: {e}")
        return False

def main():
    """Run all endpoint tests"""
    print("Testing Audit API Endpoints")
    print("=" * 50)
    
    # Test 1: Get projects
    print("\n1. Testing Projects Endpoint")
    test_endpoint("GET", "/api/projects")
    
    # Test 2: Get audit summary
    print("\n2. Testing Audit Summary Endpoint")
    test_endpoint("GET", "/api/analytics-presence-audit/summary")
    
    # Test 3: Get all audits
    print("\n3. Testing Get All Audits Endpoint")
    test_endpoint("GET", "/api/analytics-presence-audit")
    
    # Test 4: Run a new audit (this will create logs)
    print("\n4. Testing Run Audit Endpoint")
    audit_data = {
        "project_id": 1,
        "url": "https://example.com",
        "enable_proxy_rotation": True,
        "max_concurrent": 3,
        "audit_depth": "0-10"
    }
    
    success = test_endpoint("POST", "/api/analytics-presence-audit/run", audit_data)
    
    if success:
        # Test 5: Get audit logs (we'll use a test session ID)
        print("\n5. Testing Get Audit Logs Endpoint")
        test_session_id = "test-session-123"
        test_endpoint("GET", f"/api/analytics-presence-audit/{test_session_id}/logs")
    
    print("\n" + "=" * 50)
    print("Endpoint testing completed")

if __name__ == "__main__":
    main()
