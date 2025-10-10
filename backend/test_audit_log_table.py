"""
Test script to verify the new AuditLog table functionality
"""
import requests
import json
from datetime import datetime

# Test the new AuditLog table by creating, reading, updating, and deleting audit logs
def test_audit_log_table():
    base_url = "http://localhost:8000"
    
    # First, get an existing project to use for testing
    print("Getting existing projects...")
    try:
        projects_response = requests.get(f"{base_url}/api/projects")
        if projects_response.status_code == 200:
            projects_data = projects_response.json()
            if projects_data.get('projects') and len(projects_data['projects']) > 0:
                test_project = projects_data['projects'][0]
                project_id = test_project['id']
                project_name = test_project['title']
                print(f"Using project: {project_name} (ID: {project_id})")
            else:
                print("No projects found. Creating a test project first...")
                # Create a test project
                test_project_data = {
                    "title": "Test Project for AuditLog",
                    "owner": "Test User",
                    "project_type": "test",
                    "project_name": "AuditLog Test Project",
                    "project_description": "Testing the new AuditLog table",
                    "project_industry": "Technology",
                    "project_platform": "Web",
                    "project_domain_url": "https://test.example.com",
                    "project_environment": "Development",
                    "project_analytics_tool": "Google Analytics",
                    "tag_management_type": "Manual",
                    "is_active": True
                }
                
                project_response = requests.post(f"{base_url}/api/projects", json=test_project_data)
                if project_response.status_code in [200, 201]:
                    project_data = project_response.json()
                    project_id = project_data['id']
                    project_name = project_data['title']
                    print(f"Created test project: {project_name} (ID: {project_id})")
                else:
                    print(f"Failed to create test project: {project_response.status_code}")
                    return
        else:
            print(f"Failed to get projects: {projects_response.status_code}")
            return
    except Exception as e:
        print(f"Error getting projects: {str(e)}")
        return
    
    # Test data for creating an audit log
    test_audit_log = {
        "project_id": project_id,
        "project_name": project_name,
        "tag_detected": "Google Analytics, Google Tag Manager, Facebook Pixel",
        "issues_found": "Missing conversion tracking, Duplicate tags detected, Slow loading tags",
        "score": 75.5,
        "full_analysis": {
            "summary": "Overall tag health is good with some issues",
            "tags_found": [
                {"name": "Google Analytics", "status": "active", "version": "gtag"},
                {"name": "Google Tag Manager", "status": "active", "version": "latest"},
                {"name": "Facebook Pixel", "status": "active", "version": "v2.0"}
            ],
            "issues": [
                {"type": "performance", "severity": "medium", "description": "Slow loading tags"},
                {"type": "duplication", "severity": "low", "description": "Duplicate tags detected"},
                {"type": "tracking", "severity": "high", "description": "Missing conversion tracking"}
            ],
            "recommendations": [
                "Implement conversion tracking",
                "Remove duplicate tags",
                "Optimize tag loading performance"
            ],
            "score_breakdown": {
                "tag_implementation": 80,
                "performance": 70,
                "tracking_accuracy": 75,
                "overall": 75.5
            }
        }
    }
    
    try:
        # Test 1: Create a new audit log
        print("\n1. Creating a new audit log...")
        response = requests.post(f"{base_url}/api/audit-logs", json=test_audit_log)
        
        if response.status_code in [200, 201]:
            audit_log_data = response.json()
            print(f"SUCCESS: Audit log created successfully!")
            print(f"Audit Log ID: {audit_log_data.get('id')}")
            print(f"Project ID: {audit_log_data.get('project_id')}")
            print(f"Score: {audit_log_data.get('score')}")
            print(f"Tags Detected: {audit_log_data.get('tag_detected')}")
            
            audit_log_id = audit_log_data.get('id')
            
            # Test 2: Get the created audit log
            print(f"\n2. Getting audit log {audit_log_id}...")
            get_response = requests.get(f"{base_url}/api/audit-logs/{audit_log_id}")
            
            if get_response.status_code == 200:
                get_audit_log_data = get_response.json()
                print(f"SUCCESS: Retrieved audit log successfully!")
                print(f"Full Analysis: {json.dumps(get_audit_log_data.get('full_analysis'), indent=2)}")
            else:
                print(f"ERROR: Failed to get audit log: {get_response.status_code}")
                print(get_response.text)
            
            # Test 3: Update the audit log
            print(f"\n3. Updating audit log {audit_log_id}...")
            update_data = {
                "score": 85.0,
                "issues_found": "Minor performance issues, All tracking working correctly",
                "full_analysis": {
                    "summary": "Updated analysis - improved performance",
                    "tags_found": [
                        {"name": "Google Analytics", "status": "active", "version": "gtag"},
                        {"name": "Google Tag Manager", "status": "active", "version": "latest"},
                        {"name": "Facebook Pixel", "status": "active", "version": "v2.0"}
                    ],
                    "issues": [
                        {"type": "performance", "severity": "low", "description": "Minor performance issues"}
                    ],
                    "recommendations": [
                        "Continue monitoring performance",
                        "Consider tag optimization"
                    ],
                    "score_breakdown": {
                        "tag_implementation": 90,
                        "performance": 85,
                        "tracking_accuracy": 85,
                        "overall": 85.0
                    }
                }
            }
            
            update_response = requests.put(f"{base_url}/api/audit-logs/{audit_log_id}", json=update_data)
            
            if update_response.status_code == 200:
                updated_audit_log = update_response.json()
                print(f"SUCCESS: Audit log updated successfully!")
                print(f"Updated Score: {updated_audit_log.get('score')}")
                print(f"Updated Issues: {updated_audit_log.get('issues_found')}")
            else:
                print(f"ERROR: Failed to update audit log: {update_response.status_code}")
                print(update_response.text)
            
            # Test 4: Get all audit logs
            print(f"\n4. Getting all audit logs...")
            all_audit_logs_response = requests.get(f"{base_url}/api/audit-logs")
            
            if all_audit_logs_response.status_code == 200:
                all_audit_logs_data = all_audit_logs_response.json()
                print(f"SUCCESS: Retrieved all audit logs!")
                print(f"Total audit logs: {all_audit_logs_data.get('count')}")
                print(f"Audit logs: {json.dumps(all_audit_logs_data.get('data', []), indent=2)}")
            else:
                print(f"ERROR: Failed to get all audit logs: {all_audit_logs_response.status_code}")
                print(all_audit_logs_response.text)
            
            # Test 5: Get audit logs for specific project
            print(f"\n5. Getting audit logs for project {project_id}...")
            project_audit_logs_response = requests.get(f"{base_url}/api/projects/{project_id}/audit-logs")
            
            if project_audit_logs_response.status_code == 200:
                project_audit_logs_data = project_audit_logs_response.json()
                print(f"SUCCESS: Retrieved project audit logs!")
                print(f"Project: {project_audit_logs_data.get('project_name')}")
                print(f"Audit log count: {project_audit_logs_data.get('count')}")
                print(f"Audit logs: {json.dumps(project_audit_logs_data.get('audit_logs', []), indent=2)}")
            else:
                print(f"ERROR: Failed to get project audit logs: {project_audit_logs_response.status_code}")
                print(project_audit_logs_response.text)
            
            # Test 6: Filter audit logs by score
            print(f"\n6. Getting audit logs with score >= 80...")
            filtered_audit_logs_response = requests.get(f"{base_url}/api/audit-logs?min_score=80")
            
            if filtered_audit_logs_response.status_code == 200:
                filtered_audit_logs_data = filtered_audit_logs_response.json()
                print(f"SUCCESS: Retrieved filtered audit logs!")
                print(f"Filtered audit logs count: {filtered_audit_logs_data.get('count')}")
                print(f"Filtered audit logs: {json.dumps(filtered_audit_logs_data.get('data', []), indent=2)}")
            else:
                print(f"ERROR: Failed to get filtered audit logs: {filtered_audit_logs_response.status_code}")
                print(filtered_audit_logs_response.text)
            
            # Test 7: Delete the audit log
            print(f"\n7. Deleting audit log {audit_log_id}...")
            delete_response = requests.delete(f"{base_url}/api/audit-logs/{audit_log_id}")
            
            if delete_response.status_code == 200:
                delete_data = delete_response.json()
                print(f"SUCCESS: Audit log deleted successfully!")
                print(f"Message: {delete_data.get('message')}")
            else:
                print(f"ERROR: Failed to delete audit log: {delete_response.status_code}")
                print(delete_response.text)
                
        else:
            print(f"ERROR: Failed to create audit log: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"ERROR: Error testing audit log table: {str(e)}")

if __name__ == "__main__":
    test_audit_log_table()
