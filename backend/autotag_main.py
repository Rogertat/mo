#!/usr/bin/env python3
"""
Adobe Launch Autotag Implementation Service
Complete FastAPI service for automated Adobe Launch property setup
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, List, Optional, Any
import asyncio
import httpx
import json
from datetime import datetime
import logging
from enum import Enum
import uuid
import os
from urllib.parse import quote

from sqlmodel import Session
from models import AutotagConfigureDB

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Adobe Launch Autotag Implementation Service", 
    version="1.0.0",
    description="Automated Adobe Launch property setup with XDR configuration support"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===========================
# MODELS AND ENUMS
# ===========================

class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"

class AdobeCredentials(BaseModel):
    client_secret: str
    api_key: str
    ims_org: str
    technical_account_id: str
    ims: str = "ims-na1.adobelogin.com"
    scopes: str = "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles"
    company_id: str = "COb1810b6d6b6e44b396ec27f59817a292"

class ImplementationStep(BaseModel):
    id: str
    name: str
    description: str
    status: StepStatus = StepStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class ImplementationRequest(BaseModel):
    xdr_config: Dict[str, Any]
    credentials: AdobeCredentials

class ImplementationProgress(BaseModel):
    implementation_id: str
    status: StepStatus
    current_step: int
    total_steps: int
    steps: List[ImplementationStep]
    started_at: datetime
    completed_at: Optional[datetime] = None
    results: Dict[str, Any] = {}

# The in-memory storage will be removed as it's the source of the multi-worker issue.
# implementations: Dict[str, ImplementationProgress] = {}

# ===========================
# AUTOTAG SERVICE CLASS
# ===========================

class AutotagService:
    def __init__(self):
        self.base_url = "https://reactor.adobe.io"
        self.ims_url = "https://ims-na1.adobelogin.com"
    
    def _get_config_data(self, xdr_config: Dict[str, Any]) -> Dict[str, Any]:
        """Helper method to extract config data from nested structure"""
        if not xdr_config:
            logger.warning("Empty XDR config provided")
            return {}
        
        logger.info(f"XDR config keys: {list(xdr_config.keys()) if xdr_config else 'None'}")
        
        # Check if config has a nested structure with 'details'
        if 'details' in xdr_config and xdr_config['details'] is not None:
            logger.info("Found nested structure with 'details' key")
            details_data = xdr_config['details']
            logger.info(f"Details keys: {list(details_data.keys()) if details_data else 'None'}")
            
            # If details has goals, use it
            if 'goals' in details_data and details_data['goals']:
                logger.info(f"Found {len(details_data['goals'])} goals in details")
                return details_data
            else:
                logger.info("No goals found in details, checking root level")
        
        # Check if config has goals directly at root level
        if 'goals' in xdr_config and xdr_config['goals']:
            logger.info(f"Found {len(xdr_config['goals'])} goals at root level")
            return xdr_config
        
        # If neither structure is found, return the original config
        logger.warning("No standard structure found, returning original config")
        return xdr_config
        
    def generate_property_name(self, xdr_config: Dict[str, Any]) -> str:
        """Generate property name using naming convention: 01|domain|platform"""
        if not xdr_config:
            logger.warning("Empty XDR config provided, using default values")
            return "01|unknown.com|web"
            
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found, using default values")
            return "01|unknown.com|web"
            
        domain = config_data.get("project_domain", "unknown.com")
        if domain:
            domain = domain.replace("www.", "")
        else:
            domain = "unknown.com"
            
        platform = config_data.get("project_platform", "web")
        if not platform:
            platform = "web"
            
        property_name = f"01|{domain}|{platform}"
        logger.info(f"Generated property name: {property_name}")
        return property_name
    
    def generate_data_element_name(self, dimension_name: str, evar_scope: str, counter: int) -> str:
        """Generate data element name: auto-increment|event_scope|dimension_name"""
        auto_increment = str(counter).zfill(2)
        # Clean dimension name (remove spaces)
        clean_dimension = dimension_name.replace(" ", "")
        return f"{auto_increment}|{evar_scope}|{clean_dimension}"
    
    def generate_rule_name(self, event_scope: str, trigger_type: str, event_name: str, counter: int) -> str:
        """Generate rule name: auto-increment|event_scope|event_trigger_type|static_value|event_name"""
        auto_increment = str(counter).zfill(2)
        static_value = "Adobe Analytics"
        return f"{auto_increment}|{event_scope}|{trigger_type}|{static_value}|{event_name}"
    
    def extract_data_elements(self, xdr_config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract data elements from XDR configuration for Adobe Analytics integration"""
        elements = []
        counter = 1
        
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found for data elements extraction")
            return elements
        
        logger.info(f"Config data keys: {list(config_data.keys()) if config_data else 'None'}")
        goals = config_data.get('goals', [])
        logger.info(f"Found {len(goals)} goals in config")
        
        for goal_idx, goal in enumerate(goals):
            logger.info(f"Processing goal {goal_idx + 1}: {goal.get('goal_name', 'Unnamed')}")
            kpi_categories = goal.get('kpi_categories', [])
            logger.info(f"  Found {len(kpi_categories)} KPI categories in goal {goal_idx + 1}")
            
            for category_idx, kpi_category in enumerate(kpi_categories):
                logger.info(f"  Processing KPI category {category_idx + 1}")
                kpis = kpi_category.get('kpis', [])
                logger.info(f"    Found {len(kpis)} KPIs in category {category_idx + 1}")
                
                for kpi_idx, kpi in enumerate(kpis):
                    logger.info(f"    Processing KPI {kpi_idx + 1}: {kpi.get('kpi_name', 'Unnamed')}")
                    dimensions = kpi.get('dimensions', [])
                    logger.info(f"      Found {len(dimensions)} dimensions in KPI {kpi_idx + 1}")
                    
                    for dimension_idx, dimension in enumerate(dimensions):
                        dimension_name = dimension.get('dimension_name')
                        logger.info(f"      Processing dimension {dimension_idx + 1}: {dimension_name}")
                        evars = dimension.get('evars', [])
                        logger.info(f"        Found {len(evars)} eVars in dimension {dimension_idx + 1}")
                        
                        for evar_idx, evar in enumerate(evars):
                            logger.info(f"        Processing eVar {evar_idx + 1}: {evar.get('evar_name', 'Unnamed')}")
                            
                            # Extract evar scope from events if available, default to Global
                            evar_scope = "Global"
                            
                            # Check if there are metrics with events to get scope
                            metrics = kpi.get('metrics', [])
                            logger.info(f"        Found {len(metrics)} metrics in KPI {kpi_idx + 1}")
                            
                            for metric in metrics:
                                events = metric.get('events', [])
                                logger.info(f"          Found {len(events)} events in metric {metric.get('metric_name', 'Unnamed')}")
                                
                                for event in events:
                                    if event.get('event_scope'):
                                        evar_scope = event.get('event_scope')
                                        logger.info(f"          Using event scope: {evar_scope}")
                                        break
                                if evar_scope != "Global":
                                    break
                            
                            data_layer_paths = evar.get('data_layer_path', ["form.name"])
                            logger.info(f"        Data layer paths: {data_layer_paths}")
                            
                            for path in data_layer_paths:
                                element_name = self.generate_data_element_name(dimension_name, evar_scope, counter)
                                
                                # Create simplified data element name for referencing (without prefix/scope)
                                simple_name = dimension_name.replace(" ", "")
                                
                                elements.append({
                                    "name": element_name,
                                    "simple_name": simple_name,  # For eVar referencing
                                    "original_dimension_name": dimension_name,
                                    "path": path,
                                    "evar_name": evar.get('evar_name'),
                                    "evar_scope": evar_scope,
                                    "settings": json.dumps({"path": path})
                                })
                                counter += 1
                                logger.info(f"        Created data element: {element_name}")
        
        logger.info(f"Extracted {len(elements)} data elements from XDR config")
        return elements
    
    def extract_rules(self, xdr_config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract rules from XDR configuration with improved mapping"""
        rules = []
        counter = 1
        
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found for rules extraction")
            return rules
        
        logger.info(f"Config data keys for rules: {list(config_data.keys()) if config_data else 'None'}")
        goals = config_data.get('goals', [])
        logger.info(f"Found {len(goals)} goals for rules extraction")
        
        for goal_idx, goal in enumerate(goals):
            logger.info(f"Processing goal {goal_idx + 1} for rules: {goal.get('goal_name', 'Unnamed')}")
            kpi_categories = goal.get('kpi_categories', [])
            logger.info(f"  Found {len(kpi_categories)} KPI categories in goal {goal_idx + 1}")
            
            for category_idx, kpi_category in enumerate(kpi_categories):
                logger.info(f"  Processing KPI category {category_idx + 1} for rules")
                kpis = kpi_category.get('kpis', [])
                logger.info(f"    Found {len(kpis)} KPIs in category {category_idx + 1}")
                
                for kpi_idx, kpi in enumerate(kpis):
                    logger.info(f"    Processing KPI {kpi_idx + 1} for rules: {kpi.get('kpi_name', 'Unnamed')}")
                    metrics = kpi.get('metrics', [])
                    logger.info(f"      Found {len(metrics)} metrics in KPI {kpi_idx + 1}")
                    
                    for metric_idx, metric in enumerate(metrics):
                        metric_name = metric.get('metric_name', 'Unnamed')
                        logger.info(f"      Processing metric {metric_idx + 1}: {metric_name}")
                        events = metric.get('events', [])
                        logger.info(f"        Found {len(events)} events in metric {metric_idx + 1}")
                        
                        for event_idx, event in enumerate(events):
                            logger.info(f"        Processing event {event_idx + 1}: {event.get('event_name', 'Unnamed')}")
                            event_scope = event.get('event_scope', 'Global')
                            trigger_type = event.get('event_trigger_type', 'Pageload')
                            event_name = event.get('event_name', 'event1')
                            
                            logger.info(f"          Event scope: {event_scope}, trigger type: {trigger_type}, event name: {event_name}")
                            
                            rule_name = self.generate_rule_name(event_scope, trigger_type, metric_name, counter)
                            
                            # Create event key based on metric name for data layer events
                            if trigger_type.lower() == 'pageload':
                                event_key = event_name  # Use event_name for page load rules
                            else:
                                event_key = metric_name.replace(" ", "")  # e.g., "FormStarted"
                            
                            # Determine rule type and settings based on trigger type
                            if trigger_type.lower() == 'pageload':
                                rule_type = 'page_load'
                                beacon_type = 'page'
                                link_settings = {}
                            else:
                                rule_type = 'non_page_load'
                                beacon_type = 'link'
                                link_settings = {
                                    "linkName": metric_name,
                                    "linkType": "o"
                                }
                            
                            # Get associated dimensions and eVars for this metric/event
                            associated_evars = []
                            dimensions = kpi.get('dimensions', [])
                            logger.info(f"          Found {len(dimensions)} dimensions for associated eVars")
                            
                            for dimension in dimensions:
                                evars = dimension.get('evars', [])
                                logger.info(f"            Found {len(evars)} eVars in dimension {dimension.get('dimension_name', 'Unnamed')}")
                                
                                for evar in evars:
                                    associated_evars.append({
                                        "name": evar.get('evar_name', 'eVar1'),
                                        "dimension_name": dimension.get('dimension_name', ''),
                                        "data_layer_path": evar.get('data_layer_path', [])
                                    })
                            
                            rules.append({
                                "name": rule_name,
                                "event_scope": event_scope,
                                "trigger_type": trigger_type.lower(),
                                "metric_name": metric_name,
                                "event_name": event_name,
                                "event_key": event_key,
                                "rule_type": rule_type,
                                "beacon_type": beacon_type,
                                "link_settings": link_settings,
                                "associated_evars": associated_evars,
                                "event_details": event.get('event_details'),
                                "metric_id": metric.get('metric_id'),
                                "event_id": event.get('event_id')
                            })
                            counter += 1
                            logger.info(f"          Created rule: {rule_name}")
        
        logger.info(f"Extracted {len(rules)} rules from XDR config")
        return rules

    async def authenticate(self, credentials: AdobeCredentials) -> str:
        """Authenticate with Adobe IMS and get access token"""
        auth_url = f"https://{credentials.ims}/ims/token/v2"
        
        data = {
            "grant_type": "client_credentials",
            "client_id": credentials.api_key,
            "client_secret": credentials.client_secret,
            "scope": credentials.scopes
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(auth_url, data=data)
            
            if response.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Authentication failed: {response.text}")
            
            result = response.json()
            return result.get("access_token")
    
    async def create_property(self, access_token: str, credentials: AdobeCredentials, 
                            property_name: str, domain: str) -> Dict[str, Any]:
        """Create Adobe Launch property"""
        url = f"{self.base_url}/companies/{credentials.company_id}/properties"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [domain],
                    "platform": "web"
                },
                "type": "properties"
            }
        }
        
        # Log the request details for debugging
        logger.info(f"Creating property: {property_name} for domain: {domain}")
        logger.info(f"Company ID: {credentials.company_id}")
        logger.info(f"IMS Org: {credentials.ims_org}")
        logger.info(f"API Key: {credentials.api_key[:10]}...")
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                
                logger.info(f"Property creation response status: {response.status_code}")
                
                if response.status_code not in [200, 201]:
                    error_detail = response.text
                    logger.error(f"Property creation failed with status {response.status_code}: {error_detail}")
                    
                    # Provide more specific error messages
                    if response.status_code == 401:
                        raise HTTPException(status_code=401, detail="Authentication failed. Please check your credentials.")
                    elif response.status_code == 403:
                        raise HTTPException(status_code=403, detail="Access denied. Please check your permissions.")
                    elif response.status_code == 404:
                        raise HTTPException(status_code=404, detail=f"Company ID '{credentials.company_id}' not found.")
                    elif response.status_code == 409:
                        raise HTTPException(status_code=409, detail=f"Property '{property_name}' already exists.")
                    else:
                        raise HTTPException(status_code=400, detail=f"Property creation failed: {error_detail}")
                
                result = response.json()
                logger.info(f"✅ Property created successfully: {result.get('data', {}).get('id', 'unknown')}")
                return result
                
            except httpx.TimeoutException:
                logger.error("Property creation request timed out")
                raise HTTPException(status_code=408, detail="Property creation request timed out")
            except httpx.RequestError as e:
                logger.error(f"Network error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Network error: {str(e)}")
            except Exception as e:
                logger.error(f"Unexpected error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")
    
    async def create_extensions(self, access_token: str, credentials: AdobeCredentials, 
                              property_id: str) -> List[Dict[str, Any]]:
        """Create required extensions"""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        extensions_config = [
            {
                "name": "adobe-analytics",
                "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
                "extension_package_id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
                "settings": json.dumps({
                    "libraryCode": {
                        "type": "managed",
                        "company": "xerago1",
                        "accounts": {
                            "production": ["ageo1xxsincid7329"],
                            "development": ["ageo1xxsincid7329"],
                            "staging": ["ageo1xxsincid7329"]
                        },
                        "useActivityMap": True,
                        "scopeTrackerGlobally": False
                    },
                    "trackerProperties": {
                        "currencyCode": "USD",
                        "trackInlineStats": True,
                        "trackDownloadLinks": True,
                        "trackExternalLinks": True,
                        "linkDownloadFileTypes": ["doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"]
                    },
                    "orgId": credentials.ims_org
                })
            },
            {
                "name": "common-analytics-plugins",
                "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config",
                "extension_package_id": "EP88bc9a95368c457498f7139d263446ba",
                "settings": json.dumps({
                    "ns": {"id": "ns", "obj": "window", "display": True, "version": "1.0", "depricated": True},
                    "pt": {"id": "pt", "obj": "tracker", "display": True, "version": "3.0", "depricated": False},
                    "apl": {"id": "apl", "obj": "tracker", "display": True, "version": "4.0", "depricated": False},
                    "rfl": {"id": "rfl", "obj": "tracker", "display": True, "version": "2.1", "depricated": False},
                    "p_fo": {"id": "fpo", "obj": "tracker", "display": True, "version": "3.0", "depricated": False},
                    "inList": {"id": "il", "obj": "tracker", "display": True, "version": "3.0", "depricated": False}
                })
            },
            {
                "name": "client-data-layer",
                "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                "extension_package_id": "EP6e4c031a8b7640d7ac3fab013fa28b17",
                "settings": json.dumps({
                    "dataLayerName": "adobeDataLayer",
                    "injectLibrary": True
                })
            }
        ]
        
        created_extensions = []
        
        for ext_config in extensions_config:
            payload = {
                "data": {
                    "type": "extensions",
                    "attributes": {
                        "delegate_descriptor_id": ext_config["delegate_descriptor_id"],
                        "revision": False,
                        "settings": ext_config["settings"]
                    },
                    "relationships": {
                        "extension_package": {
                            "data": {
                                "id": ext_config["extension_package_id"],
                                "type": "extension_packages"
                            }
                        }
                    }
                }
            }
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                
                if response.status_code not in [200, 201]:
                    logger.warning(f"Extension creation failed for {ext_config['name']}: {response.text}")
                    continue
                
                created_extensions.append(response.json())
        
        return created_extensions
    
    async def get_core_extension(self, access_token: str, credentials: AdobeCredentials, 
                                property_id: str) -> Dict[str, Any]:
        """Get core extension ID (usually pre-installed)"""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
            
            if response.status_code == 200:
                extensions_data = response.json()
                for extension in extensions_data.get("data", []):
                    if extension.get("attributes", {}).get("name") == "core":
                        return extension  # Return full extension object
                
                # If core extension not found, create it
                return await self.create_core_extension(access_token, credentials, property_id)
            
            return {}
    
    async def create_core_extension(self, access_token: str, credentials: AdobeCredentials,
                                   property_id: str) -> Dict[str, Any]:
        """Create core extension if not exists"""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        payload = {
            "data": {
                "type": "extensions",
                "attributes": {
                    "delegate_descriptor_id": "core::extensionConfiguration::config",
                    "revision": False,
                    "settings": json.dumps({})
                },
                "relationships": {
                    "extension_package": {
                        "data": {
                            "id": "EP75db2452065b44e2b8c73d8f0b2abfc6",  # Core extension package ID
                            "type": "extension_packages"
                        }
                    }
                }
            }
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            
            if response.status_code in [200, 201]:
                return response.json().get("data", {})  # Return full data object
            
            return {}
    
    async def create_data_elements(self, access_token: str, credentials: AdobeCredentials,
                                 property_id: str, client_data_id: str, 
                                 data_elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Create data elements"""
        url = f"{self.base_url}/properties/{property_id}/data_elements"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        created_elements = []
        
        for element in data_elements:
            payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
                        "name": element["name"],
                        "settings": element["settings"]
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": client_data_id,
                                "type": "extensions"
                            }
                        }
                    },
                    "type": "data_elements"
                }
            }
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                
                if response.status_code not in [200, 201]:
                    logger.warning(f"Data element creation failed for {element['name']}: {response.text}")
                    continue
                
                created_elements.append(response.json())
        
        return created_elements
    
    async def create_rules(self, access_token: str, credentials: AdobeCredentials,
                         property_id: str, extension_ids: Dict[str, str],
                         rules: List[Dict[str, Any]], domain: str) -> List[Dict[str, Any]]:
        """Create rules with components including global Page View rule"""
        
        # Add a check to ensure the required client-data-layer extension is present
        # Adobe may return different names for the client data layer extension
        client_data_layer_names = ['client-data-layer', 'Adobe Client Data Layer', 'Client Data Layer', 'gcoe-adobe-client-data-layer']
        client_data_layer_key = None
        
        for possible_name in client_data_layer_names:
            if possible_name in extension_ids:
                client_data_layer_key = possible_name
                break
        
        if not client_data_layer_key:
            available_extensions = list(extension_ids.keys())
            logger.error(f"Create Rules failed: No client-data-layer extension found in extension_ids.")
            logger.error(f"Available extension names: {available_extensions}")
            logger.error(f"Checked for these possible names: {client_data_layer_names}")
            raise ValueError(f"Cannot create rules without the 'client-data-layer' extension. Available extensions: {available_extensions}")

        client_data_id = extension_ids[client_data_layer_key]
        logger.info(f"✅ Found client data layer extension with name: '{client_data_layer_key}' and ID: {client_data_id}")
        
        rule_url = f"{self.base_url}/properties/{property_id}/rules"
        component_url = f"{self.base_url}/properties/{property_id}/rule_components"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        created_rules = []
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            # First, create the global Page View rule
            global_rule = await self.create_global_page_view_rule(client, rule_url, component_url, headers, extension_ids, client_data_layer_key, "Global Page Load")
            if global_rule:
                created_rules.append(global_rule)
            
            # Then create XDR-based rules
            for rule in rules:
                # Create rule
                rule_payload = {
                    "data": {
                        "attributes": {
                            "name": rule["name"],
                            "enabled": True
                        },
                        "type": "rules"
                    }
                }
                
                rule_response = await client.post(rule_url, json=rule_payload, headers=headers)
                
                if rule_response.status_code not in [200, 201]:
                    logger.warning(f"Rule creation failed for {rule['name']}: {rule_response.text}")
                    continue
                
                rule_data = rule_response.json()
                rule_id = rule_data["data"]["id"]
                
                # Create rule components (event, conditions, actions) with domain
                await self.create_rule_components(client, component_url, headers, rule, rule_id, extension_ids, domain, client_data_layer_key)
                
                created_rules.append(rule_data)
        
        return created_rules
    
    async def create_rule_components(self, client: httpx.AsyncClient, url: str, headers: Dict[str, str],
                                   rule: Dict[str, Any], rule_id: str, extension_ids: Dict[str, str],
                                   domain: str = "demo.xerago.com", client_data_layer_key: str = "client-data-layer"):
        """Create rule components (events, conditions, actions) with proper order"""
        
        # Create event component based on trigger type
        if rule["trigger_type"] == "pageload":
            # For page load rules, use data layer push event with specific eventKey
            event_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                        "name": rule["event_name"], # Use dynamic event_name for page load rules name
                        "settings": json.dumps({
                            "scope": "all",
                            "method": "specificEvent",
                            "eventKey": rule["event_name"] # Use dynamic event_name for page load rules
                        })
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids[client_data_layer_key],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
        else:
            # For non-page load rules, use data layer push event
            event_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                        "name": rule["event_name"], # Use dynamic event_name for non-page load rules name
                        "settings": json.dumps({
                            "scope": "all",
                            "method": "specificEvent",
                            "eventKey": rule["event_key"]
                        })
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids[client_data_layer_key],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
        
        # Create event component
        event_response = await client.post(url, json=event_payload, headers=headers)
        if event_response.status_code not in [200, 201]:
            logger.error(f"Failed to create event component for rule {rule['name']}: {event_response.text}")
            return
        
        # Add domain condition for page load rules (based on Postman collection)
        if rule["trigger_type"] == "pageload":
            condition_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "core::conditions::domain",
                        "name": "domain",
                        "settings": json.dumps({
                            "domains": [domain]  # Use the actual domain from config
                        })
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["core"],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
            # Create condition component
            condition_response = await client.post(url, json=condition_payload, headers=headers)
            if condition_response.status_code not in [200, 201]:
                logger.error(f"Failed to create domain condition for rule {rule['name']}: {condition_response.text}")
                return

        # Create set variables action with proper eVars mapping
        evar_settings = {}
        
        # Map associated eVars for this rule
        if rule.get("associated_evars"):
            evars_list = []
            
            for evar_info in rule["associated_evars"]:
                # Create data element reference for eVar using the simple dimension name
                # Assuming data_layer_path is available and is a list of strings
                dl_path = evar_info["data_layer_path"][0] if evar_info.get("data_layer_path") and isinstance(evar_info["data_layer_path"], list) else ""
                
                # Use %{data_element_name}% format for value
                # Assuming evar_info["dimension_name"] is the data element name without prefix/scope
                # The data element name from extract_data_elements is something like "01|Global|FormName"
                # Need to use the "simple_name" if available, or generate it consistently.
                # In extract_data_elements, I added "simple_name" for this purpose.
                
                # Find the corresponding data element's actual name to reference it correctly
                # This assumes data elements are already created and their names are consistent.
                
                # For now, let's use the simple_name as the Postman collection uses something like %Form Name%
                # The format is %{Data Element Name}% in Adobe Launch
                # The data element will be created with the generated name like "01|Global|FormName"
                # So we need to map back to the simplified name here for the reference in rule.
                
                # Re-evaluating based on Postman: "value":\"%Form Loadings%\"
                # This suggests the value is a direct reference to a data element by its name.
                # In `extract_data_elements`, I have `simple_name` for this.
                
                # Check if `simple_name` exists in `evar_info`. If not, try to derive from `dimension_name`
                data_element_reference_name = evar_info.get("simple_name", evar_info.get("dimension_name", "").replace(" ", ""))
                
                if data_element_reference_name:
                    evars_list.append({
                        "name": evar_info["name"], # e.g., "eVar1"  -- FIX: Changed from evar_info["evar_name"]
                        "type": "value",
                        "value": f"%{data_element_reference_name}%" # e.g., "%FormName%"
                    })
            
            if evars_list:
                evar_settings["eVars"] = evars_list
        
        # Add events - use the specific event from the rule
        if rule.get("event_name"):
            evar_settings["events"] = [{"name": rule["event_name"]}]
        
        # Add page name for page load rules
        if rule["trigger_type"] == "pageload":
            evar_settings["pageName"] = f"{rule['metric_name']} Page"
        
        # Action payload for set variables action
        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::set-variables", # Changed from track
                    "name": f"Set Variables for {rule['name']}", # More descriptive name
                    "order": 0,
                    "settings": json.dumps({
                        "trackerProperties": evar_settings
                    })
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [{"id": rule_id, "type": "rules"}]
                    }
                },
                "type": "rule_components"
            }
        }
        
        set_vars_response = await client.post(url, json=set_vars_payload, headers=headers)
        if set_vars_response.status_code not in [200, 201]:
            logger.error(f"Failed to create set variables action for rule {rule['name']}: {set_vars_response.text}")
        
        # For page load rules: Create append to list action (order 1)
        if rule["trigger_type"] == "pageload":
            append_list_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "common-analytics-plugins::actions::initialize-apl",
                        "name": "appendtolist",
                        "order": 1,
                        "settings": json.dumps({})
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["common-analytics-plugins"],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
            
            append_response = await client.post(url, json=append_list_payload, headers=headers)
            if append_response.status_code not in [200, 201]:
                logger.error(f"Failed to create append to list action for rule {rule['name']}: {append_response.text}")
        
        # For non-page load rules: Create send beacon and clear variables actions
        if rule["trigger_type"] != "pageload":
            # Create send beacon action (order 1 for non-page load)
            beacon_settings = {"type": rule["beacon_type"]}
            beacon_settings.update(rule.get("link_settings", {}))
            
            beacon_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "adobe-analytics::actions::send-beacon",
                        "name": "send-beacon",
                        "order": 1,
                        "settings": json.dumps(beacon_settings)
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["adobe-analytics"],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
            
            beacon_response = await client.post(url, json=beacon_payload, headers=headers)
            if beacon_response.status_code not in [200, 201]:
                logger.error(f"Failed to create send beacon action for rule {rule['name']}: {beacon_response.text}")
            
            # Create clear variables action (order 2 for non-page load)
            clear_vars_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "adobe-analytics::actions::clear-variables",
                        "name": "clear-variables",
                        "order": 2,
                        "settings": json.dumps({})
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["adobe-analytics"],
                                "type": "extensions"
                            }
                        },
                        "rules": {
                            "data": [{"id": rule_id, "type": "rules"}]
                        }
                    },
                    "type": "rule_components"
                }
            }
            
            clear_response = await client.post(url, json=clear_vars_payload, headers=headers)
            if clear_response.status_code not in [200, 201]:
                logger.error(f"Failed to create clear variables action for rule {rule['name']}: {clear_response.text}")
        
        logger.info(f"Successfully created all components for rule: {rule['name']}")
    
    async def create_global_page_view_rule(self, client: httpx.AsyncClient, rule_url: str, 
                                         component_url: str, headers: Dict[str, str], 
                                         extension_ids: Dict[str, str], client_data_layer_key: str,
                                         global_page_event_name: str = "Global Page Load") -> Dict[str, Any]:
        """Create global Page View Rule Using API based on Postman collection"""
        logger.info("Creating global Page View Rule Using API")
        
        # Create the global rule
        global_rule_payload = {
            "data": {
                "attributes": {
                    "name": "Page View Rule Using API",
                    "enabled": True
                },
                "type": "rules"
            }
        }
        
        rule_response = await client.post(rule_url, json=global_rule_payload, headers=headers)
        
        if rule_response.status_code not in [200, 201]:
            logger.error(f"Global rule creation failed: {rule_response.text}")
            return None
        
        rule_data = rule_response.json()
        global_rule_id = rule_data["data"]["id"]
        logger.info(f"Global rule created with ID: {global_rule_id}")
        
        # Create rule components for global rule
        
        # 1. Create Event Component - Data Layer Push
        event_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                    "name": global_page_event_name, # Use dynamic event name
                    "settings": json.dumps({
                        "scope": "all",
                        "method": "specificEvent",
                        "eventKey": global_page_event_name # Use dynamic event key
                    })
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids[client_data_layer_key],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        event_response = await client.post(component_url, json=event_payload, headers=headers)
        if event_response.status_code not in [200, 201]:
            logger.error(f"Global rule event creation failed: {event_response.text}")
        else:
            logger.info("Global rule event component created successfully")
        
        # 2. Create Send Beacon Action
        send_beacon_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::send-beacon",
                    "name": "send-beacon",
                    "order": 0,
                    "settings": json.dumps({"type": "page"})
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        beacon_response = await client.post(component_url, json=send_beacon_payload, headers=headers)
        if beacon_response.status_code not in [200, 201]:
            logger.error(f"Global rule send beacon creation failed: {beacon_response.text}")
        else:
            logger.info("Global rule send beacon component created successfully")
        
        # 3. Create Clear Variables Action
        clear_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::clear-variables",
                    "name": "clear-variables"
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        clear_response = await client.post(component_url, json=clear_vars_payload, headers=headers)
        if clear_response.status_code not in [200, 201]:
            logger.error(f"Global rule clear variables creation failed: {clear_response.text}")
        else:
            logger.info("Global rule clear variables component created successfully")
        
        logger.info("Global Page View Rule Using API created successfully with all components")
        return rule_data
    
    async def create_environments(self, access_token: str, credentials: AdobeCredentials,
                                property_id: str) -> List[Dict[str, Any]]:
        """Create development, staging, and production environments"""
        # First create host
        host_url = f"{self.base_url}/properties/{property_id}/hosts"
        env_url = f"{self.base_url}/properties/{property_id}/environments"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        # Create host
        host_payload = {
            "data": {
                "attributes": {
                    "name": "Managed by Adobe",
                    "type_of": "akamai"
                },
                "type": "hosts"
            }
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            host_response = await client.post(host_url, json=host_payload, headers=headers)
            
            if host_response.status_code not in [200, 201]:
                raise HTTPException(status_code=400, detail=f"Host creation failed: {host_response.text}")
            
            host_id = host_response.json()["data"]["id"]
            
            # Create environments
            environments = ["development", "staging", "production"]
            created_envs = []
            
            for env_stage in environments:
                env_payload = {
                    "data": {
                        "attributes": {
                            "name": env_stage.title(),
                            "stage": env_stage
                        },
                        "relationships": {
                            "host": {
                                "data": {
                                    "id": host_id,
                                    "type": "hosts"
                                }
                            }
                        },
                        "type": "environments"
                    }
                }
                
                env_response = await client.post(env_url, json=env_payload, headers=headers)
                
                if env_response.status_code in [200, 201]:
                    created_envs.append(env_response.json())
            
            return created_envs
    
    async def create_launch_library(self, access_token: str, credentials: AdobeCredentials,
                                property_id: str, environment_id: str, library_name: str) -> Dict[str, Any]:
        """Create an Adobe Launch library for a given environment."""
        url = f"{self.base_url}/properties/{property_id}/libraries"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        payload = {
            "data": {
                "attributes": {
                    "name": library_name,
                },
                "relationships": {
                    "environment": {
                        "data": {
                            "id": environment_id,
                            "type": "environments"
                        }
                    }
                },
                "type": "libraries"
            }
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            
            if response.status_code not in [200, 201]:
                logger.error(f"Failed to create library {library_name}: {response.text}")
                raise HTTPException(status_code=400, detail=f"Library creation failed: {response.text}")
            
            library_data = response.json()
            logger.info(f"✅ Library '{library_name}' created successfully with ID: {library_data['data']['id']}")
            return library_data

    async def build_launch_library(self, access_token: str, credentials: AdobeCredentials,
                                library_id: str) -> str:
        """Build an Adobe Launch library and return the script URL."""
        url = f"{self.base_url}/libraries/{library_id}/builds"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        payload = {
            "data": {"type": "builds"}
        }
        
        async with httpx.AsyncClient(timeout=120.0) as client: # Increased timeout for builds
            response = await client.post(url, json=payload, headers=headers)
            
            if response.status_code not in [200, 201]:
                logger.error(f"Failed to build library {library_id}: {response.text}")
                raise HTTPException(status_code=400, detail=f"Library build failed: {response.text}")
            
            build_data = response.json()
            library_download_url = build_data["data"]["links"]["cdn"]
            logger.info(f"✅ Library {library_id} built successfully. CDN URL: {library_download_url}")
            return library_download_url

    def generate_environment_details(self, environments_result: List[Dict[str, Any]], property_id: str) -> Dict[str, Any]:
        """Generate environment details including head tag scripts"""
        environment_details = {
            "environments": [],
            "head_tag_scripts": {}
        }
        
        for env in environments_result:
            env_data = env["data"]
            env_id = env_data["id"]
            env_name = env_data["attributes"]["name"]
            env_stage = env_data["attributes"]["stage"]
            
            # Extract library download URL if available from the environment response
            library_download_url = ""
            if "links" in env_data and "library_download" in env_data["links"]:
                library_download_url = env_data["links"]["library_download"]
            # This ensures we only use the direct link from Adobe or fallback to a generic message.
            
            environment_info = {
                "id": env_id,
                "name": env_name,
                "stage": env_stage,
                "library_url": library_download_url
            }
            
            environment_details["environments"].append(environment_info)
            
            # Generate head tag script for each environment
            if library_download_url:
                head_tag_script = f'''<script src="{library_download_url}" async></script>'''
            else:
                # Fallback head tag script pattern
                head_tag_script = f'''<!-- Adobe Launch - {env_name} Environment -->
<script src="https://assets.adobedtm.com/launch-{env_id}.min.js" async></script>'''
            
            environment_details["head_tag_scripts"][env_stage] = head_tag_script
        
        return environment_details

# Service instance
autotag_service = AutotagService()

# ===========================
# VALIDATION FUNCTIONS
# ===========================

def validate_xdr_structure(xdr_config: Dict[str, Any]) -> List[str]:
    """Validate XDR structure and return issues"""
    issues = []
    
    config_data = autotag_service._get_config_data(xdr_config)
    
    # Check required fields
    if not config_data.get('project_title'):
        issues.append("Missing project_title")
    
    if not config_data.get('project_domain'):
        issues.append("Missing project_domain")
    
    if not config_data.get('project_platform'):
        issues.append("Missing project_platform")
    
    if not config_data.get('goals'):
        issues.append("Missing goals array")
        return issues
    
    # Check goals structure
    for goal_idx, goal in enumerate(config_data.get('goals', [])):
        if not goal.get('kpi_categories'):
            issues.append(f"Goal {goal_idx + 1}: Missing kpi_categories")
            continue
        
        for category_idx, category in enumerate(goal.get('kpi_categories', [])):
            if not category.get('kpis'):
                issues.append(f"Goal {goal_idx + 1}, Category {category_idx + 1}: Missing kpis")
                continue
            
            for kpi_idx, kpi in enumerate(category.get('kpis', [])):
                # Check if KPI has either metrics or dimensions
                has_metrics = bool(kpi.get('metrics'))
                has_dimensions = bool(kpi.get('dimensions'))
                
                if not has_metrics and not has_dimensions:
                    issues.append(f"Goal {goal_idx + 1}, Category {category_idx + 1}, KPI {kpi_idx + 1}: Missing both metrics and dimensions")
                
                # Validate metrics structure
                for metric_idx, metric in enumerate(kpi.get('metrics', [])):
                    if not metric.get('events'):
                        issues.append(f"Metric {metric_idx + 1} in KPI {kpi_idx + 1}: Missing events")
                    
                    for event_idx, event in enumerate(metric.get('events', [])):
                        if not event.get('event_name'):
                            issues.append(f"Event {event_idx + 1} in Metric {metric_idx + 1}: Missing event_name")
                
                # Validate dimensions structure
                for dim_idx, dimension in enumerate(kpi.get('dimensions', [])):
                    if not dimension.get('dimension_name'):
                        issues.append(f"Dimension {dim_idx + 1} in KPI {kpi_idx + 1}: Missing dimension_name")
                    
                    if not dimension.get('evars'):
                        issues.append(f"Dimension {dim_idx + 1} in KPI {kpi_idx + 1}: Missing evars")
                    
                    for evar_idx, evar in enumerate(dimension.get('evars', [])):
                        if not evar.get('evar_name'):
                            issues.append(f"eVar {evar_idx + 1} in Dimension {dim_idx + 1}: Missing evar_name")
                        
                        if not evar.get('data_layer_path'):
                            issues.append(f"eVar {evar_idx + 1} in Dimension {dim_idx + 1}: Missing data_layer_path")
    
    return issues

# ===========================
# IMPLEMENTATION HELPERS
# ===========================

async def update_step_status(
    db: Session,
    config_id: int,
    implementation_id: str,
    step_index: int,
    status: StepStatus,
    result: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    initial_steps: Optional[List[ImplementationStep]] = None
):
    """Update the status of a specific implementation step in the database."""
    try:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            logger.error(f"❌ Configuration {config_id} not found")
            return

        # Initialize or parse implementation_results
        try:
            implementation_results = json.loads(config.implementation_results) if config.implementation_results else {}
        except (json.JSONDecodeError, TypeError):
            implementation_results = {}
        
        # If initial_steps provided, initialize the steps array
        if initial_steps:
            implementation_results["steps"] = [step.dict() for step in initial_steps]
            implementation_results["total_steps"] = len(initial_steps)
            implementation_results["current_step"] = 0
            implementation_results["status"] = "pending"
            
            # Initialize logs array if not exists
            if not config.implementation_logs:
                config.implementation_logs = json.dumps([])
        
        # Update step status
        if step_index >= 0 and "steps" in implementation_results:
            steps = implementation_results["steps"]
            if step_index < len(steps):
                step = steps[step_index]
                step["status"] = status.value
                
                if status == StepStatus.RUNNING:
                    step["started_at"] = datetime.utcnow().isoformat()
                elif status in [StepStatus.COMPLETED, StepStatus.ERROR]:
                    step["completed_at"] = datetime.utcnow().isoformat()
                
                if result:
                    step["result"] = result
                if error:
                    step["error"] = error
                
                # Update current step and overall status
                implementation_results["current_step"] = step_index + 1
                implementation_results["status"] = status.value
                
                # Add log entry
                log_entry = {
                    "timestamp": datetime.utcnow().isoformat(),
                    "level": "ERROR" if error else "INFO",
                    "message": f"{step['name']}: {error if error else ('Started' if status == StepStatus.RUNNING else 'Completed')}"
                }
                
                try:
                    current_logs = json.loads(config.implementation_logs)
                    current_logs.append(log_entry)
                    config.implementation_logs = json.dumps(current_logs)
                except (json.JSONDecodeError, TypeError):
                    config.implementation_logs = json.dumps([log_entry])
        
        # Convert implementation_results to JSON string before storing
        config.implementation_results = json.dumps(implementation_results)
        config.updated_at = datetime.utcnow()
        
        # Commit changes
        db.add(config)
        db.commit()
        db.refresh(config)
        
        logger.info(f"✅ Updated step {step_index} status to {status.value} for implementation {implementation_id}")
        
    except Exception as e:
        logger.error(f"Error updating step status: {str(e)}")
        db.rollback()
        raise


async def execute_implementation(
    implementation_id: str,
    request: ImplementationRequest,
    db: Session,
    config_id: int
):
    """Main execution flow for an implementation request, using the database for state."""

    autotag_service = AutotagService()

    # Define the full sequence of steps for this implementation
    implementation_steps = [
        ImplementationStep(id="auth", name="Authentication", description="Authenticate with Adobe IMS to get access token."),
        ImplementationStep(id="property", name="Property Creation", description="Create a new Adobe Launch property for the project."),
        ImplementationStep(id="extensions", name="Extension Installation", description="Install required Adobe Launch extensions (Analytics, Plugins, Data Layer)."),
        ImplementationStep(id="data_elements", name="Data Element Creation", description="Create data elements based on the XDR configuration."),
        ImplementationStep(id="rules", name="Rule Creation", description="Create tracking rules and components from XDR business goals."),
        ImplementationStep(id="environments", name="Environment Setup", description="Set up development, staging, and production environments."),
    ]

    try:
        # Initialize the progress in the database with all step definitions
        await update_step_status(db, config_id, implementation_id, -1, StepStatus.PENDING, initial_steps=implementation_steps)

        # Step 1: Authentication
        await update_step_status(db, config_id, implementation_id, 0, StepStatus.RUNNING)
        access_token = await autotag_service.authenticate(request.credentials)
        await update_step_status(db, config_id, implementation_id, 0, StepStatus.COMPLETED, {"access_token_retrieved": True})

        # Step 2: Property Creation
        await update_step_status(db, config_id, implementation_id, 1, StepStatus.RUNNING)
        property_name = autotag_service.generate_property_name(request.xdr_config)
        domain = autotag_service._get_config_data(request.xdr_config).get("project_domain", "example.com")
        property_result = await autotag_service.create_property(access_token, request.credentials, property_name, domain)
        property_id = property_result["data"]["id"]
        await update_step_status(db, config_id, implementation_id, 1, StepStatus.COMPLETED, {"property_id": property_id})
        
        # Step 3: Extension Creation
        await update_step_status(db, config_id, implementation_id, 2, StepStatus.RUNNING)
        logger.info(f"Starting Extension Creation for implementation {implementation_id}")
        extensions_result = await autotag_service.create_extensions(access_token, request.credentials, property_id)
        extension_ids = {ext['data']['attributes']['name']: ext['data']['id'] for ext in extensions_result}
        
        # Debug logging: show what extension names were actually created
        logger.info(f"🔧 Extensions created with names: {list(extension_ids.keys())}")
        logger.info(f"🔧 Extension IDs mapping: {extension_ids}")
        
        core_extension = await autotag_service.get_core_extension(access_token, request.credentials, property_id)
        if core_extension:
            extension_ids['core'] = core_extension['id']
            
        await update_step_status(db, config_id, implementation_id, 2, StepStatus.COMPLETED, {"extensions_created": len(extensions_result), "core_found": bool(core_extension), "extension_ids": extension_ids})

        # Step 4: Data Element Creation
        await update_step_status(db, config_id, implementation_id, 3, StepStatus.RUNNING)
        logger.info(f"Starting Data Element Creation for implementation {implementation_id}")
        data_elements_to_create = autotag_service.extract_data_elements(request.xdr_config)
        logger.info(f"Extracted {len(data_elements_to_create)} data elements for implementation {implementation_id}")
        if not data_elements_to_create:
            logger.warning(f"No data elements to create for implementation {implementation_id}. Skipping data element creation.")
        client_data_layer_id = next((ext['data']['id'] for ext in extensions_result if 'client-data-layer' in ext['data']['attributes']['name']), None)
        data_element_results = await autotag_service.create_data_elements(access_token, request.credentials, property_id, client_data_layer_id, data_elements_to_create)
        logger.info(f"Finished Data Element Creation for implementation {implementation_id}. Created {len(data_element_results)} data elements.")
        await update_step_status(db, config_id, implementation_id, 3, StepStatus.COMPLETED, {"data_elements_created": len(data_element_results)})

        # Step 5: Rule Creation
        await update_step_status(db, config_id, implementation_id, 4, StepStatus.RUNNING)
        logger.info(f"Starting Rule Creation for implementation {implementation_id}")
        rules_to_create = autotag_service.extract_rules(request.xdr_config)
        logger.info(f"Extracted {len(rules_to_create)} rules for implementation {implementation_id}")
        if not rules_to_create:
            logger.warning(f"No rules to create for implementation {implementation_id}. Skipping rule creation.")
        rules_results = await autotag_service.create_rules(access_token, request.credentials, property_id, extension_ids, rules_to_create, domain)
        logger.info(f"Finished Rule Creation for implementation {implementation_id}. Created {len(rules_results)} rules.")
        await update_step_status(db, config_id, implementation_id, 4, StepStatus.COMPLETED, {"rules_created": len(rules_results)})
        
        # Step 6: Create Environments
        await update_step_status(db, config_id, implementation_id, 5, StepStatus.RUNNING)
        environments_result = await autotag_service.create_environments(access_token, request.credentials, property_id)
        environment_details = autotag_service.generate_environment_details(environments_result, property_id)
        await update_step_status(db, config_id, implementation_id, 5, StepStatus.COMPLETED, {"environments_created": len(environments_result), "environment_details": environment_details, "environments": environments_result})

        # Final step: Mark implementation as complete and store all data
        config = db.get(AutotagConfigureDB, config_id)
        if config:
            config.auto_tag_status = StepStatus.COMPLETED.value
            config.data_elements_count = len(data_element_results)
            config.rules_count = len(rules_results)
            config.extensions_count = len(extension_ids)
            config.environments_created = len(environments_result)
            config.environment_details = environment_details  # Use the updated environment_details
            config.head_tag_scripts = environment_details["head_tag_scripts"] # Use the updated head_tag_scripts
            config.script_data = {
                "environments": environment_details["environments"],
                "scripts": environment_details["head_tag_scripts"]
            }
            config.completion_details = {
                "property_id": property_id,
                "extension_ids": extension_ids,
                "data_elements_created": len(data_element_results),
                "rules_created": len(rules_results),
                "environments_created": len(environments_result),
                "implementation_completed_at": datetime.utcnow().isoformat()
            }
            config.updated_at = datetime.utcnow()
            db.add(config)
            db.commit()
        logger.info(f"🚀 Implementation {implementation_id} completed successfully with {len(data_element_results)} data elements and {len(rules_results)} rules.")
        
    except Exception as e:
        logger.error(f"❌ Critical error in implementation {implementation_id}: {e}", exc_info=True)
        # Find the current running step and mark it as error
        # This part requires getting the current state from DB, which is complex here.
        # The trigger route should handle final error state updates.
        # For now, we ensure the error is logged.
        config = db.get(AutotagConfigureDB, config_id)
        if config:
            config.auto_tag_status = StepStatus.ERROR.value
            config.error_details = json.dumps({"error": str(e)}, default=str)
            
            # Ensure implementation_results also reflects the error status and progress
            try:
                impl_results = json.loads(config.implementation_results) if config.implementation_results else {}
            except (json.JSONDecodeError, TypeError):
                impl_results = {}
            
            impl_results["status"] = StepStatus.ERROR.value
            impl_results["error"] = str(e)
            impl_results["progress"] = 0  # Set progress to 0 on error
            impl_results["current_step"] = len(impl_results.get("steps", [])) # Indicate the step that failed
            impl_results["total_steps"] = max(1, len(impl_results.get("steps", []))) # Ensure total_steps is at least 1

            # If there are steps, mark the last one as error
            if "steps" in impl_results and impl_results["steps"]:
                # Find the step that was running or the last completed one
                # and mark it as error
                failed_step_index = -1
                for i, step in enumerate(impl_results["steps"]):
                    if step.get("status") == StepStatus.RUNNING.value:
                        failed_step_index = i
                        break
                
                if failed_step_index == -1 and impl_results["steps"]:
                    failed_step_index = len(impl_results["steps"]) - 1 # Fallback to last step if no running step

                if failed_step_index != -1:
                    impl_results["steps"][failed_step_index]["status"] = StepStatus.ERROR.value
                    impl_results["steps"][failed_step_index]["error"] = str(e)
                    impl_results["steps"][failed_step_index]["completed_at"] = datetime.utcnow().isoformat()

            config.implementation_results = json.dumps(impl_results, default=str)

            config.updated_at = datetime.utcnow()
            db.add(config)
            db.commit()

        # Verify all required extensions are available
        required_extensions = ["adobe-analytics", "client-data-layer", "core", "common-analytics-plugins"]
        missing_extensions = [ext for ext in required_extensions if not extension_ids.get(ext)]

        if missing_extensions:
            logger.error(f"❌ Missing required extensions: {', '.join(missing_extensions)}")
            logger.error("Please ensure all required extensions are installed and configured correctly.")
            logger.error("This is a critical error and the implementation cannot proceed.")
            raise HTTPException(status_code=500, detail=f"Missing required extensions: {', '.join(missing_extensions)}")

@app.post("/implementations", response_model=Dict[str, str])
async def start_implementation(request: ImplementationRequest, background_tasks: BackgroundTasks):
    """Start the autotag implementation process"""
    implementation_id = str(uuid.uuid4())
    
    # Validate XDR config first
    issues = validate_xdr_structure(request.xdr_config) 
    if issues:
        raise HTTPException(status_code=400, detail=f"XDR configuration validation failed: {', '.join(issues)}")
    
    # Initialize implementation progress
    steps = [
        ImplementationStep(id="auth", name="OAuth Authentication", description="Authenticate with Adobe IMS"),
        ImplementationStep(id="property", name="Create Property", description="Create Adobe Launch property"),
        ImplementationStep(id="extensions", name="Install Extensions", description="Install required extensions"),
        ImplementationStep(id="data_elements", name="Create Data Elements", description="Create data elements from XDR config"),
        ImplementationStep(id="rules", name="Create Rules", description="Create rules and components"),
        ImplementationStep(id="environments", name="Setup Environments", description="Create environments"),
    ]
    
    # Start background task
    background_tasks.add_task(execute_implementation, implementation_id, request, db, config_id)
    
    return {"implementation_id": implementation_id, "status": "started"}

@app.get("/implementations/{implementation_id}", response_model=ImplementationProgress)
async def get_implementation_progress(implementation_id: str):
    """Get implementation progress"""
    # This endpoint is no longer used as progress is handled by the database
    raise HTTPException(status_code=404, detail="Implementation progress is no longer available")

@app.get("/implementations")
async def list_implementations():
    """List all implementations"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.post("/validate-config")
async def validate_xdr_config(xdr_config: Dict[str, Any]):
    """Validate XDR configuration and preview implementation"""
    try:
        # Extract data using the service
        property_name = autotag_service.generate_property_name(xdr_config)
        data_elements = autotag_service.extract_data_elements(xdr_config)
        rules = autotag_service.extract_rules(xdr_config)
        
        # Validate structure
        issues = validate_xdr_structure(xdr_config)
        
        # Calculate statistics
        stats = {
            "property_name": property_name,
            "data_elements_count": len(data_elements),
            "rules_count": len(rules),
            "page_load_rules": len([r for r in rules if r["trigger_type"] == "pageload"]),
            "non_page_load_rules": len([r for r in rules if r["trigger_type"] != "pageload"]),
            "unique_events": len(set(r["event_name"] for r in rules)),
            "unique_evars": len(set(de["evar_name"] for de in data_elements if de.get("evar_name"))),
            "data_layer_paths": list(set(de["path"] for de in data_elements))
        }
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "statistics": stats,
            "property_name": property_name,
            "data_elements": data_elements[:10],  # First 10 for preview
            "rules": rules[:10],  # First 10 for preview
            "total_data_elements": len(data_elements),
            "total_rules": len(rules)
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Configuration validation failed: {str(e)}")

@app.delete("/implementations/{implementation_id}")
async def delete_implementation(implementation_id: str):
    """Delete implementation from memory"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.post("/preview-implementation")
async def preview_implementation(xdr_config: Dict[str, Any]):
    """Preview what will be created without executing"""
    try:
        property_name = autotag_service.generate_property_name(xdr_config)
        data_elements = autotag_service.extract_data_elements(xdr_config)
        rules = autotag_service.extract_rules(xdr_config)
        
        # Group data elements by scope
        elements_by_scope = {}
        for element in data_elements:
            scope = element["evar_scope"]
            if scope not in elements_by_scope:
                elements_by_scope[scope] = []
            elements_by_scope[scope].append(element)
        
        # Group rules by trigger type
        rules_by_trigger = {}
        for rule in rules:
            trigger = rule["trigger_type"]
            if trigger not in rules_by_trigger:
                rules_by_trigger[trigger] = []
            rules_by_trigger[trigger].append(rule)
        
        return {
            "property": {
                "name": property_name,
                "domain": xdr_config.get("project_domain", "").replace("www.", ""),
                "platform": xdr_config.get("project_platform", "web")
            },
            "data_elements": {
                "total": len(data_elements),
                "by_scope": {scope: len(elements) for scope, elements in elements_by_scope.items()},
                "elements": data_elements
            },
            "rules": {
                "total": len(rules),
                "by_trigger": {trigger: len(rule_list) for trigger, rule_list in rules_by_trigger.items()},
                "rules": rules
            },
            "extensions": [
                {"name": "Adobe Analytics", "type": "analytics"},
                {"name": "Common Analytics Plugins", "type": "plugins"},
                {"name": "Client Data Layer", "type": "data_layer"}
            ],
            "environments": [
                {"name": "Development", "stage": "development"},
                {"name": "Staging", "stage": "staging"},
                {"name": "Production", "stage": "production"}
            ]
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Preview generation failed: {str(e)}")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.get("/")
async def root():
    return {
        "message": "Adobe Launch Autotag Implementation Service", 
        "version": "1.0.0",
        "description": "Automated Adobe Launch property setup with XDR configuration support",
        "endpoints": {
            "validate_config": "POST /validate-config",
            "preview_implementation": "POST /preview-implementation", 
            "start_implementation": "POST /implementations",
            "get_progress": "GET /implementations/{id}",
            "list_implementations": "GET /implementations",
            "delete_implementation": "DELETE /implementations/{id}",
            "health": "GET /health",
            "docs": "GET /docs"
        },
        "naming_conventions": {
            "properties": "{auto-increment}|{domain}|{platform}",
            "rules": "{auto-increment}|{event_scope}|{event_trigger_type}|Adobe Analytics|{event_name}",
            "data_elements": "{auto-increment}|{evar_scope}|{dimension_name}"
        }
    }

# ===========================
# STARTUP AND CONFIGURATION
# ===========================

@app.on_event("startup")
async def startup_event():
    """Startup event handler"""
    logger.info("Adobe Launch Autotag Implementation Service started")
    logger.info("Available endpoints:")
    logger.info("  POST /implementations - Start implementation")
    logger.info("  GET /implementations/{id} - Get progress")
    logger.info("  POST /validate-config - Validate XDR config")
    logger.info("  POST /preview-implementation - Preview implementation")
    logger.info("  GET /docs - API documentation")

# @app.on_event("shutdown")
# async def shutdown_event():
#     """Shutdown event handler"""
#     logger.info("Adobe Launch Autotag Implementation Service shutting down")

# ===========================
# EXCEPTION HANDLERS
# ===========================

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return {
        "error": exc.detail,
        "status_code": exc.status_code,
        "timestamp": datetime.now().isoformat()
    }

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {str(exc)}")
    return {
        "error": "Internal server error",
        "message": str(exc),
        "status_code": 500,
        "timestamp": datetime.now().isoformat()
    }

# ===========================
# MAIN APPLICATION ENTRY
# ===========================

if __name__ == "__main__":
    import uvicorn
    import os
    
    # Get port from environment variable
    PORT = int(os.getenv('PORT', '8000'))
    
    print("🚀 Starting Auto-Tag Implementation Service...")
    print(f"🌐 Server: http://localhost:{PORT}")
    print("📚 API Docs: http://localhost:8000/docs")
    
    uvicorn.run(
        "autotag_main:app", 
        host="0.0.0.0", 
        port=PORT,
        log_level="debug"
    ) 