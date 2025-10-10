#!/usr/bin/env python3
"""
Simple test script for project-based audit integration
Tests the new audit system with real API endpoints
"""

import requests
import json
import time
from typing import Dict, Any

BASE_URL = "http://localhost:8000"

def test_basic_endpoints():
    """Test basic API endpoints"""
    print("Testing Basic API Endpoints")
    print("=" * 50)
    
    # Test 1: Get projects
    print("\n1. Testing GET /api/projects")
    try:
        response = requests.get(f"{BASE_URL}/api/projects")
        if response.status_code == 200:
            projects = response.json()
            print(f"SUCCESS: Found {len(projects.get('data', []))} projects")
            
            if projects.get('data'):
                project_id = projects['data'][0]['id']
                project_name = projects['data'][0]['title']
                print(f"   Using project: {project_name} (ID: {project_id})")
                
                # Test 2: Get audit summary
                print(f"\n2. Testing GET /api/projects/{project_id}/audits/summary")
                response = requests.get(f"{BASE_URL}/api/projects/{project_id}/audits/summary")
                if response.status_code == 200:
                    summary = response.json()
                    print(f"SUCCESS: Audit summary retrieved")
                    print(f"   Total audits: {summary['summary']['total_audits']}")
                    print(f"   Completed audits: {summary['summary']['completed_audits']}")
                    print(f"   Running audits: {summary['summary']['running_audits']}")
                    print(f"   Average score: {summary['summary']['average_score']}")
                else:
                    print(f"FAILED: Could not get audit summary: {response.status_code}")
                
                # Test 3: Start a new audit
                print(f"\n3. Testing POST /api/projects/{project_id}/audit/start")
                audit_data = {
                    "audit_type": "single_url",
                    "crawl_depth": 2,
                    "max_pages": 10,
                    "proxy_enabled": True,
                    "max_concurrent": 3
                }
                
                response = requests.post(
                    f"{BASE_URL}/api/projects/{project_id}/audit/start",
                    json=audit_data,
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code in [200, 201]:
                    result = response.json()
                    print(f"SUCCESS: Audit started")
                    print(f"   Audit ID: {result.get('audit_id')}")
                    print(f"   Celery Task ID: {result.get('celery_task_id')}")
                    print(f"   Status: {result.get('status')}")
                    
                    audit_id = result.get('audit_id')
                    
                    if audit_id:
                        # Test 4: Get audit status
                        print(f"\n4. Testing GET /api/audits/{audit_id}/status")
                        time.sleep(2)  # Wait a bit for the audit to start
                        
                        response = requests.get(f"{BASE_URL}/api/audits/{audit_id}/status")
                        if response.status_code == 200:
                            status = response.json()
                            print(f"SUCCESS: Audit status retrieved")
                            print(f"   Status: {status.get('status')}")
                            print(f"   Audit Type: {status.get('audit_type')}")
                            print(f"   Pages Crawled: {status.get('pages_crawled')}")
                            if status.get('progress'):
                                print(f"   Progress: {status.get('progress')}")
                        else:
                            print(f"FAILED: Could not get audit status: {response.status_code}")
                
                else:
                    print(f"FAILED: Could not start audit: {response.status_code}")
                    print(f"   Response: {response.text}")
            
        else:
            print(f"FAILED: Could not get projects: {response.status_code}")
            print(f"   Response: {response.text}")
    
    except requests.exceptions.ConnectionError:
        print("FAILED: Connection error - make sure the backend server is running on port 8000")
    except Exception as e:
        print(f"FAILED: Unexpected error: {e}")
    
    print("\n" + "=" * 50)
    print("Test completed")

def test_audit_endpoints():
    """Test individual audit endpoints"""
    print("\nTesting Individual Audit Endpoints")
    print("=" * 50)
    
    # Test audit list
    print("\n1. Testing GET /api/audits")
    try:
        response = requests.get(f"{BASE_URL}/api/audits")
        if response.status_code == 200:
            audits = response.json()
            print(f"SUCCESS: Found {len(audits.get('data', []))} audits")
        else:
            print(f"FAILED: Could not get audits: {response.status_code}")
    except Exception as e:
        print(f"FAILED: Error: {e}")
    
    # Test audit logs list
    print("\n2. Testing GET /api/audit-logs")
    try:
        response = requests.get(f"{BASE_URL}/api/audit-logs")
        if response.status_code == 200:
            logs = response.json()
            print(f"SUCCESS: Found {len(logs.get('data', []))} audit logs")
        else:
            print(f"FAILED: Could not get audit logs: {response.status_code}")
    except Exception as e:
        print(f"FAILED: Error: {e}")

if __name__ == "__main__":
    print("Starting Project Audit Integration Tests")
    print("Make sure the backend server is running on http://localhost:8000")
    print()
    
    # Test individual endpoints first
    test_audit_endpoints()
    
    # Test full integration
    test_basic_endpoints()
    
    print("\nAll tests completed!")
    print("\nNext steps:")
    print("1. Start the frontend to see the updated audit dashboard")
    print("2. Test the real-time audit functionality")
    print("3. Verify the Celery integration is working")
