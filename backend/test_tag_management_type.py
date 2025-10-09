"""
Test script to verify the new 'tag_management_type' column is working
"""
import requests
import json

# Test the new column by creating a project with tag_management_type
def test_tag_management_type():
    base_url = "http://localhost:8000"
    
    # Test data with the new field
    test_project = {
        "title": "Test Project with Tag Management Type",
        "owner": "Test User",
        "project_type": "test",
        "project_name": "Tag Management Test",
        "project_description": "Testing the new tag_management_type column",
        "project_industry": "Technology",
        "project_platform": "Web",
        "project_domain_url": "https://test.example.com",
        "project_environment": "Development",
        "project_analytics_tool": "Google Analytics",
        "tag_management_type": "Automated",  # New field
        "is_active": True
    }
    
    try:
        # Create a new project
        print("Creating project with tag_management_type...")
        response = requests.post(f"{base_url}/api/projects", json=test_project)
        
        if response.status_code in [200, 201]:
            project_data = response.json()
            print(f"SUCCESS: Project created successfully!")
            print(f"Project ID: {project_data.get('id')}")
            print(f"Tag Management Type: {project_data.get('tag_management_type')}")
            
            # Test updating the tag_management_type
            project_id = project_data.get('id')
            update_data = {
                "tag_management_type": "Manual"
            }
            
            print(f"\nUpdating project {project_id} tag_management_type to 'Manual'...")
            update_response = requests.put(f"{base_url}/api/projects/{project_id}", json=update_data)
            
            if update_response.status_code == 200:
                updated_project = update_response.json()
                print(f"SUCCESS: Project updated successfully!")
                print(f"Updated Tag Management Type: {updated_project.get('tag_management_type')}")
            else:
                print(f"ERROR: Failed to update project: {update_response.status_code}")
                print(update_response.text)
                
        else:
            print(f"ERROR: Failed to create project: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"ERROR: Error testing tag_management_type: {str(e)}")

if __name__ == "__main__":
    test_tag_management_type()
