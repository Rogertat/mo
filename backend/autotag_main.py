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
from datetime import datetime, timezone
import logging
from enum import Enum
import uuid
import os
import re
from urllib.parse import quote

from sqlmodel import Session
from models import AutotagConfigureDB
from env_defaults import env_aep_sandbox_name

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Adobe Launch Autotag Implementation Service", 
    version="1.0.0",
    description="Automated Adobe Launch property setup with XDR configuration support"
)

# Origins are hardcoded so no .env variable is required.
# Add any new frontend host to this list.
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "https://autoanalyticsdev.xerago.com",
    "https://tagkpidev-api.xerago.com",
    "https://tagkpitest-api.xerago.com",
    "https://xelera-api.xerago.com",
    "https://autoanalyticstest.xerago.com",
    "https://autoanalyticsdemo.xerago.com",
    "https://autoanalyticskotak.xerago.com",
    "https://autoanalytics.xerago.com",
]

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    # Cache-Control and Pragma are sent by polling requests; must be allowed or preflight returns 400.
    allow_headers=["Content-Type", "Authorization", "Cache-Control", "Pragma", "X-Requested-With"],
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
    # Add report suite fields to accept user input
    report_suite_dev: Optional[str] = None
    report_suite_staging: Optional[str] = None
    report_suite_prod: Optional[str] = None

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
    
    @staticmethod
    def clean_domain(domain: str) -> str:
        """
        Clean domain string to match Adobe API requirements.
        
        Removes:
        - Protocol (http://, https://)
        - Trailing slashes
        - Paths after domain
        - Whitespace
        
        Converts to lowercase.
        
        Args:
            domain: Raw domain string (may contain protocol, slashes, paths)
            
        Returns:
            Cleaned domain string (e.g., "example.com")
            
        Examples:
            "https://example.com/" -> "example.com"
            "http://www.example.com/path" -> "www.example.com"
            "EXAMPLE.COM" -> "example.com"
        """
        if not domain:
            return domain
        
        # Remove whitespace
        clean_domain = domain.strip()
        # Remove protocol (http:// or https://)
        clean_domain = re.sub(r'^https?://', '', clean_domain)
        # Remove trailing slashes
        clean_domain = clean_domain.rstrip('/')
        # Remove any path after domain (keep only domain part)
        clean_domain = clean_domain.split('/')[0]
        # Convert to lowercase
        clean_domain = clean_domain.lower()
        
        return clean_domain
    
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
                            
                            data_layer_paths = evar.get('data_layer_path', []) # Get the path, default to empty list
                            if not data_layer_paths and dimension_name == "Form Name":
                                data_layer_paths = ["form.name"] # Explicitly set for Form Name if empty
                            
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
                                logger.info(f"        Created data element: {element_name} with path: {path}")
        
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
                            # Use metric_name as the event_name for display in Adobe Launch UI
                            event_name = metric_name 
                            event_rule_name = event.get('event_name');
                            
                            logger.info(f"          Event scope: {event_scope}, trigger type: {trigger_type}, event name: {event_name}")
                            
                            rule_name = self.generate_rule_name(event_scope, trigger_type, metric_name, counter)
                            
                            # Get datalayer_event_name directly from the event, without fallback
                            event_datalayer_name = event.get('datalayer_event_name')
                            if event_datalayer_name is None:
                                logger.warning(f"Datalayer event name not found for metric: {metric_name}, event: {event.get('event_name')}. Setting eventKey to empty string.")
                                event_datalayer_name = "" # Ensure it's an empty string if original was null

                            event_key = event_datalayer_name # event_key will now be exactly datalayer_event_name or an empty string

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
                                "event_name": event_rule_name,
                                "event_key": event_key, # This will be the datalayer_event_name or an empty string
                                "event_datalayer_name": event_datalayer_name, # Add this to the rule object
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

    @staticmethod
    def _platform_headers(
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        accept: str = "application/json",
        content_type: str = "application/json",
    ) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {access_token}",
            "x-api-key": (credentials.api_key or "").strip(),
            "x-gw-ims-org-id": (credentials.ims_org or "").strip(),
            "x-sandbox-name": sandbox_name,
            "Accept": accept,
            "Content-Type": content_type,
        }

    async def get_aep_tenant_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
    ) -> str:
        """Retrieve tenant namespace from Schema Registry stats endpoint."""
        url = "https://platform.adobe.io/data/foundation/schemaregistry/stats"
        headers = self._platform_headers(access_token, credentials, sandbox_name)

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to retrieve tenant ID: {response.text}",
            )

        payload = response.json() if response.text else {}
        tenant_id = (
            payload.get("tenantId")
            or payload.get("tenantID")
            or payload.get("tenant")
        )
        if not tenant_id:
            raise HTTPException(
                status_code=500,
                detail=f"Tenant ID not found in response: {payload}",
            )
        return str(tenant_id)

    async def create_aep_datatype(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        title: str,
        properties: Dict[str, Any],
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/datatypes"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "meta:resourceType": "datatypes",
            "version": "1.0",
            "title": title,
            "type": "object",
            "description": "",
            "properties": properties,
            "meta:xdmType": "object",
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        # Idempotency: Schema Registry enforces unique titles. If it already exists, reuse it.
        body_text = response.text or ""
        if response.status_code == 400 and ("Title not unique" in body_text or "must be unique" in body_text):
            # Error usually includes an existing datatype URL like:
            # https://ns.adobe.com/<tenant>/datatypes/<id>
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/datatypes/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Datatype title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create datatype '{title}': {body_text}",
        )

    async def create_aep_fieldgroup(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        tenant_id: str,
        datatype_refs: Dict[str, str],
        title: str,
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/fieldgroups"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        tenant_key = tenant_id.lstrip("_")

        tenant_props: Dict[str, Any] = {}
        if datatype_refs.get("form"):
            tenant_props["fillOutForm"] = {
                "type": "object",
                "title": "fillOutForm",
                "$ref": datatype_refs["form"],
            }
        if datatype_refs.get("search"):
            tenant_props["search"] = {
                "type": "object",
                "title": "search",
                "$ref": datatype_refs["search"],
            }
        if datatype_refs.get("webInteraction"):
            tenant_props["webInteraction"] = {
                "type": "object",
                "title": "webInteraction",
                "$ref": datatype_refs["webInteraction"],
            }

        payload = {
            "title": title,
            "description": title,
            "type": "object",
            "meta:intendedToExtend": ["https://ns.adobe.com/xdm/context/experienceevent"],
            "definitions": {
                "property": {
                    "properties": {
                        f"_{tenant_key}": {
                            "type": "object",
                            "properties": tenant_props,
                        }
                    }
                }
            },
            "allOf": [{"$ref": "#/definitions/property"}],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        body_text = response.text or ""
        if response.status_code == 400 and ("Title not unique" in body_text or "must be unique" in body_text):
            # Field groups are also called "mixins" in Schema Registry and show up as:
            # https://ns.adobe.com/<tenant>/mixins/<id>
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/mixins/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Field group title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create field group: {body_text}",
        )

    async def create_aep_web_event_schema(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        title: str,
        fieldgroup_ref: str,
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/schemas"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "meta:resourceType": "schemas",
            "title": title,
            "type": "object",
            "description": "",
            "allOf": [
                {
                    "$ref": "https://ns.adobe.com/xdm/context/experienceevent",
                    "type": "object",
                    "meta:xdmType": "object",
                },
                {
                    "$ref": "https://ns.adobe.com/experience/aep-web-sdk-experienceevent",
                    "type": "object",
                    "meta:xdmType": "object",
                },
                {
                    "$ref": "https://ns.adobe.com/xdm/mixins/events/formfilledout",
                    "type": "object",
                    "meta:xdmType": "object",
                },
                {
                    "$ref": "https://ns.adobe.com/xdm/context/experienceevent-search",
                    "type": "object",
                    "meta:xdmType": "object",
                },
                {
                    "$ref": fieldgroup_ref,
                    "type": "object",
                    "meta:xdmType": "object",
                },
            ],
            "meta:extensible": False,
            "meta:abstract": False,
            "meta:extends": [
                "https://ns.adobe.com/xdm/data/time-series",
                "https://ns.adobe.com/xdm/context/experienceevent",
                "https://ns.adobe.com/experience/aep-web-sdk-experienceevent",
                "https://ns.adobe.com/xdm/context/experienceevent-consumer",
            ],
            "meta:xdmType": "object",
            "meta:class": "https://ns.adobe.com/xdm/context/experienceevent",
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        body_text = response.text or ""
        if response.status_code == 400 and ("Title not unique" in body_text or "must be unique" in body_text):
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/schemas/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Schema title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create web event schema: {body_text}",
        )

    async def create_aep_web_event_dataset(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        name: str,
        schema_id: str,
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/catalog/dataSet"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "name": name,
            "schemaRef": {
                "id": schema_id,
                "contentType": "application/vnd.adobe.xed-full-notext+json; version=1",
            },
            "fileDescription": {
                "persisted": True,
                "containerFormat": "parquet",
                "format": "parquet",
            },
            "enableErrorDiagnostics": True,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code not in [200, 201]:
            body_text = response.text or ""
            # Best-effort idempotency: if dataset already exists, try to extract its ID from error payload.
            if response.status_code in [400, 409] and ("already exists" in body_text.lower() or "exists" in body_text.lower()):
                # Sometimes errors include dataset id or a URL containing /dataSet/<id>
                m = re.search(r"/dataSet/([a-zA-Z0-9_-]+)", body_text)
                if m:
                    dataset_id = m.group(1)
                    logger.info("Dataset already exists; reusing id: %s", dataset_id)
                    return {"id": dataset_id, "reused": True, "name": name}
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to create web event dataset: {body_text}",
            )

        data = response.json()
        # Adobe Catalog sometimes returns an array; normalize to an object
        if isinstance(data, list):
            return {"data": data}
        return data
    
    async def get_property_by_name(self, access_token: str, credentials: AdobeCredentials,
                                   property_name: str) -> Optional[Dict[str, Any]]:
        """Fetch an existing Adobe Launch property by name (for 409 reuse)."""
        url = f"{self.base_url}/companies/{credentials.company_id}/properties"
        # Normalize credentials to avoid whitespace issues in HTTP headers
        api_key = (credentials.api_key or "").strip()
        ims_org = (credentials.ims_org or "").strip()

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Try with filter first; fallback to listing all and finding by name
            for use_filter in (True, False):
                params = {"filter[name]": property_name} if use_filter else None
                response = await client.get(url, params=params, headers=headers)
                if response.status_code != 200:
                    logger.warning(f"List properties returned {response.status_code}: {response.text}")
                    continue
                data = response.json()
                items = data.get("data") or []
                for item in items:
                    if item.get("attributes", {}).get("name") == property_name:
                        return {"data": item}
            return None

    async def create_property(self, access_token: str, credentials: AdobeCredentials,
                            property_name: str, domain: str) -> Dict[str, Any]:
        """Create Adobe Launch property, or return existing property if it already exists (409)."""
        url = f"{self.base_url}/companies/{credentials.company_id}/properties"
        
        # Clean the domain using utility method
        clean_domain = self.clean_domain(domain)
        
        api_key = (credentials.api_key or "").strip()
        ims_org = (credentials.ims_org or "").strip()

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org,
        }
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [clean_domain],
                    "platform": "web"
                },
                "type": "properties"
            }
        }
        
        # Log the request details for debugging
        logger.info(f"Creating property: {property_name} for domain: {clean_domain} (original: {domain})")
        logger.info(f"Company ID: {credentials.company_id}")
        logger.info(f"IMS Org: {ims_org}")
        logger.info(f"API Key: {api_key[:10]}...")
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                
                logger.info(f"Property creation response status: {response.status_code}")
                
                if response.status_code not in [200, 201]:
                    error_detail = response.text
                    logger.error(f"Property creation failed with status {response.status_code}: {error_detail}")
                    
                    if response.status_code == 401:
                        raise HTTPException(status_code=401, detail="Authentication failed. Please check your credentials.")
                    elif response.status_code == 403:
                        raise HTTPException(status_code=403, detail="Access denied. Please check your permissions.")
                    elif response.status_code == 404:
                        raise HTTPException(status_code=404, detail=f"Company ID '{credentials.company_id}' not found.")
                    elif response.status_code == 409:
                        # Property already exists: fetch and return it so deployment can continue
                        existing = await self.get_property_by_name(access_token, credentials, property_name)
                        if existing:
                            logger.info(f" Using existing property: {existing.get('data', {}).get('id', 'unknown')}")
                            return existing
                        raise HTTPException(status_code=409, detail=f"Property '{property_name}' already exists.")
                    else:
                        raise HTTPException(status_code=400, detail=f"Property creation failed: {error_detail}")
                
                result = response.json()
                logger.info(f" Property created successfully: {result.get('data', {}).get('id', 'unknown')}")
                return result
                
            except httpx.TimeoutException:
                logger.error("Property creation request timed out")
                raise HTTPException(status_code=408, detail="Property creation request timed out")
            except httpx.RequestError as e:
                logger.error(f"Network error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Network error: {str(e)}")
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Unexpected error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")
    
    async def create_extensions(self, access_token: str, credentials: AdobeCredentials, 
                              property_id: str, report_suite_dev: str = None, 
                              report_suite_staging: str = None, 
                              report_suite_prod: str = None) -> List[Dict[str, Any]]:
        """Create required extensions"""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        
        api_key = (credentials.api_key or "").strip()
        ims_org = (credentials.ims_org or "").strip()

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org,
        }
        
        dev_suite = (report_suite_dev or "").strip()
        staging_suite = (report_suite_staging or "").strip()
        prod_suite = (report_suite_prod or "").strip()
        all_report_suites_missing = not dev_suite and not staging_suite and not prod_suite
        partial_report_suites = (
            bool(dev_suite or staging_suite or prod_suite)
            and not (dev_suite and staging_suite and prod_suite)
        )

        # Reject mixed input: either all three report suites or none (AEP / Web SDK uses none)
        if partial_report_suites:
            missing_suites = []
            if not dev_suite:
                missing_suites.append("Development")
            if not staging_suite:
                missing_suites.append("Staging")
            if not prod_suite:
                missing_suites.append("Production")
            error_msg = (
                f"Missing required report suite(s): {', '.join(missing_suites)}. "
                "Provide all three environments or leave all empty for Web SDK."
            )
            logger.error(f"❌ {error_msg}")
            raise ValueError(error_msg)

        analytics_extension = {
            "name": "adobe-analytics",
            "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
            "extension_package_id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
            "settings": json.dumps({
                "libraryCode": {
                    "type": "managed",
                    "company": "xerago1",
                    "accounts": {
                        "production": [prod_suite],
                        "development": [dev_suite],
                        "staging": [staging_suite]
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
        }
        common_plugins_and_data_layer = [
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

        if all_report_suites_missing:
            logger.info(
                "No report suite IDs provided; skipping Adobe Analytics extension (Web SDK / AEP path)."
            )
            extensions_config = list(common_plugins_and_data_layer)
        else:
            logger.info("Creating extensions with user-provided report suites:")
            logger.info(f"   Development: {dev_suite}")
            logger.info(f"   Staging: {staging_suite}")
            logger.info(f"   Production: {prod_suite}")
            extensions_config = [analytics_extension] + common_plugins_and_data_layer
        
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

    async def list_property_extensions(self, access_token: str, credentials: AdobeCredentials,
                                       property_id: str) -> List[Dict[str, Any]]:
        """List all extensions installed on a property (for reusing when 'already installed')."""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                logger.warning(f"List extensions returned {response.status_code}: {response.text}")
                return []
            data = response.json()
            return data.get("data") or []
    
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
                         rules: List[Dict[str, Any]], domain: str,
                         data_elements_map: Dict[str, str]) -> List[Dict[str, Any]]:
        """Create rules in Adobe Launch"""
        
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
            logger.error("Create Rules failed: No client-data-layer extension found in extension_ids.")
            logger.error(f"Available extension names: {available_extensions}")
            logger.error(f"Checked for these possible names: {client_data_layer_names}")
            raise ValueError(f"Cannot create rules without the 'client-data-layer' extension. Available extensions: {available_extensions}")

        client_data_id = extension_ids[client_data_layer_key]
        logger.info(f" Found client data layer extension with name: '{client_data_layer_key}' and ID: {client_data_id}")
        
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
            global_rule = await self.create_global_page_view_rule(client, rule_url, component_url, headers, extension_ids, property_id, client_data_layer_key, "Global Page Load")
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
                        "relationships": {
                            "property": {
                                "data": {
                                    "id": property_id,
                                    "type": "properties"
                                }
                            }
                        },
                        "type": "rules"
                    }
                }
                
                rule_response = await client.post(rule_url, json=rule_payload, headers=headers)
                
                if rule_response.status_code not in [200, 201]:
                    logger.error(f"Failed to create rule {rule['name']}: {rule_response.text}")
                    continue
                
                rule_data = rule_response.json()["data"]
                rule_id = rule_data["id"]
                
                # Create rule components (event, conditions, actions) with domain
                await self.create_rule_components(client, component_url, headers, rule, rule_id, extension_ids, data_elements_map, domain, client_data_layer_key)
                
                created_rules.append(rule_data)
        
        return created_rules
    
    async def create_rule_components(self, client: httpx.AsyncClient, url: str, headers: Dict[str, str],
                                   rule: Dict[str, Any], rule_id: str,
                                   extension_ids: Dict[str, str], data_elements_map: Dict[str, str],
                                   domain: str = "demo.xerago.com", client_data_layer_key: str = "client-data-layer"):
        """Create rule components (events, conditions, actions) with proper order"""
        
        evar_settings = {} # Ensure evar_settings is initialized here unconditionally

        # Create event component based on trigger type
        event_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                    "name": rule["metric_name"], # Use dynamic metric_name for rule name
                    "settings": json.dumps({
                        "scope": "all",
                        "method": "specificEvent",
                        "eventKey": rule["event_datalayer_name"] # Use datalayer_event_name for rules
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
        
        # Create set variables action with proper eVars mapping (always included)
        # Map associated eVars for this rule
        if rule.get("associated_evars"):
            evars_list = []
            for evar_info in rule["associated_evars"]:
                evar_name_key = evar_info["name"]
                data_element_full_name = data_elements_map.get(evar_name_key)
                if data_element_full_name:
                    evars_list.append({
                        "name": evar_info["name"], # e.g., "eVar41" (the evar name)
                        "type": "value",
                        "value": f"%{data_element_full_name}%" # This should be the data element's full name, e.g., "%01|Global|FormName%"
                    })
                else:
                    logger.warning(f"Could not find full data element name for eVar: {evar_name_key}. Using eVar name as fallback.")
                    evars_list.append({
                        "name": evar_info["name"], # e.g., "eVar41" (the evar name)
                        "type": "value",
                        "value": f"%{evar_name_key}%" # Fallback to using the eVar name if full data element name not found
                    })
            if evars_list:
                evar_settings["eVars"] = evars_list
        
        # Add events - use the specific event from the rule with event ID
        if rule.get("event_name"):
            event_id = rule.get("event_id")
            metric_name = rule.get("metric_name") or rule.get("event_name")
            event_name = rule.get("event_name")

            if event_id:
                # Format as "eventXX: Metric Name"
                event_display_name = f"{event_name}: {metric_name}"
            else:
                # Fallback to just metric name if no event_id
                event_display_name = metric_name
            
            evar_settings["events"] = [{"name": event_display_name}]
        
        # Add page name for page load rules
        if rule["trigger_type"] == "pageload":
            evar_settings["pageName"] = f"{rule['metric_name']} Page"
        
        # Action payload for set variables action
        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::set-variables",
                    "name": "Set Variables",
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
        
        # Debugging: Log rule trigger type before action determination
        logger.info(f"Rule trigger type for action determination for rule '{rule['name']}': {rule['trigger_type']}")
        logger.info(f"Full rule object for action determination: {json.dumps(rule, indent=2)}")

        # Determine actions based on trigger type
        if rule["trigger_type"] == "pageload":
            # Create append to list action for page load rules
            append_list_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": "common-analytics-plugins::actions::initialize-apl",
                        "name": "append-to-list",
                        "order": 1,
                        "settings": json.dumps({"target": "digitalData.page.pageInfo.pageName", "separator": "|", "overwrite": False})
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
        else: # For non-page load rules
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

    async def create_environments(self, access_token: str, credentials: AdobeCredentials,
                                property_id: str) -> List[Dict[str, Any]]:
        """Create development, staging, and production environments and fetch complete details"""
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
                    env_creation_data = env_response.json()
                    env_id = env_creation_data["data"]["id"]
                    
                    # Fetch complete environment details including meta.script_sources
                    try:
                        detail_response = await client.get(f"{self.base_url}/environments/{env_id}", headers=headers)
                        if detail_response.status_code == 200:
                            complete_env_data = detail_response.json()
                            created_envs.append(complete_env_data)
                            logger.info(f" Environment {env_stage} created and details fetched with ID: {env_id}")
                        else:
                            # Fallback to creation response if details fetch fails
                            created_envs.append(env_creation_data)
                            logger.warning(f"⚠️ Environment {env_stage} created but details fetch failed: {detail_response.text}")
                    except Exception as e:
                        # Fallback to creation response if details fetch fails
                        created_envs.append(env_creation_data)
                        logger.warning(f"⚠️ Environment {env_stage} created but details fetch error: {str(e)}")
                else:
                    logger.error(f"❌ Failed to create {env_stage} environment: {env_response.text}")
            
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
            logger.info(f" Library '{library_name}' created successfully with ID: {library_data['data']['id']}")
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
            logger.info(f" Library {library_id} built successfully. CDN URL: {library_download_url}")
            return library_download_url

    def generate_environment_details(self, environments_result: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate environment details including head tag scripts and script sources"""
        environment_details = {
            "environments": [],
            "head_tag_scripts": {},
            "script_sources": {}
        }
        
        for env in environments_result:
            env_data = env["data"]
            env_id = env_data["id"]
            env_name = env_data["attributes"]["name"]
            env_stage = env_data["attributes"]["stage"]
            
            # Extract script sources from meta field (this is the key data we need!)
            meta_script_sources = []
            
            if "meta" in env and "script_sources" in env["meta"]:
                meta_script_sources = env["meta"]["script_sources"]
                logger.info(f" Found meta.script_sources for {env_stage}: {len(meta_script_sources)} sources")
            
            # Extract library information from attributes
            library_path = env_data["attributes"].get("library_path", "")
            library_name = env_data["attributes"].get("library_name", "")
            base_path = env_data["attributes"].get("path", "https://assets.adobedtm.com")
            
            # Extract library download URL if available from the environment response
            library_download_url = ""
            if "links" in env_data and "library_download" in env_data["links"]:
                library_download_url = env_data["links"]["library_download"]
            elif meta_script_sources:
                # Use the minified URL from meta.script_sources as the primary source
                library_download_url = meta_script_sources[0].get("minified", "")
            elif library_path and library_name and base_path:
                # Construct URL from library attributes
                library_download_url = f"{base_path}/{library_path}/{library_name}"
            
            environment_info = {
                "environment_id": env_id,
                "environment_name": env_name,
                "environment_stage": env_stage,
                "library_url": library_download_url,
                "library_path": library_path,
                "library_name": library_name,
                "base_path": base_path
            }
            
            environment_details["environments"].append(environment_info)
            
            # Store script sources by stage
            if meta_script_sources:
                environment_details["script_sources"][env_stage] = meta_script_sources
            
            # Generate head tag script for each environment
            if library_download_url:
                head_tag_script = f'<script src="{library_download_url}" async></script>'
            else:
                # Fallback head tag script pattern
                head_tag_script = f'<!-- Adobe Launch - {env_name} Environment -->\n<script src="https://assets.adobedtm.com/launch-{env_id}.min.js" async></script>'
            
            environment_details["head_tag_scripts"][env_stage] = head_tag_script
            
            logger.info(f" Environment {env_stage} details: URL={library_download_url}, Script Sources={len(meta_script_sources)}")
        
        return environment_details

    async def create_global_page_view_rule(self, client: httpx.AsyncClient, rule_url: str,
                                         component_url: str, headers: Dict[str, str],
                                         extension_ids: Dict[str, str], property_id: str,
                                         client_data_layer_key: str,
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
                "relationships": {
                    "property": {
                        "data": {
                            "id": property_id,
                            "type": "properties"
                        }
                    }
                },
                "type": "rules"
            }
        }
        
        logger.info(f"Sending global rule payload: {json.dumps(global_rule_payload, indent=2)}")
        rule_response = await client.post(rule_url, json=global_rule_payload, headers=headers)
        
        if rule_response.status_code not in [200, 201]:
            logger.error(f"Global rule creation failed with status {rule_response.status_code}: {rule_response.text}")
            return None
        
        rule_data = rule_response.json()["data"]
        global_rule_id = rule_data["id"]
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
        
        logger.info(f"Sending global rule event payload: {json.dumps(event_payload, indent=2)}")
        event_response = await client.post(component_url, json=event_payload, headers=headers)
        if event_response.status_code not in [200, 201]:
            logger.error(f"Global rule event creation failed with status {event_response.status_code}: {event_response.text}")
            return None # Return None if event creation fails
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
        
        logger.info(f"Sending global rule send beacon payload: {json.dumps(send_beacon_payload, indent=2)}")
        beacon_response = await client.post(component_url, json=send_beacon_payload, headers=headers)
        if beacon_response.status_code not in [200, 201]:
            logger.error(f"Global rule send beacon creation failed with status {beacon_response.status_code}: {beacon_response.text}")
            return None # Return None if beacon creation fails
        else:
            logger.info("Global rule send beacon component created successfully")
        
        # 3. Create Clear Variables Action
        clear_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::actions::clear-variables",
                    "name": "clear-variables",
                    "order": 1 # Changed order from 2 to 1 for global rule to be consistent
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
        
        logger.info(f"Sending global rule clear variables payload: {json.dumps(clear_vars_payload, indent=2)}")
        clear_response = await client.post(component_url, json=clear_vars_payload, headers=headers)
        if clear_response.status_code not in [200, 201]:
            logger.error(f"Global rule clear variables creation failed with status {clear_response.status_code}: {clear_response.text}")
            return None # Return None if clear variables creation fails
        else:
            logger.info("Global rule clear variables component created successfully")
        
        logger.info("Global Page View Rule Using API created successfully with all components")
        return rule_data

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


def _iter_nested_values(value: Any):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _iter_nested_values(v)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_nested_values(item)
    else:
        yield value


def _is_aep_websdk_flow(request: ImplementationRequest) -> bool:
    report_suites_provided = bool(
        (request.report_suite_dev or "").strip()
        or (request.report_suite_staging or "").strip()
        or (request.report_suite_prod or "").strip()
    )
    if report_suites_provided:
        return False

    flattened = " ".join(
        str(v).lower() for v in _iter_nested_values(request.xdr_config) if v is not None
    )
    if "aep_xdm_path" in flattened:
        return True
    return any(
        hint in flattened
        for hint in ["aep", "experience platform", "web sdk", "xdm", "websdk"]
    )


def _detect_aep_modules_from_goals(xdr_config: Dict[str, Any]) -> Dict[str, bool]:
    text = " ".join(
        str(v).lower() for v in _iter_nested_values(xdr_config.get("goals", [])) if v is not None
    )
    has_form = any(k in text for k in ["form", "filloutform", "abandonment", "validation"])
    has_search = any(k in text for k in ["search", "keyword", "withresult", "withoutresult", "resultclick"])
    has_web_interaction = any(k in text for k in ["internal campaign", "webinteraction", "slot", "cta", "region"])

    # Fallback to all modules if no clear hint is detected.
    if not (has_form or has_search or has_web_interaction):
        return {"form": True, "search": True, "webInteraction": True}
    return {"form": has_form, "search": has_search, "webInteraction": has_web_interaction}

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
                    step["started_at"] = datetime.now(timezone.utc).isoformat()
                elif status in [StepStatus.COMPLETED, StepStatus.ERROR]:
                    step["completed_at"] = datetime.now(timezone.utc).isoformat()
                
                if result:
                    step["result"] = result
                if error:
                    step["error"] = error
                
                # Update current step and overall status
                implementation_results["current_step"] = step_index + 1
                implementation_results["status"] = status.value
                
                # Add log entry
                log_entry = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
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
        config.updated_at = datetime.now(timezone.utc)
        
        # Commit changes
        db.add(config)
        db.commit()
        db.refresh(config)
        
        logger.info(f" Updated step {step_index} status to {status.value} for implementation {implementation_id}")
        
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

    # Initialize extension_ids here to ensure it's always defined
    extension_ids = {}

    use_aep_websdk_flow = _is_aep_websdk_flow(request)
    implementation_steps = (
        [
            ImplementationStep(id="auth", name="Authentication", description="Authenticate with Adobe IMS to get access token."),
            ImplementationStep(id="tenant_id", name="Retrieve Tenant ID", description="Retrieve AEP tenant ID from schema registry stats."),
            ImplementationStep(id="datatypes", name="Create Datatypes", description="Create AEP datatypes based on selected Define Goals modules."),
            ImplementationStep(id="fieldgroup", name="Create Field Group", description="Create a tenant field group using selected datatype references."),
            ImplementationStep(id="schema", name="Create Web Event Schema", description="Create Web Event Schema with standard and custom field group refs."),
            ImplementationStep(id="dataset", name="Create Web Event Dataset", description="Create dataset bound to the created Web Event Schema."),
        ]
        if use_aep_websdk_flow
        else [
            ImplementationStep(id="auth", name="Authentication", description="Authenticate with Adobe IMS to get access token."),
            ImplementationStep(id="property", name="Property Creation", description="Create a new Adobe Launch property for the project."),
            ImplementationStep(id="extensions", name="Extension Installation", description="Install required Adobe Launch extensions (Analytics, Plugins, Data Layer)."),
            ImplementationStep(id="data_elements", name="Data Element Creation", description="Create data elements based on the XDR configuration."),
            ImplementationStep(id="rules", name="Rule Creation", description="Create tracking rules and components from XDR business goals."),
            ImplementationStep(id="environments", name="Environment Setup", description="Set up development, staging, and production environments."),
        ]
    )

    try:
        skip_adobe_analytics = not (
            (request.report_suite_dev or "").strip()
            or (request.report_suite_staging or "").strip()
            or (request.report_suite_prod or "").strip()
        )

        # Initialize the progress in the database with all step definitions
        await update_step_status(db, config_id, implementation_id, -1, StepStatus.PENDING, initial_steps=implementation_steps)

        # Step 1: Authentication
        await update_step_status(db, config_id, implementation_id, 0, StepStatus.RUNNING)
        access_token = await autotag_service.authenticate(request.credentials)
        await update_step_status(db, config_id, implementation_id, 0, StepStatus.COMPLETED, {"access_token_retrieved": True})

        if use_aep_websdk_flow:
            config_data = autotag_service._get_config_data(request.xdr_config)
            sandbox_name = (
                str(config_data.get("x_sandbox_name") or "").strip()
                or str(config_data.get("sandbox_name") or "").strip()
                or env_aep_sandbox_name().strip()
                or "prod"
            )
            project_title = str(config_data.get("project_title") or "Project").strip()

            # Step 2: Tenant ID (skip sandbox-management read to avoid SMS-2010-403)
            await update_step_status(db, config_id, implementation_id, 1, StepStatus.RUNNING)
            tenant_id = await autotag_service.get_aep_tenant_id(
                access_token, request.credentials, sandbox_name
            )
            await update_step_status(
                db,
                config_id,
                implementation_id,
                1,
                StepStatus.COMPLETED,
                {"tenant_id": tenant_id, "sandbox_name": sandbox_name},
            )

            # Step 3: Datatypes based on goal selection
            await update_step_status(db, config_id, implementation_id, 2, StepStatus.RUNNING)
            selected_modules = _detect_aep_modules_from_goals(config_data)
            datatype_ids: Dict[str, str] = {}

            if selected_modules.get("form"):
                form_res = await autotag_service.create_aep_datatype(
                    access_token,
                    request.credentials,
                    sandbox_name,
                    f"{project_title} Form Details",
                    {
                        "formType": {"title": "formType", "description": "", "type": "string", "meta:xdmType": "string"},
                        "formLoad": {"title": "formLoad", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formStart": {"title": "formStart", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formComplete": {"title": "formComplete", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formStepsComplete": {"title": "formStepsComplete", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formAbandonment": {"title": "formAbandonment", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formCompletionTime": {"title": "formCompletionTime", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "formValidation": {"title": "formValidation", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "adandonmentFieldName": {"title": "adandonmentFieldName", "description": "", "type": "string", "meta:xdmType": "string"},
                        "errorMessage": {"title": "errorMessage", "description": "", "type": "string", "meta:xdmType": "string"},
                    },
                )
                datatype_ids["form"] = form_res.get("$id") or form_res.get("meta:altId")

            if selected_modules.get("search"):
                search_res = await autotag_service.create_aep_datatype(
                    access_token,
                    request.credentials,
                    sandbox_name,
                    f"{project_title} Search Details",
                    {
                        "withResult": {"title": "withResult", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "withOutResult": {"title": "withOutResult", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                        "resultClick": {"title": "resultClick", "description": "", "type": "object", "$ref": "https://ns.adobe.com/xdm/data/measure", "meta:xdmType": "object"},
                    },
                )
                datatype_ids["search"] = search_res.get("$id") or search_res.get("meta:altId")

            if selected_modules.get("webInteraction"):
                web_res = await autotag_service.create_aep_datatype(
                    access_token,
                    request.credentials,
                    sandbox_name,
                    f"{project_title} Web Interaction",
                    {
                        "slot": {"title": "slot", "description": "", "type": "string", "meta:xdmType": "string"},
                        "title": {"title": "title", "description": "", "type": "string", "meta:xdmType": "string"},
                    },
                )
                datatype_ids["webInteraction"] = web_res.get("$id") or web_res.get("meta:altId")

            await update_step_status(
                db,
                config_id,
                implementation_id,
                2,
                StepStatus.COMPLETED,
                {"selected_modules": selected_modules, "datatype_ids": datatype_ids},
            )

            # Step 4: Field Group
            await update_step_status(db, config_id, implementation_id, 3, StepStatus.RUNNING)
            fieldgroup = await autotag_service.create_aep_fieldgroup(
                access_token,
                request.credentials,
                sandbox_name,
                tenant_id,
                datatype_ids,
                f"{project_title} Implementation Details",
            )
            fieldgroup_id = fieldgroup.get("$id") or fieldgroup.get("meta:altId")
            await update_step_status(
                db,
                config_id,
                implementation_id,
                3,
                StepStatus.COMPLETED,
                {"fieldgroup_id": fieldgroup_id},
            )

            # Step 5: Web Event Schema
            await update_step_status(db, config_id, implementation_id, 4, StepStatus.RUNNING)
            schema = await autotag_service.create_aep_web_event_schema(
                access_token,
                request.credentials,
                sandbox_name,
                f"{project_title} Web Events Schema",
                fieldgroup_id,
            )
            schema_title = f"{project_title} Web Events Schema"
            schema_id = schema.get("$id") or schema.get("meta:altId")
            await update_step_status(
                db,
                config_id,
                implementation_id,
                4,
                StepStatus.COMPLETED,
                {"schema_id": schema_id, "schema_title": schema_title},
            )

            # Step 6: Dataset
            await update_step_status(db, config_id, implementation_id, 5, StepStatus.RUNNING)
            dataset = await autotag_service.create_aep_web_event_dataset(
                access_token,
                request.credentials,
                sandbox_name,
                f"{project_title} Web Event Dataset",
                schema_id,
            )
            dataset_name = f"{project_title} Web Event Dataset"
            dataset_id = ""
            if isinstance(dataset, dict):
                dataset_id = str(dataset.get("id") or dataset.get("@id") or "").strip()
                if not dataset_id and isinstance(dataset.get("data"), list) and dataset["data"]:
                    first = dataset["data"][0]
                    if isinstance(first, dict):
                        dataset_id = str(first.get("id") or first.get("@id") or "").strip()
            await update_step_status(
                db,
                config_id,
                implementation_id,
                5,
                StepStatus.COMPLETED,
                {"dataset_id": dataset_id, "dataset_name": dataset_name},
            )

            config = db.get(AutotagConfigureDB, config_id)
            if config:
                config.auto_tag_status = StepStatus.COMPLETED.value
                config.data_elements_count = 0
                config.rules_count = 0
                config.extensions_count = 0
                config.environments_created = 0
                config.completion_details = {
                    "flow": "aep_websdk",
                    "tenant_id": tenant_id,
                    "sandbox_name": sandbox_name,
                    "selected_modules": selected_modules,
                    "datatype_ids": datatype_ids,
                    "fieldgroup_id": fieldgroup_id,
                    "schema_id": schema_id,
                    "schema_title": schema_title,
                    "dataset_id": dataset_id,
                    "dataset_name": dataset_name,
                    "implementation_completed_at": datetime.now(timezone.utc).isoformat(),
                }
                config.updated_at = datetime.now(timezone.utc)
                db.add(config)
                db.commit()
            logger.info(f"AEP Web SDK implementation {implementation_id} completed successfully.")
            return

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
        extensions_result = await autotag_service.create_extensions(access_token, request.credentials, property_id, request.report_suite_dev, request.report_suite_staging, request.report_suite_prod)
        
        # Add this log to inspect the raw extensions_result
        logger.info(f"Raw extensions_result from create_extensions: {json.dumps(extensions_result, indent=2)}")

        extension_ids = {ext['data']['attributes']['name']: ext['data']['id'] for ext in extensions_result}
        
        # Debug logging: show what extension names were actually created
        logger.info(f"🔧 Extensions created with names: {list(extension_ids.keys())}")
        logger.info(f"🔧 Extension IDs mapping: {extension_ids}")
        
        core_extension = await autotag_service.get_core_extension(access_token, request.credentials, property_id)
        if core_extension:
            extension_ids['core'] = core_extension['id']
            
        # Ensure client-data-layer is consistently mapped by its canonical name
        client_data_layer_names = ['client-data-layer', 'Adobe Client Data Layer', 'Client Data Layer', 'gcoe-adobe-client-data-layer']
        found_client_data_layer_id = None
        for ext in extensions_result:
            ext_name = ext['data']['attributes']['name']
            ext_id = ext['data']['id']
            if ext_name in client_data_layer_names:
                found_client_data_layer_id = ext_id
                break
        
        if found_client_data_layer_id:
            extension_ids['client-data-layer'] = found_client_data_layer_id

        # If any required extensions are still missing (e.g. property already had them - "can only add once per property"),
        # fetch existing extensions from the property and fill extension_ids
        required_extensions_check = ["client-data-layer", "core", "common-analytics-plugins"]
        if not skip_adobe_analytics:
            required_extensions_check.insert(0, "adobe-analytics")
        missing = [ext for ext in required_extensions_check if not extension_ids.get(ext)]
        name_to_canonical = {
            "adobe-analytics": "adobe-analytics",
            "Adobe Analytics": "adobe-analytics",
            "client-data-layer": "client-data-layer",
            "Adobe Client Data Layer": "client-data-layer",
            "Client Data Layer": "client-data-layer",
            "gcoe-adobe-client-data-layer": "client-data-layer",
            "core": "core",
            "Core": "core",
            "common-analytics-plugins": "common-analytics-plugins",
            "Common Analytics Plugins": "common-analytics-plugins",
        }
        if missing:
            logger.info(f"🔧 Fetching existing extensions for property (missing: {missing})")
            existing_list = await autotag_service.list_property_extensions(access_token, request.credentials, property_id)
            for ext in existing_list:
                ext_id = ext.get("id")
                name = (ext.get("attributes") or {}).get("name") or ""
                if not ext_id or not name:
                    continue
                extension_ids[name] = ext_id
                canonical = name_to_canonical.get(name)
                if canonical and not extension_ids.get(canonical):
                    extension_ids[canonical] = ext_id
            logger.info(f"🔧 Extension IDs after merging existing: {extension_ids}")

        if not extension_ids.get('client-data-layer'):
            logger.error(f"Could not find ID for any of the client data layer extensions: {client_data_layer_names}")

        await update_step_status(db, config_id, implementation_id, 2, StepStatus.COMPLETED, {"extensions_created": len(extensions_result), "core_found": bool(core_extension), "extension_ids": extension_ids})

        # Step 4: Data Element Creation
        await update_step_status(db, config_id, implementation_id, 3, StepStatus.RUNNING)
        logger.info(f"Starting Data Element Creation for implementation {implementation_id}")
        data_elements_to_create = autotag_service.extract_data_elements(request.xdr_config)
        logger.info(f"Extracted {len(data_elements_to_create)} data elements for implementation {implementation_id}")

        # Create a map for quick lookup: evar_name -> full_data_element_name
        # The 'name' field in data_elements_to_create contains the full name like "01|Global|FormName"
        # The 'evar_name' is the friendly name like "eVar41"
        data_elements_map = {de["evar_name"]: de["name"] for de in data_elements_to_create if "evar_name" in de and "name" in de}
        logger.info(f"Generated data elements map: {data_elements_map}")

        if not data_elements_to_create:
            logger.warning(f"No data elements to create for implementation {implementation_id}. Skipping data element creation.")
        
        # Use the canonical 'client-data-layer' key to get the ID
        client_data_layer_id_for_data_elements = extension_ids.get('client-data-layer')
        if not client_data_layer_id_for_data_elements:
            logger.error("Cannot create data elements: client-data-layer extension ID not found.")
            raise HTTPException(status_code=500, detail="Client data layer extension not found for data element creation.")

        data_element_results = await autotag_service.create_data_elements(access_token, request.credentials, property_id, client_data_layer_id_for_data_elements, data_elements_to_create)
        logger.info(f"Finished Data Element Creation for implementation {implementation_id}. Created {len(data_element_results)} data elements.")
        await update_step_status(db, config_id, implementation_id, 3, StepStatus.COMPLETED, {"data_elements_created": len(data_element_results)})

        # Step 5: Rule Creation (Adobe Analytics actions require the Analytics extension)
        await update_step_status(db, config_id, implementation_id, 4, StepStatus.RUNNING)
        logger.info(f"Starting Rule Creation for implementation {implementation_id}")
        rules_to_create = autotag_service.extract_rules(request.xdr_config)
        logger.info(f"Extracted {len(rules_to_create)} rules for implementation {implementation_id}")
        if skip_adobe_analytics:
            logger.info(
                f"No report suite IDs; skipping Launch rule creation for implementation {implementation_id} (Web SDK path)."
            )
            rules_results = []
        else:
            if not rules_to_create:
                logger.warning(
                    f"No rules to create for implementation {implementation_id}; creating default global rule only."
                )
            rules_results = await autotag_service.create_rules(
                access_token, request.credentials, property_id, extension_ids, rules_to_create, domain, data_elements_map
            )
        logger.info(f"Finished Rule Creation for implementation {implementation_id}. Created {len(rules_results)} rules.")
        await update_step_status(db, config_id, implementation_id, 4, StepStatus.COMPLETED, {"rules_created": len(rules_results)})
        
        # Step 6: Create Environments
        await update_step_status(db, config_id, implementation_id, 5, StepStatus.RUNNING)
        environments_result = await autotag_service.create_environments(access_token, request.credentials, property_id)
        environment_details = autotag_service.generate_environment_details(environments_result)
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
                "implementation_completed_at": datetime.now(timezone.utc).isoformat()
            }
            config.updated_at = datetime.now(timezone.utc)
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
                    impl_results["steps"][failed_step_index]["completed_at"] = datetime.now(timezone.utc).isoformat()

            config.implementation_results = json.dumps(impl_results, default=str)

            config.updated_at = datetime.now(timezone.utc)
            db.add(config)
            db.commit()

        # Verify required extensions only for Launch/Adobe Analytics flow (not AEP Platform deploy)
        if _is_aep_websdk_flow(request):
            raise

        # Verify required extensions when the failure path still has extension_ids populated
        skip_aa_verify = not (
            (request.report_suite_dev or "").strip()
            or (request.report_suite_staging or "").strip()
            or (request.report_suite_prod or "").strip()
        )
        required_extensions = ["client-data-layer", "core", "common-analytics-plugins"]
        if not skip_aa_verify:
            required_extensions.insert(0, "adobe-analytics")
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
    
    logger.info("🚀 Starting Auto-Tag Implementation Service...")
    logger.info(f"🌐 Server: http://localhost:{PORT}")
    logger.info("📚 API Docs: http://localhost:8000/docs")
    
    uvicorn.run(
        "autotag_main:app", 
        host="0.0.0.0", 
        port=PORT,
        log_level="debug"
    ) 