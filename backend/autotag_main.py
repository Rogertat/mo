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

# In-memory storage for implementation progress (with persistence backup)
implementations: Dict[str, ImplementationProgress] = {}

# Add implementation persistence to prevent data loss on server restart
import pickle
import os
from pathlib import Path

IMPLEMENTATIONS_CACHE_FILE = Path("implementations_cache.pkl")

def save_implementations():
    """Save implementations to disk"""
    try:
        with open(IMPLEMENTATIONS_CACHE_FILE, 'wb') as f:
            pickle.dump(implementations, f)
    except Exception as e:
        logger.warning(f"Failed to save implementations cache: {e}")

def load_implementations():
    """Load implementations from disk"""
    try:
        if IMPLEMENTATIONS_CACHE_FILE.exists():
            with open(IMPLEMENTATIONS_CACHE_FILE, 'rb') as f:
                cached = pickle.load(f)
                
                # Clean up old implementations (older than 24 hours)
                current_time = datetime.now()
                cleaned_cached = {}
                
                for impl_id, impl in cached.items():
                    if impl.started_at:
                        age = current_time - impl.started_at
                        if age.total_seconds() < 86400:  # 24 hours
                            cleaned_cached[impl_id] = impl
                        else:
                            logger.info(f"Removing old implementation {impl_id} (age: {age})")
                
                implementations.update(cleaned_cached)
                logger.info(f"Loaded {len(cleaned_cached)} implementations from cache (cleaned {len(cached) - len(cleaned_cached)} old ones)")
    except Exception as e:
        logger.warning(f"Failed to load implementations cache: {e}")

def cleanup_old_implementations():
    """Clean up implementations older than 24 hours"""
    current_time = datetime.now()
    to_remove = []
    
    for impl_id, impl in implementations.items():
        if impl.started_at:
            age = current_time - impl.started_at
            if age.total_seconds() > 86400:  # 24 hours
                to_remove.append(impl_id)
    
    for impl_id in to_remove:
        del implementations[impl_id]
        logger.info(f"Cleaned up old implementation: {impl_id}")
    
    if to_remove:
        save_implementations()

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
                                event_key = "Form Load"  # Fixed eventKey for page load rules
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
        
        async with httpx.AsyncClient() as client:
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
        
        async with httpx.AsyncClient() as client:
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
            
            async with httpx.AsyncClient() as client:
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
        
        async with httpx.AsyncClient() as client:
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
        
        async with httpx.AsyncClient() as client:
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
            
            async with httpx.AsyncClient() as client:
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
        
        async with httpx.AsyncClient() as client:
            # First, create the global Page View rule
            global_rule = await self.create_global_page_view_rule(client, rule_url, component_url, headers, extension_ids)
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
                await self.create_rule_components(client, component_url, headers, rule, rule_id, extension_ids, domain)
                
                created_rules.append(rule_data)
        
        return created_rules
    
    async def create_rule_components(self, client: httpx.AsyncClient, url: str, headers: Dict[str, str],
                                   rule: Dict[str, Any], rule_id: str, extension_ids: Dict[str, str],
                                   domain: str = "demo.xerago.com"):
        """Create rule components (events, conditions, actions) with proper order"""
        
        # Create event component based on trigger type
        if rule["trigger_type"] == "pageload":
            # For page load rules, use data layer push event with specific eventKey
            event_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                        "name": "Library Loaded (Page Top)",
                        "settings": json.dumps({
                            "scope": "all",
                            "method": "specificEvent",
                            "eventKey": "Form Load"  # Based on your Postman collection
                        })
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["client-data-layer"],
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
                        "name": f"{rule['metric_name']}",
                        "settings": json.dumps({
                            "scope": "all",
                            "method": "specificEvent",
                            "eventKey": rule["event_key"]
                        })
                    },
                    "relationships": {
                        "extension": {
                            "data": {
                                "id": extension_ids["client-data-layer"],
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
            
            condition_response = await client.post(url, json=condition_payload, headers=headers)
            if condition_response.status_code not in [200, 201]:
                logger.error(f"Failed to create condition component for rule {rule['name']}: {condition_response.text}")
        
        # Create set variables action with proper eVars mapping
        evar_settings = {}
        
        # Map associated eVars for this rule
        if rule.get("associated_evars"):
            evars_list = []
            
            for evar_info in rule["associated_evars"]:
                # Create data element reference for eVar using the simple dimension name
                dimension_name = evar_info["dimension_name"].replace(" ", "")
                evars_list.append({
                    "name": evar_info["name"],
                    "type": "value",
                    "value": f"%{dimension_name}%"  # e.g., %FormName%
                })
            
            if evars_list:
                evar_settings["eVars"] = evars_list
        
        # Add events - use the specific event from the rule
        if rule.get("event_name"):
            evar_settings["events"] = [{"name": rule["event_name"]}]
        
        # Add page name for page load rules
        if rule["trigger_type"] == "pageload":
            evar_settings["pageName"] = f"{rule['metric_name']} Page"
        
        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::set-variables",
                    "name": "set-variables",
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
                                "id": extension_ids["common-analytics"],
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
                                         extension_ids: Dict[str, str]) -> Dict[str, Any]:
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
                    "name": "Library Loaded (Page Top)",
                    "settings": json.dumps({
                        "scope": "all",
                        "method": "specificEvent",
                        "eventKey": "Page Load"
                    })
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["client-data-layer"],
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
        
        async with httpx.AsyncClient() as client:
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
            
            # Extract library download URL if available
            library_download_url = ""
            if "links" in env_data and "library_download" in env_data["links"]:
                library_download_url = env_data["links"]["library_download"]
            elif "relationships" in env_data and "library" in env_data["relationships"]:
                # Construct typical Adobe Launch library URL pattern
                library_download_url = f"https://assets.adobedtm.com/extensions/EP{property_id}/build/{env_stage}/libraries/{env_id}.min.js"
            
            environment_info = {
                "id": env_id,
                "name": env_name,
                "stage": env_stage,
                "library_url": library_download_url
            }
            
            environment_details["environments"].append(environment_info)
            
            # Generate head tag script for each environment
            if library_download_url:
                head_tag_script = f'<script src="{library_download_url}" async></script>'
            else:
                # Fallback head tag script pattern
                head_tag_script = f'<!-- Adobe Launch - {env_name} Environment -->\n<script src="https://assets.adobedtm.com/launch-{env_id}.min.js" async></script>'
            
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
# BACKGROUND TASK FUNCTIONS
# ===========================

async def update_step_status(implementation_id: str, step_index: int, status: StepStatus, result: Any = None, error: str = None):
    """Update step status and persist to disk"""
    progress = implementations[implementation_id]
    progress.current_step = step_index
    
    if step_index < len(progress.steps):
        step = progress.steps[step_index]
        step.status = status
        
        if status == StepStatus.RUNNING:
            step.started_at = datetime.now()
        elif status in [StepStatus.COMPLETED, StepStatus.ERROR]:
            step.completed_at = datetime.now()
            if result:
                step.result = result
            if error:
                step.error = error
    
    # Save to disk after each update
    save_implementations()

async def execute_implementation(implementation_id: str, request: ImplementationRequest):
    """Execute the implementation process with improved error handling"""
    progress = implementations[implementation_id]
    progress.status = StepStatus.RUNNING
    
    try:
        # Log the incoming request data for debugging
        logger.info(f"Starting implementation {implementation_id}")
        logger.info(f"XDR config keys: {list(request.xdr_config.keys()) if request.xdr_config else 'None'}")
        logger.info(f"XDR config sample: {str(request.xdr_config)[:200]}...")
        
        # Step 1: Authentication
        await update_step_status(implementation_id, 0, StepStatus.RUNNING)
        logger.info("🔑 Starting OAuth authentication...")
        access_token = await autotag_service.authenticate(request.credentials)
        logger.info("✅ OAuth authentication successful")
        await update_step_status(implementation_id, 0, StepStatus.COMPLETED, {"access_token": "***"})
        
        # Step 2: Create Property
        await update_step_status(implementation_id, 1, StepStatus.RUNNING)
        property_name = autotag_service.generate_property_name(request.xdr_config)
        logger.info(f"🏗️ Creating property: {property_name}")
        
        # Handle nested structure for domain access
        config_data = autotag_service._get_config_data(request.xdr_config)
        logger.info(f"Config data keys: {list(config_data.keys()) if config_data else 'None'}")
        
        domain = config_data.get("project_domain", "demo.xerago.com")
        if domain:
            domain = domain.replace("www.", "")
        else:
            domain = "demo.xerago.com"
        
        logger.info(f"🌐 Using domain: {domain}")
        
        property_result = await autotag_service.create_property(access_token, request.credentials, property_name, domain)
        property_id = property_result["data"]["id"]
        logger.info(f"✅ Property created with ID: {property_id}")
        await update_step_status(implementation_id, 1, StepStatus.COMPLETED, property_result)
        
        # Step 3: Create Extensions
        await update_step_status(implementation_id, 2, StepStatus.RUNNING)
        logger.info("🔧 Creating extensions...")
        extensions_result = await autotag_service.create_extensions(access_token, request.credentials, property_id)
        
        # Get core extension ID (usually installed by default)
        logger.info("🔍 Getting core extension...")
        core_extension = await autotag_service.get_core_extension(access_token, request.credentials, property_id)
        
        # Build extension IDs mapping with proper error handling
        extension_ids = {}
        
        # Map created extensions
        for ext in extensions_result:
            ext_name = ext["data"]["attributes"]["name"]
            ext_id = ext["data"]["id"]
            logger.info(f"✅ Extension created: {ext_name} (ID: {ext_id})")
            
            if "adobe-analytics" in ext_name.lower():
                extension_ids["adobe-analytics"] = ext_id
            elif "client-data-layer" in ext_name.lower():
                extension_ids["client-data-layer"] = ext_id
            elif "common-analytics" in ext_name.lower():
                extension_ids["common-analytics"] = ext_id
        
        # Add core extension ID
        if core_extension:
            extension_ids["core"] = core_extension.get("id")
            logger.info(f"✅ Core extension found: {extension_ids['core']}")
        
        # Verify all required extensions are available
        required_extensions = ["adobe-analytics", "client-data-layer", "core"]
        missing_extensions = [ext for ext in required_extensions if not extension_ids.get(ext)]
        
        if missing_extensions:
            error_msg = f"Missing required extensions: {missing_extensions}"
            logger.error(error_msg)
            await update_step_status(implementation_id, 2, StepStatus.ERROR, error=error_msg)
            return
            
        logger.info(f"🔧 Extension IDs mapping: {extension_ids}")
        await update_step_status(implementation_id, 2, StepStatus.COMPLETED, {
            "extensions": extensions_result,
            "extension_ids": extension_ids,
            "count": len(extensions_result)
        })
        
        # Step 4: Create Data Elements
        await update_step_status(implementation_id, 3, StepStatus.RUNNING)
        logger.info("📊 Extracting data elements from XDR config...")
        data_elements = autotag_service.extract_data_elements(request.xdr_config)
        logger.info(f"Found {len(data_elements)} data elements to create")
        
        if not extension_ids.get("client-data-layer"):
            error_msg = "Client Data Layer extension not found, cannot create data elements"
            logger.error(error_msg)
            await update_step_status(implementation_id, 3, StepStatus.ERROR, error=error_msg)
            return
            
        logger.info("🔨 Creating data elements...")
        data_elements_result = await autotag_service.create_data_elements(
            access_token, request.credentials, property_id, extension_ids["client-data-layer"], data_elements
        )
        logger.info(f"✅ Created {len(data_elements_result)} data elements")
        await update_step_status(implementation_id, 3, StepStatus.COMPLETED, {
            "data_elements": data_elements_result,
            "count": len(data_elements_result)
        })
        
        # Step 5: Create Rules (including global Page View rule)
        await update_step_status(implementation_id, 4, StepStatus.RUNNING)
        logger.info("📋 Extracting rules from XDR config...")
        rules = autotag_service.extract_rules(request.xdr_config)
        
        logger.info(f"🔨 Creating {len(rules)} XDR rules + 1 global rule with extension IDs: {extension_ids}")
        
        rules_result = await autotag_service.create_rules(
            access_token, request.credentials, property_id, extension_ids, rules, domain
        )
        logger.info(f"✅ Created {len(rules_result)} rules (including global rule)")
        await update_step_status(implementation_id, 4, StepStatus.COMPLETED, {
            "rules": rules_result,
            "count": len(rules_result),
            "includes_global_rule": True
        })
        
        # Step 6: Create Environments
        await update_step_status(implementation_id, 5, StepStatus.RUNNING)
        logger.info("🌐 Creating environments...")
        environments_result = await autotag_service.create_environments(access_token, request.credentials, property_id)
        
        # Generate environment details including head tag scripts
        environment_details = autotag_service.generate_environment_details(environments_result, property_id)
        logger.info(f"✅ Created {len(environments_result)} environments")
        
        await update_step_status(implementation_id, 5, StepStatus.COMPLETED, {
            "environments": environments_result,
            "count": len(environments_result),
            "environment_details": environment_details
        })
        
        # Mark as completed
        progress.status = StepStatus.COMPLETED
        progress.completed_at = datetime.now()
        
        # Handle nested structure for platform access
        config_data = autotag_service._get_config_data(request.xdr_config)
        
        progress.results = {
            "property_id": property_id,
            "property_name": property_name,
            "extensions_count": len(extensions_result),
            "data_elements_count": len(data_elements_result),
            "rules_count": len(rules_result),  # This includes the global rule + XDR rules
            "global_rule_created": True,
            "xdr_rules_count": len(rules),
            "environments_count": len(environments_result),
            "environment_list": environment_details["environments"],
            "environment_ids": {env["stage"]: env["id"] for env in environment_details["environments"]},
            "head_tag_scripts": environment_details["head_tag_scripts"],
            "domain": domain,
            "platform": config_data.get("project_platform", "web"),
            "extension_ids": extension_ids
        }
        
        logger.info(f"🎉 Implementation {implementation_id} completed successfully")
        
        # Final save to disk
        save_implementations()
        
    except Exception as e:
        logger.error(f"❌ Implementation failed: {str(e)}", exc_info=True)
        progress.status = StepStatus.ERROR
        if progress.current_step < len(progress.steps):
            await update_step_status(implementation_id, progress.current_step, StepStatus.ERROR, error=str(e))
        
        # Save error state to disk
        save_implementations()

# ===========================
# API ENDPOINTS
# ===========================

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
        ImplementationStep(id="environments", name="Setup Environments", description="Create environments")
    ]
    
    implementations[implementation_id] = ImplementationProgress(
        implementation_id=implementation_id,
        status=StepStatus.PENDING,
        current_step=0,
        total_steps=len(steps),
        steps=steps,
        started_at=datetime.now()
    )
    
    # Start background task
    background_tasks.add_task(execute_implementation, implementation_id, request)
    
    # Save immediately after creation
    save_implementations()
    
    return {"implementation_id": implementation_id, "status": "started"}

@app.get("/implementations/{implementation_id}", response_model=ImplementationProgress)
async def get_implementation_progress(implementation_id: str):
    """Get implementation progress"""
    if implementation_id not in implementations:
        raise HTTPException(status_code=404, detail="Implementation not found")
    
    return implementations[implementation_id]

@app.get("/implementations")
async def list_implementations():
    """List all implementations"""
    return list(implementations.values())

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
    if implementation_id not in implementations:
        raise HTTPException(status_code=404, detail="Implementation not found")
    
    del implementations[implementation_id]
    return {"message": "Implementation deleted successfully"}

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
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "active_implementations": len(implementations),
        "service": "Adobe Launch Autotag Implementation Service"
    }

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
    
    # Load cached implementations from disk
    load_implementations()
    
    # Schedule periodic cleanup (every hour)
    import asyncio
    asyncio.create_task(periodic_cleanup())
    
    logger.info("Available endpoints:")
    logger.info("  POST /implementations - Start implementation")
    logger.info("  GET /implementations/{id} - Get progress")
    logger.info("  POST /validate-config - Validate XDR config")
    logger.info("  POST /preview-implementation - Preview implementation")
    logger.info("  GET /docs - API documentation")

async def periodic_cleanup():
    """Periodic cleanup task"""
    while True:
        try:
            await asyncio.sleep(3600)  # Wait 1 hour
            cleanup_old_implementations()
        except Exception as e:
            logger.error(f"Error in periodic cleanup: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown event handler"""
    logger.info("Adobe Launch Autotag Implementation Service shutting down")
    
    # Save implementations before shutdown
    save_implementations()
    logger.info("Implementations saved to disk")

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
    import sys
    import asyncio
    
    # If 'auto' is passed as an argument, run implementation automatically
    if len(sys.argv) > 1 and sys.argv[1] == "auto":
        print("[Auto Mode] Running implementation with config_example.py...")
        from config_example import SAMPLE_XDR_CONFIG, SAMPLE_CREDENTIALS
        
        # Prepare ImplementationRequest
        creds = AdobeCredentials(**SAMPLE_CREDENTIALS)
        req = ImplementationRequest(xdr_config=SAMPLE_XDR_CONFIG, credentials=creds)
        
        # Create a unique implementation_id and steps
        implementation_id = str(uuid.uuid4())
        steps = [
            ImplementationStep(id="auth", name="OAuth Authentication", description="Authenticate with Adobe IMS"),
            ImplementationStep(id="property", name="Create Property", description="Create Adobe Launch property"),
            ImplementationStep(id="extensions", name="Install Extensions", description="Install required extensions"),
            ImplementationStep(id="data_elements", name="Create Data Elements", description="Create data elements from XDR config"),
            ImplementationStep(id="rules", name="Create Rules", description="Create rules and components"),
            ImplementationStep(id="environments", name="Setup Environments", description="Create environments")
        ]
        implementations[implementation_id] = ImplementationProgress(
            implementation_id=implementation_id,
            status=StepStatus.PENDING,
            current_step=0,
            total_steps=len(steps),
            steps=steps,
            started_at=datetime.now()
        )
        
        async def run_auto():
            await execute_implementation(implementation_id, req)
            progress = implementations[implementation_id]
            print("\n[Auto Mode] Implementation Results:")
            print(json.dumps(progress.results, indent=2, default=str))
            print("\n[Auto Mode] Step Progress:")
            for idx, step in enumerate(progress.steps):
                print(f"Step {idx+1}/{progress.total_steps}: {step.name}")
                print(f"  Status: {step.status}")
                print(f"  Started: {step.started_at}")
                print(f"  Completed: {step.completed_at}")
                if step.error:
                    print(f"  Error: {step.error}")
                print()
            if progress.status == StepStatus.ERROR:
                print("[Auto Mode] Error:", progress.steps[progress.current_step].error)
            else:
                print("[Auto Mode] Implementation completed successfully.")
        
        asyncio.run(run_auto())
    else:
        uvicorn.run(
            app, 
            host="0.0.0.0", 
            port=8000,
            log_level="info",
            access_log=True
        )