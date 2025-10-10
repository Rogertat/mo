"""
Test script to verify the new Audit table functionality
"""
import requests
import json
from datetime import datetime

# Test the new Audit table by creating, reading, updating, and deleting audits
def test_audit_table():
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
                    "title": "Test Project for Audit",
                    "owner": "Test User",
                    "project_type": "test",
                    "project_name": "Audit Test Project",
                    "project_description": "Testing the new Audit table",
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
    
    # Test data for creating an audit
    test_audit = {
        "project_id": project_id,
        "project_name": project_name,
        "analytics_tool": "Google Analytics",
        "platform": "Web",
        "audit_date": datetime.now().isoformat(),
        "tag_health": "Good",
        "status": "completed"
    }
    
    try:
        # Test 1: Create a new audit
        print("\n1. Creating a new audit...")
        response = requests.post(f"{base_url}/api/audits", json=test_audit)
        
        if response.status_code in [200, 201]:
            audit_data = response.json()
            print(f"SUCCESS: Audit created successfully!")
            print(f"Audit ID: {audit_data.get('id')}")
            print(f"Project ID: {audit_data.get('project_id')}")
            print(f"Status: {audit_data.get('status')}")
            print(f"Tag Health: {audit_data.get('tag_health')}")
            
            audit_id = audit_data.get('id')
            
            # Test 2: Get the created audit
            print(f"\n2. Getting audit {audit_id}...")
            get_response = requests.get(f"{base_url}/api/audits/{audit_id}")
            
            if get_response.status_code == 200:
                get_audit_data = get_response.json()
                print(f"SUCCESS: Retrieved audit successfully!")
                print(f"Audit details: {json.dumps(get_audit_data, indent=2)}")
            else:
                print(f"ERROR: Failed to get audit: {get_response.status_code}")
                print(get_response.text)
            
            # Test 3: Update the audit
            print(f"\n3. Updating audit {audit_id}...")
            update_data = {
                "tag_health": "Poor",
                "status": "failed"
            }
            
            update_response = requests.put(f"{base_url}/api/audits/{audit_id}", json=update_data)
            
            if update_response.status_code == 200:
                updated_audit = update_response.json()
                print(f"SUCCESS: Audit updated successfully!")
                print(f"Updated Tag Health: {updated_audit.get('tag_health')}")
                print(f"Updated Status: {updated_audit.get('status')}")
            else:
                print(f"ERROR: Failed to update audit: {update_response.status_code}")
                print(update_response.text)
            
            # Test 4: Get all audits
            print(f"\n4. Getting all audits...")
            all_audits_response = requests.get(f"{base_url}/api/audits")
            
            if all_audits_response.status_code == 200:
                all_audits_data = all_audits_response.json()
                print(f"SUCCESS: Retrieved all audits!")
                print(f"Total audits: {all_audits_data.get('count')}")
                print(f"Audits: {json.dumps(all_audits_data.get('data', []), indent=2)}")
            else:
                print(f"ERROR: Failed to get all audits: {all_audits_response.status_code}")
                print(all_audits_response.text)
            
            # Test 5: Get audits for specific project
            print(f"\n5. Getting audits for project {project_id}...")
            project_audits_response = requests.get(f"{base_url}/api/projects/{project_id}/audits")
            
            if project_audits_response.status_code == 200:
                project_audits_data = project_audits_response.json()
                print(f"SUCCESS: Retrieved project audits!")
                print(f"Project: {project_audits_data.get('project_name')}")
                print(f"Audit count: {project_audits_data.get('count')}")
                print(f"Audits: {json.dumps(project_audits_data.get('audits', []), indent=2)}")
            else:
                print(f"ERROR: Failed to get project audits: {project_audits_response.status_code}")
                print(project_audits_response.text)
            
            # Test 6: Delete the audit
            print(f"\n6. Deleting audit {audit_id}...")
            delete_response = requests.delete(f"{base_url}/api/audits/{audit_id}")
            
            if delete_response.status_code == 200:
                delete_data = delete_response.json()
                print(f"SUCCESS: Audit deleted successfully!")
                print(f"Message: {delete_data.get('message')}")
            else:
                print(f"ERROR: Failed to delete audit: {delete_response.status_code}")
                print(delete_response.text)
                
        else:
            print(f"ERROR: Failed to create audit: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"ERROR: Error testing audit table: {str(e)}")

if __name__ == "__main__":
    test_audit_table()
