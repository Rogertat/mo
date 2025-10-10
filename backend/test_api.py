#!/usr/bin/env python3
"""
Test API endpoints directly
"""

import os
os.environ['USE_SQLITE'] = 'true'
os.environ['PYTHONIOENCODING'] = 'utf-8'

from fastapi.testclient import TestClient
from main import app

def test_api():
    client = TestClient(app)
    
    try:
        # Test the projects endpoint
        response = client.get("/api/projects")
        print(f"Status Code: {response.status_code}")
        print(f"Response: {response.text[:500]}...")
        
        if response.status_code == 200:
            data = response.json()
            print(f"Success! Found {len(data.get('data', []))} projects")
        else:
            print(f"Error: {response.status_code}")
            
    except Exception as e:
        print(f"Exception: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_api()