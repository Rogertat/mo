#!/usr/bin/env python3
"""
Configuration Generator Utility
Extracts and restructures frontend data to update config_example.py

Adobe credentials are read from the request payload first, then from env
(ADOBE_CLIENT_ID, ADOBE_CLIENT_SECRET, ADOBE_API_KEY, ADOBE_IMS_ORG,
ADOBE_COMPANY_ID). No secrets are hardcoded.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except Exception:
    pass


def _from_payload_or_env(
    frontend_data: Dict[str, Any],
    key: str,
    *env_names: str,
    default: str = "",
) -> str:
    raw = frontend_data.get(key)
    if raw is not None and str(raw).strip():
        return raw
    for name in env_names:
        env = (os.getenv(name) or "").strip()
        if env:
            return env
    return default

def extract_project_complete_details(frontend_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract and restructure project complete details from frontend data
    """
    return {
        "goals": frontend_data.get("goals", []),
        "project_title": frontend_data.get("project_title", ""),
        "project_details": frontend_data.get("project_details"),
        "project_domain": frontend_data.get("project_domain", ""),
        "project_platform": frontend_data.get("project_platform", "web")
    }

def extract_autotag_form_data(frontend_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract autotag form data from frontend and structure it for SAMPLE_CREDENTIALS
    """
    return {
        # Adobe API Credentials (Step 1)
        "client_id": _from_payload_or_env(
            frontend_data, "client_id", "ADOBE_CLIENT_ID", "ADOBE_API_KEY"
        ),
        "client_secret": _from_payload_or_env(
            frontend_data, "client_secret", "ADOBE_CLIENT_SECRET"
        ),
        "scope": frontend_data.get("scope", "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles"),
        "access_token": _from_payload_or_env(
            frontend_data, "access_token", "ADOBE_ACCESS_TOKEN"
        ),
        
        # Adobe Organization Details
        "organization_id": _from_payload_or_env(
            frontend_data, "organization_id", "ADOBE_IMS_ORG"
        ),
        "company_id": _from_payload_or_env(
            frontend_data, "company_id", "ADOBE_COMPANY_ID"
        ),
        "ims": frontend_data.get("ims", "ims-na1.adobelogin.com"),
        
        # Property Configuration (Step 2)
        "property_name": frontend_data.get("property_name", ""),
        "property_id": frontend_data.get("property_id", ""),
        "domain": frontend_data.get("domain", ""),
        
        # Report Suites
        "report_suite_dev": frontend_data.get("report_suite_dev", ""),
        "report_suite_staging": frontend_data.get("report_suite_staging", ""),
        "report_suite_prod": frontend_data.get("report_suite_prod", ""),
        
        # Project Information
        "project_id": frontend_data.get("project_id", 1),
        "project_name": frontend_data.get("project_name", "Test Project"),
        
        # Configuration Details
        "config_id": frontend_data.get("config_id", f"config_{int(datetime.now().timestamp())}"),
        "status": frontend_data.get("status", "pending"),
        "progress": frontend_data.get("progress", 0),
        "created_at": frontend_data.get("created_at", datetime.now().isoformat()),
        
        # Extension IDs (for future use)
        "extension_id": frontend_data.get("extension_id"),
        "analytics_extension_id": frontend_data.get("analytics_extension_id"),
        "plugins_extension_id": frontend_data.get("plugins_extension_id"),
        "datalayer_extension_id": frontend_data.get("datalayer_extension_id"),
        
        # Legacy fields for backward compatibility
        "api_key": _from_payload_or_env(
            frontend_data, "client_id", "ADOBE_CLIENT_ID", "ADOBE_API_KEY"
        ),
        "ims_org": _from_payload_or_env(
            frontend_data, "organization_id", "ADOBE_IMS_ORG"
        ),
        "technical_account_id": _from_payload_or_env(
            frontend_data, "technical_account_id", "ADOBE_TECHNICAL_ACCOUNT_ID"
        ),
        "scopes": frontend_data.get("scope", "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles")
    }

def generate_config_file(project_data: Dict[str, Any], autotag_data: Dict[str, Any], output_file: str = "config_example.py"):
    """
    Generate the config_example.py file with restructured data
    """
    config_content = f'''# Configuration example for testing the FastAPI service
# Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(project_data, indent=4, default=str)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(autotag_data, indent=4, default=str)}
'''
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(config_content)
    
    print(f" Configuration file generated: {output_file}")

def update_config_from_frontend_data(project_complete_details: Dict[str, Any], autotag_form_data: Dict[str, Any]):
    """
    Main function to update config from frontend data
    """
    try:
        # Extract and restructure project complete details
        project_data = extract_project_complete_details(project_complete_details)
        print(" Project complete details extracted and restructured")
        
        # Extract autotag form data
        autotag_data = extract_autotag_form_data(autotag_form_data)
        print(" Autotag form data extracted")
        
        # Generate the config file
        generate_config_file(project_data, autotag_data)
        
        return True
    except Exception as e:
        print(f"❌ Error updating config: {str(e)}")
        return False

# Example usage functions
def example_project_complete_details():
    """
    Example of project complete details from frontend
    """
    return {
        "goals": [
            {
                "goal_id": 6,
                "goal_name": "Maximize the percentage of visitors who complete desired actions",
                "kpi_categories": [
                    {
                        "kpi_category_id": 2,
                        "kpi_category_name": "Conversion",
                        "kpis": [
                            {
                                "kpi_id": 9,
                                "kpi_name": "Conversion Rate",
                                "metrics": [
                                    {
                                        "metric_id": 10,
                                        "metric_name": "Form Loaded",
                                        "events": [
                                            {
                                                "event_id": 1,
                                                "event_name": "event40",
                                                "event_details": None,
                                                "event_scope": "Global",
                                                "event_trigger_type": "Pageload"
                                            }
                                        ]
                                    }
                                ],
                                "dimensions": [
                                    {
                                        "dimension_id": 6,
                                        "dimension_name": "Form Name",
                                        "dimension_details": None,
                                        "evars": [
                                            {
                                                "evar_id": 1,
                                                "evar_name": "eVar41",
                                                "evar_details": None,
                                                "data_layer_path": ["form.name"]
                                            }
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ]
            }
        ],
        "project_title": "Test Implementation",
        "project_details": None,
        "project_domain": "www.testing15.com",
        "project_platform": "web"
    }

def example_autotag_form_data():
    """
    Example of autotag form data from frontend
    """
    return {
        "client_id": (os.getenv("ADOBE_CLIENT_ID") or os.getenv("ADOBE_API_KEY") or "").strip(),
        "client_secret": (os.getenv("ADOBE_CLIENT_SECRET") or "").strip(),
        "scope": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
        "organization_id": (os.getenv("ADOBE_IMS_ORG") or "").strip(),
        "company_id": (os.getenv("ADOBE_COMPANY_ID") or "").strip(),
        "property_name": "01|demo.xerago.com|web",
        "property_id": (os.getenv("ADOBE_PROPERTY_ID") or "PR123456789").strip(),
        "domain": "demo.xerago.com",
        "report_suite_dev": "rs-dev-123456",
        "report_suite_staging": "rs-staging-123456",
        "report_suite_prod": "rs-prod-123456",
        "project_id": 1,
        "project_name": "Test Project"
    }

if __name__ == "__main__":
    # Example usage
    print("🔄 Updating config from frontend data...")
    
    # Get example data
    project_data = example_project_complete_details()
    autotag_data = example_autotag_form_data()
    
    # Update config
    success = update_config_from_frontend_data(project_data, autotag_data)
    
    if success:
        print("🎉 Config file updated successfully!")
    else:
        print("💥 Failed to update config file") 