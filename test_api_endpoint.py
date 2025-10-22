#!/usr/bin/env python3
"""
Test script to verify the audit API endpoint works correctly after the fix
"""

import sys
import os
import requests
import json
import time

# Add backend to path
sys.path.append(os.path.join(os.path.dirname(__file__), 'backend'))

def test_audit_api_endpoint():
    """Test the actual audit API endpoint"""
    try:
        # Test the audit status endpoint directly
        base_url = "http://localhost:8000"  # Adjust if your server runs on different port
        
        # First, let's test if the server is running
        try:
            response = requests.get(f"{base_url}/docs", timeout=5)
            if response.status_code == 200:
                print("✅ Server is running")
            else:
                print(f"❌ Server responded with status {response.status_code}")
                return False
        except requests.exceptions.RequestException as e:
            print(f"❌ Server is not running or not accessible: {e}")
            print("Please start the backend server first with: python main.py")
            return False
        
        # Test a simple audit status endpoint (this was returning "Database temporarily unavailable")
        test_session_id = "test_api_session_123"
        
        try:
            response = requests.get(f"{base_url}/api/analytics-presence-audit/{test_session_id}/status", timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                print(f"✅ API endpoint responded successfully")
                print(f"Response: {json.dumps(data, indent=2)}")
                
                # Check if we get the expected error for non-existent session
                if "Database temporarily unavailable" in str(data):
                    print("❌ Still getting 'Database temporarily unavailable' error")
                    return False
                else:
                    print("✅ No 'Database temporarily unavailable' error - fix is working!")
                    return True
            else:
                print(f"❌ API endpoint returned status {response.status_code}")
                print(f"Response: {response.text}")
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"❌ API request failed: {e}")
            return False
            
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False

def test_database_connection():
    """Test database connection directly"""
    try:
        from database import get_db_session
        from models import ProjectDB
        from sqlmodel import select
        
        print("🧪 Testing database connection...")
        
        with get_db_session() as db:
            statement = select(ProjectDB).limit(1)
            projects = db.exec(statement).all()
            print(f"✅ Database connection successful - found {len(projects)} projects")
            return True
            
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False

def main():
    """Run all tests"""
    print("🚀 Testing audit API endpoint after session management fix...")
    print("=" * 60)
    
    # Test 1: Database connection
    print("\n📋 Testing database connection...")
    db_test = test_database_connection()
    
    # Test 2: API endpoint
    print("\n📋 Testing API endpoint...")
    api_test = test_audit_api_endpoint()
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 TEST RESULTS SUMMARY")
    print("=" * 60)
    
    tests = [
        ("Database Connection", db_test),
        ("API Endpoint", api_test),
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, result in tests:
        status = "✅ PASSED" if result else "❌ FAILED"
        print(f"{test_name}: {status}")
        if result:
            passed += 1
    
    print(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 ALL TESTS PASSED! The session management fix is working correctly.")
        print("✅ The dev environment audit should now complete successfully.")
    else:
        print(f"⚠️  {total - passed} tests failed. The fix may need additional work.")
    
    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
