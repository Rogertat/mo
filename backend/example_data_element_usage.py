#!/usr/bin/env python3
"""
Adobe AEP Data Element API Usage Examples

This script demonstrates how to use the new data element endpoints
to replicate your cURL functionality and create multiple data elements.

Based on your cURL examples:
1. Data Layer Computed State (Form Name)
2. Page Info URL
3. Bulk creation of 6+ data elements
"""

import requests
import json
import os
from typing import List, Dict, Any

# Configuration
host = os.getenv('API_HOST', 'localhost')
port = os.getenv('API_PORT', '8000')
BASE_URL = "http://%s:%s/api/adobe" % (host, port)
PROPERTY_ID = "PR36f1d508309b43f685c1b71cea5a22eb"  # From your cURL
AUTOTAG_CONFIG_ID = 1  # Replace with your actual autotag config ID

# Adobe Credentials (for dynamic endpoints)
BEARER_TOKEN = "your_bearer_token_here"  # From your cURL
API_KEY = "b309de3e41ea42af964c14d39395aee5"  # From your cURL
IMS_ORG = "71A2F92C57DB73627F000101@AdobeOrg"  # From your cURL

# Extension IDs (you'll need to get these from your property)
ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID = "EX1315425b95924b0eb16b0869057391cf"  # From your cURL
CORE_EXTENSION_ID = "EX560ac156baea4ff083d03e2007eac3a1"  # From your cURL

class AdobeDataElementAPIClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.session = requests.Session()
    
    def get_data_element_templates(self) -> Dict[str, Any]:
        """Get all available data element templates"""
        response = self.session.get("%s/data-elements/templates" % self.base_url)
        response.raise_for_status()
        return response.json()
    
    def get_templates_by_category(self, category: str) -> Dict[str, Any]:
        """Get templates by category (datalayer, page_info, analytics)"""
        response = self.session.get("%s/data-elements/templates/category/%s" % (self.base_url, category))
        response.raise_for_status()
        return response.json()
    
    def create_single_data_element_autotag(
        self, 
        property_id: str, 
        data_element: Dict[str, Any], 
        autotag_config_id: int
    ) -> Dict[str, Any]:
        """Create a single data element using autotag configuration"""
        response = self.session.post(
            "%s/properties/%s/data-elements" % (self.base_url, property_id),
            params={"autotag_config_id": autotag_config_id},
            json=data_element
        )
        response.raise_for_status()
        return response.json()
    
    def create_single_data_element_dynamic(
        self, 
        property_id: str, 
        data_element: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a single data element using dynamic credentials"""
        response = self.session.post(
            "%s/properties/%s/data-elements/dynamic" % (self.base_url, property_id),
            json=data_element
        )
        response.raise_for_status()
        return response.json()
    
    def create_bulk_data_elements_autotag(
        self, 
        property_id: str, 
        data_elements: List[Dict[str, Any]], 
        autotag_config_id: int
    ) -> Dict[str, Any]:
        """Create multiple data elements using autotag configuration"""
        payload = {
            "data_elements": data_elements,
            "autotag_config_id": autotag_config_id
        }
        response = self.session.post(
            "%s/properties/%s/data-elements/batch" % (self.base_url, property_id),
            json=payload
        )
        response.raise_for_status()
        return response.json()
    
    def create_bulk_data_elements_dynamic(
        self, 
        property_id: str, 
        data_elements: List[Dict[str, Any]], 
        bearer_token: str, 
        api_key: str, 
        ims_org: str
    ) -> Dict[str, Any]:
        """Create multiple data elements using dynamic credentials"""
        payload = {
            "bearer_token": bearer_token,
            "api_key": api_key,
            "ims_org": ims_org,
            "data_elements": data_elements
        }
        response = self.session.post(
            "%s/properties/%s/data-elements/batch-dynamic" % (self.base_url, property_id),
            json=payload
        )
        response.raise_for_status()
        return response.json()
    
    def create_data_element_adobe_format(
        self, 
        property_id: str, 
        adobe_format_payload: Dict[str, Any], 
        autotag_config_id: int
    ) -> Dict[str, Any]:
        """Create data element using Adobe API format (matching your cURL)"""
        response = self.session.post(
            "%s/properties/%s/data-elements/adobe-format" % (self.base_url, property_id),
            params={"autotag_config_id": autotag_config_id},
            json=adobe_format_payload
        )
        response.raise_for_status()
        return response.json()
    
    def create_from_template(
        self, 
        property_id: str, 
        template_key: str, 
        extension_id: str, 
        autotag_config_id: int,
        custom_name: str = None,
        custom_settings: str = None
    ) -> Dict[str, Any]:
        """Create data element from predefined template"""
        params = {
            "extension_id": extension_id,
            "autotag_config_id": autotag_config_id
        }
        if custom_name:
            params["custom_name"] = custom_name
        if custom_settings:
            params["custom_settings"] = custom_settings
            
        response = self.session.post(
            "%s/properties/%s/data-elements/from-template/%s" % (self.base_url, property_id, template_key),
            params=params
        )
        response.raise_for_status()
        return response.json()

def example_1_explore_templates():
    """Example 1: Explore available data element templates"""
    print("=" * 60)
    print("EXAMPLE 1: Exploring Data Element Templates")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Get all templates
    templates = client.get_data_element_templates()
    print("📋 Available Templates: %s" % templates['total_count'])
    print("📁 Categories: %s" % list(templates['categories'].keys()))
    print("🔧 Extension Types: %s" % templates['extension_types'])
    
    # Get datalayer templates
    datalayer_templates = client.get_templates_by_category("datalayer")
    print("\n🔍 Data Layer Templates: %s" % datalayer_templates['count'])
    for key, template in datalayer_templates['templates'].items():
        print("  - %s: %s" % (key, template['name']))
    
    # Get page_info templates
    page_info_templates = client.get_templates_by_category("page_info")
    print("\n📄 Page Info Templates: %s" % page_info_templates['count'])
    for key, template in page_info_templates['templates'].items():
        print("  - %s: %s" % (key, template['name']))

def example_2_single_data_element_autotag():
    """Example 2: Create single data element using autotag configuration"""
    print("\n" + "=" * 60)
    print("EXAMPLE 2: Create Single Data Element (Autotag)")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Data element matching your first cURL example
    data_element = {
        "name": "Form Name 1",
        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
        "settings": '{"path":"form.name"}',
        "extension_id": ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
        "enabled": True,
        "clean_text": False,
        "force_lowercase": False
    }
    
    try:
        result = client.create_single_data_element_autotag(
            PROPERTY_ID, 
            data_element, 
            AUTOTAG_CONFIG_ID
        )
        print(f"✅ Data Element Created: {result['data_element_id']}")
        print(f"📝 Name: {result['data_element_name']}")
        print(f"🔗 Extension ID: {result['extension_id']}")
    except Exception as e:
        print(f"❌ Error: {e}")

def example_3_single_data_element_dynamic():
    """Example 3: Create single data element using dynamic credentials"""
    print("\n" + "=" * 60)
    print("EXAMPLE 3: Create Single Data Element (Dynamic)")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Data element matching your second cURL example
    data_element = {
        "bearer_token": BEARER_TOKEN,
        "api_key": API_KEY,
        "ims_org": IMS_ORG,
        "name": "0001|Global|Xelera|Page Info-URL",
        "delegate_descriptor_id": "core::dataElements::page-info",
        "settings": '{"attribute":"url"}',
        "extension_id": CORE_EXTENSION_ID,
        "enabled": True,
        "clean_text": False,
        "force_lowercase": False
    }
    
    try:
        result = client.create_single_data_element_dynamic(PROPERTY_ID, data_element)
        print(f"✅ Data Element Created: {result['data_element_id']}")
        print(f"📝 Name: {result['data_element_name']}")
        print(f"🔗 Extension ID: {result['extension_id']}")
    except Exception as e:
        print(f"❌ Error: {e}")

def example_4_adobe_format():
    """Example 4: Create data element using exact Adobe API format"""
    print("\n" + "=" * 60)
    print("EXAMPLE 4: Create Data Element (Adobe Format)")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Exact format from your cURL
    adobe_format_payload = {
        "data": {
            "attributes": {
                "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
                "name": "Form Name 1",
                "settings": '{"path":"form.name"}',
                "enabled": True,
                "clean_text": False,
                "force_lowercase": False
            },
            "relationships": {
                "extension": {
                    "data": {
                        "id": ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
                        "type": "extensions"
                    }
                }
            },
            "type": "data_elements"
        }
    }
    
    try:
        result = client.create_data_element_adobe_format(
            PROPERTY_ID, 
            adobe_format_payload, 
            AUTOTAG_CONFIG_ID
        )
        print(f"✅ Data Element Created: {result['data_element_id']}")
        print(f"📝 Name: {result['data_element_name']}")
        print(f"🔗 Extension ID: {result['extension_id']}")
    except Exception as e:
        print(f"❌ Error: {e}")

def example_5_bulk_creation():
    """Example 5: Create 6+ data elements in bulk (solving your repetition issue)"""
    print("\n" + "=" * 60)
    print("EXAMPLE 5: Bulk Data Element Creation (6+ Elements)")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Create 6 different data elements in one request
    data_elements = [
        {
            "name": "Form Name 1",
            "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            "settings": '{"path":"form.name"}',
            "extension_id": ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
            "enabled": True
        },
        {
            "name": "Form Name 2",
            "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            "settings": '{"path":"form.name2"}',
            "extension_id": ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
            "enabled": True
        },
        {
            "name": "Form Name 3",
            "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
            "settings": '{"path":"form.name3"}',
            "extension_id": ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
            "enabled": True
        },
        {
            "name": "Page URL",
            "delegate_descriptor_id": "core::dataElements::page-info",
            "settings": '{"attribute":"url"}',
            "extension_id": CORE_EXTENSION_ID,
            "enabled": True
        },
        {
            "name": "Page Title",
            "delegate_descriptor_id": "core::dataElements::page-info",
            "settings": '{"attribute":"title"}',
            "extension_id": CORE_EXTENSION_ID,
            "enabled": True
        },
        {
            "name": "Page Hostname",
            "delegate_descriptor_id": "core::dataElements::page-info",
            "settings": '{"attribute":"hostname"}',
            "extension_id": CORE_EXTENSION_ID,
            "enabled": True
        }
    ]
    
    try:
        result = client.create_bulk_data_elements_autotag(
            PROPERTY_ID, 
            data_elements, 
            AUTOTAG_CONFIG_ID
        )
        print(f"📊 Bulk Creation Results:")
        print(f"   - Total Requested: {result['total_requested']}")
        print(f"   - Successful: {result['successful']}")
        print(f"   - Failed: {result['failed']}")
        print(f"   - Success Rate: {(result['successful']/result['total_requested']*100):.1f}%")
        
        print(f"\n✅ Successfully Created:")
        for r in result['results']:
            if r['success']:
                print(f"   - {r['data_element_name']} ({r['data_element_id']})")
        
        if result['failed'] > 0:
            print(f"\n❌ Failed:")
            for r in result['results']:
                if not r['success']:
                    print(f"   - {r['data_element_name']}: {r['error_message']}")
                    
    except Exception as e:
        print(f"❌ Error: {e}")

def example_6_template_based_creation():
    """Example 6: Create data elements from templates"""
    print("\n" + "=" * 60)
    print("EXAMPLE 6: Template-Based Creation")
    print("=" * 60)
    
    client = AdobeDataElementAPIClient(BASE_URL)
    
    # Create from datalayer template
    try:
        result1 = client.create_from_template(
            PROPERTY_ID,
            "datalayer_form_name",
            ADOBE_CLIENT_DATA_LAYER_EXTENSION_ID,
            AUTOTAG_CONFIG_ID,
            custom_name="Custom Form Name from Template",
            custom_settings='{"path":"custom.form.name"}'
        )
        print(f"✅ Template Data Element 1: {result1['data_element_id']}")
    except Exception as e:
        print(f"❌ Error creating from template 1: {e}")
    
    # Create from page info template
    try:
        result2 = client.create_from_template(
            PROPERTY_ID,
            "page_info_url",
            CORE_EXTENSION_ID,
            AUTOTAG_CONFIG_ID,
            custom_name="Custom Page URL from Template"
        )
        print(f"✅ Template Data Element 2: {result2['data_element_id']}")
    except Exception as e:
        print(f"❌ Error creating from template 2: {e}")

def main():
    """Run all examples"""
    print("🚀 Adobe AEP Data Element API Examples")
    print("=" * 60)
    print("This script demonstrates the new data element endpoints")
    print("that solve your cURL repetition issue and provide bulk operations.")
    print()
    
    # Update these variables with your actual values
    print("⚠️  UPDATE CONFIGURATION:")
    print(f"   - BEARER_TOKEN: {'✅ Set' if BEARER_TOKEN != 'your_bearer_token_here' else '❌ Not Set'}")
    print(f"   - API_KEY: {API_KEY}")
    print(f"   - IMS_ORG: {IMS_ORG}")
    print(f"   - PROPERTY_ID: {PROPERTY_ID}")
    print(f"   - AUTOTAG_CONFIG_ID: {AUTOTAG_CONFIG_ID}")
    print()
    
    # Run examples
    try:
        example_1_explore_templates()
        # example_2_single_data_element_autotag()
        # example_3_single_data_element_dynamic()
        # example_4_adobe_format()
        # example_5_bulk_creation()
        # example_6_template_based_creation()
        
        print("\n" + "=" * 60)
        print("🎉 Examples completed!")
        print("💡 Uncomment the example functions you want to test.")
        print("🔧 Update the configuration values at the top of the script.")
        print("📚 Check the API documentation at /api/adobe/health")
        
    except Exception as e:
        print(f"❌ Error running examples: {e}")

if __name__ == "__main__":
    main() 