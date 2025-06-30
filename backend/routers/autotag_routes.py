from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Body
from sqlmodel import Session, select, desc, text
from typing import List, Optional, Dict, Any
from database import get_db
from models import AutotagDB, ProjectDB, AutotagConfigureDB
from schemas import AutotagCreate, AutotagUpdate, Autotag
import httpx
import logging
from pydantic import BaseModel, Field
from datetime import datetime
import json
import asyncio
import time
import os
import re
import uuid

# Import from autotag_main for implementation
from autotag_main import ImplementationRequest, AdobeCredentials

# Define dynamic implementation request model
class DynamicImplementationRequest(BaseModel):
    """Dynamic implementation request supporting various data structures"""
    xdr_config: Dict[str, Any]
    credentials: Dict[str, Any]
    config_structure: Optional[str] = Field("auto", description="auto, nested, flat")
    credentials_structure: Optional[str] = Field("auto", description="auto, standard, custom")

# Simple data processor for dynamic structures
class SimpleDataProcessor:
    """Simplified data processor for dynamic structures"""
    
    @staticmethod
    def normalize_xdr_config(raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize XDR config from various structures"""
        # Check if root level has valid goals
        root_goals = raw_data.get('goals', [])
        has_root_goals = root_goals and len(root_goals) > 0
        
        # Check if details has valid goals
        details_goals = raw_data.get('details', {}).get('goals', []) if raw_data.get('details') else []
        has_details_goals = details_goals and len(details_goals) > 0
        
        # Prioritize root level goals if they exist and are not empty
        if has_root_goals:
            # Use root level config, but preserve any additional metadata from details
            config = raw_data.copy()
            if raw_data.get('details'):
                # Merge any additional fields from details that might be useful
                details_data = raw_data['details']
                for key, value in details_data.items():
                    if key not in config:  # Don't overwrite root level data
                        config[key] = value
            return config
        
        # If no root goals but details has goals, use details
        elif has_details_goals and 'details' in raw_data and isinstance(raw_data['details'], dict):
            config = raw_data['details']
            # Preserve top-level metadata
            config.update({
                'project_id': raw_data.get('project_id'),
                'created_date': raw_data.get('created_date'),
                'updated_date': raw_data.get('updated_date'),
                'project_title': raw_data.get('project_title', config.get('project_title')),
                'project_domain': raw_data.get('project_domain', config.get('project_domain')),
                'project_platform': raw_data.get('project_platform', config.get('project_platform'))
            })
            return config
        
        # Handle flat structure (direct config) or no goals found
        return raw_data
    
    @staticmethod
    def normalize_credentials(raw_data: Dict[str, Any]) -> AdobeCredentials:
        """Normalize credentials from various structures"""
        # Handle standard Adobe credentials structure
        if 'client_secret' in raw_data and 'api_key' in raw_data:
            return AdobeCredentials(
                client_secret=raw_data.get('client_secret', ''),
                api_key=raw_data.get('api_key', ''),
                ims_org=raw_data.get('ims_org', ''),
                technical_account_id=raw_data.get('technical_account_id', ''),
                ims=raw_data.get('ims', 'ims-na1.adobelogin.com'),
                scopes=raw_data.get('scopes', 'AdobeID,openid,read_organizations'),
                company_id=raw_data.get('company_id', '')
            )
        
        # Handle custom structure - try to map common fields
        return AdobeCredentials(
            client_secret=raw_data.get('client_secret', raw_data.get('secret', '')),
            api_key=raw_data.get('api_key', raw_data.get('client_id', '')),
            ims_org=raw_data.get('ims_org', raw_data.get('organization_id', '')),
            technical_account_id=raw_data.get('technical_account_id', raw_data.get('account_id', '')),
            ims=raw_data.get('ims', 'ims-na1.adobelogin.com'),
            scopes=raw_data.get('scopes', 'AdobeID,openid,read_organizations'),
            company_id=raw_data.get('company_id', '')
        )
    
    @staticmethod
    def detect_structure_type(data: Dict[str, Any]) -> str:
        """Detect the structure type of the data"""
        if 'details' in data and isinstance(data['details'], dict):
            return 'nested'
        elif 'client_secret' in data and 'api_key' in data:
            return 'standard'
        else:
            return 'flat'

# Create a global instance of the data processor
data_processor = SimpleDataProcessor()

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/autotag", tags=["Autotag Configuration"])

# OAuth request model
class OAuthRequest(BaseModel):
    client_id: str
    client_secret: str
    scope: str

# Property creation request model
class PropertyCreateRequest(BaseModel):
    company_id: str
    property_name: str
    domains: List[str]
    access_token: str
    client_id: str
    organization_id: str

# Extension creation request model
class ExtensionCreateRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str

class ReportSuites(BaseModel):
    development: str
    staging: str
    production: str

class AutotagProcess(BaseModel):
    property_id: str
    report_suites: ReportSuites
    analytics_extension_id: Optional[str]
    plugins_extension_id: Optional[str]
    datalayer_extension_id: Optional[str]

# New comprehensive extension creation request
class ComprehensiveExtensionRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str
    autotag_id: Optional[int] = None

# Extension response model
class ExtensionResult(BaseModel):
    extension_type: str
    extension_id: Optional[str] = None
    success: bool
    error_message: Optional[str] = None
    response_data: Optional[Dict] = None

class ComprehensiveExtensionResponse(BaseModel):
    property_id: str
    autotag_id: Optional[int] = None
    total_extensions: int
    successful_extensions: int
    failed_extensions: int
    results: List[ExtensionResult]
    session_data_stored: bool
    database_updated: bool

# Add these new models for background processing
class BackgroundExtensionRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str
    autotag_id: Optional[int] = None

class BackgroundExtensionResponse(BaseModel):
    task_id: str
    message: str
    autotag_id: Optional[int] = None

class ExtensionProgressUpdate(BaseModel):
    task_id: str
    current_step: int
    total_steps: int
    current_extension: str
    status: str
    analytics_extension_id: Optional[str] = None
    plugins_extension_id: Optional[str] = None
    datalayer_extension_id: Optional[str] = None
    error_message: Optional[str] = None

# Global dictionary to store background task progress
background_tasks_progress: Dict[str, Dict] = {}

# Extension configuration dictionary
EXTENSION_CONFIGS = {
    "adobe_analytics": {
        "name": "Adobe Analytics Extension",
        "package_id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
        "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config"
    },
    "common_analytics_plugins": {
        "name": "Common Analytics Plugins Extension", 
        "package_id": "EP88bc9a95368c457498f7139d263446ba",
        "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config"
    },
    "adobe_client_data_layer": {
        "name": "Adobe Client Data Layer Extension",
        "package_id": "EP6e4c031a8b7640d7ac3fab013fa28b17", 
        "delegate_descriptor_id": "adobe-client-data-layer::extensionConfiguration::config"
    }
}

@router.post("/oauth", response_model=Dict)
async def adobe_oauth_proxy(oauth_data: OAuthRequest):
    """Proxy for Adobe IMS OAuth authentication to avoid CORS issues"""
    try:
        # Adobe IMS OAuth URL
        oauth_url = f"https://ims-na1.adobelogin.com/ims/token/v2?grant_type=client_credentials&client_id={oauth_data.client_id}&client_secret={oauth_data.client_secret}&scope={oauth_data.scope}"
        
        headers = {
            'Cookie': 'ftrset=890; relay=96afdeb5-422f-4d5b-8a4e-6a9d6c0fac90'
        }
        
        logger.info(f"Making OAuth request to Adobe IMS for client_id: {oauth_data.client_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(oauth_url, headers=headers)
            
            if response.status_code == 200:
                oauth_response = response.json()
                logger.info("✅ Adobe OAuth successful")
                return {
                    "access_token": oauth_response.get("access_token"),
                    "token_type": oauth_response.get("token_type", "Bearer"),
                    "expires_in": oauth_response.get("expires_in"),
                    "message": "OAuth authentication successful"
                }
            else:
                error_text = response.text
                logger.error(f"❌ Adobe OAuth failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe OAuth failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe OAuth request timed out")
        raise HTTPException(status_code=408, detail="OAuth request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe OAuth: {str(e)}")
        raise HTTPException(status_code=500, detail=f"OAuth error: {str(e)}")

@router.post("/property", response_model=Dict)
async def adobe_property_proxy(property_data: PropertyCreateRequest):
    """Proxy for Adobe property creation to avoid CORS issues"""
    try:
        # Adobe Reactor API URL
        property_url = f"https://reactor.adobe.io/companies/{property_data.company_id}/properties"
        
        headers = {
            'Accept': 'application/vnd.api+json;revision=1',
            'Content-Type': 'application/vnd.api+json',
            'Authorization': property_data.access_token,
            'X-Api-Key': property_data.client_id,
            'X-Gw-Ims-Org-Id': property_data.organization_id
        }
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_data.property_name,
                    "domains": property_data.domains,
                    "platform": "web"
                },
                "type": "properties"
            }
        }
        
        logger.info(f"Creating property '{property_data.property_name}' for company {property_data.company_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(property_url, headers=headers, json=payload)
            
            if response.status_code in [200, 201]:
                property_response = response.json()
                property_id = property_response.get("data", {}).get("id")
                logger.info(f"✅ Property created successfully: {property_id}")
                return property_response
            else:
                error_text = response.text
                logger.error(f"❌ Adobe property creation failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Property creation failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe property creation request timed out")
        raise HTTPException(status_code=408, detail="Property creation request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe property creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Property creation error: {str(e)}")

@router.post("/extension", response_model=Dict)
async def adobe_extension_proxy(extension_data: ExtensionCreateRequest, db: Session = Depends(get_db)):
    """Proxy for Adobe extension creation to avoid CORS issues"""
    try:
        # Adobe Reactor API URL for extensions
        extension_url = f"https://reactor.adobe.io/properties/{extension_data.property_id}/extensions"
        
        headers = {
            'Accept': 'application/vnd.api+json;revision=1',
            'Content-Type': 'application/vnd.api+json',
            'Authorization': extension_data.access_token,
            'X-Api-Key': extension_data.client_id,
            'X-Gw-Ims-Org-Id': extension_data.organization_id
        }
        
        # Create settings with report suites
        settings = {
            "libraryCode": {
                "type": "managed",
                "company": "xerago1",
                "accounts": {
                    "production": [extension_data.report_suite_prod],
                    "development": [extension_data.report_suite_dev],
                    "staging": [extension_data.report_suite_staging]
                },
                "useActivityMap": True,
                "scopeTrackerGlobally": False
            },
            "trackerProperties": {
                "currencyCode": "USD",
                "trackInlineStats": True,
                "trackDownloadLinks": True,
                "trackExternalLinks": True,
                "linkDownloadFileTypes": [
                    "doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", 
                    "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", 
                    "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"
                ]
            },
            "orgId": extension_data.organization_id
        }
        
        payload = {
            "data": {
                "type": "extensions",
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
                    "revision": False,
                    "settings": json.dumps(settings)
                },
                "relationships": {
                    "extension_package": {
                        "data": {
                            "id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
                            "type": "extension_packages"
                        }
                    }
                }
            }
        }
        
        logger.info(f"Creating extension for property {extension_data.property_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(extension_url, headers=headers, json=payload)
            
            if response.status_code in [200, 201]:
                extension_response = response.json()
                extension_id = extension_response.get("data", {}).get("id")
                logger.info(f"✅ Extension created successfully: {extension_id}")
                
                # Find and update the autotag configuration with this property ID
                if extension_id:
                    try:
                        # Find autotag config with this property ID
                        autotag_config = db.exec(
                            select(AutotagDB).where(
                                AutotagDB.property_id == extension_data.property_id,
                                AutotagDB.is_active == True
                            )
                        ).first()
                        
                        if autotag_config:
                            # Store the extension ID in a new column or in an existing JSON field
                            # For now, we'll just log it since we don't have an extension_id column
                            logger.info(f"Found autotag config for property {extension_data.property_id}: {autotag_config.id}")
                            logger.info(f"Storing extension ID {extension_id} in the database")
                            
                            # Update the extension_id field in the database
                            autotag_config.analytics_extension_id = extension_id
                            db.add(autotag_config)
                            db.commit()
                            logger.info(f"✅ Successfully stored extension ID in database")
                    except Exception as db_error:
                        logger.error(f"Error updating autotag config with extension ID: {str(db_error)}")
                
                return {
                    "success": True,
                    "extension_id": extension_id,
                    "property_id": extension_data.property_id,
                    "data": extension_response
                }
            else:
                error_text = response.text
                logger.error(f"❌ Adobe extension creation failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Extension creation failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe extension creation request timed out")
        raise HTTPException(status_code=408, detail="Extension creation request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe extension creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Extension creation error: {str(e)}")

@router.post("/", response_model=Dict)
async def create_autotag_config(autotag_data: Dict, db: Session = Depends(get_db)):
    """Create a new autotag configuration for a project"""
    try:
        # Check if project exists
        project_id = autotag_data.get("project_id")
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Validate property ID
        property_id = autotag_data.get("property_id")
        if not property_id:
            raise HTTPException(status_code=400, detail="Property ID is required")
            
        logger.info(f"Creating autotag configuration with property ID: {property_id}")
        
        # Ensure name field always has a value
        if "name" not in autotag_data or autotag_data["name"] is None:
            autotag_data["name"] = f"Auto-Tag Configuration for Project {project_id}"
        
        # Log the incoming data
        logger.info(f"Creating autotag configuration with data: {autotag_data}")
        
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Check if autotag config already exists for this project
        existing_config = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == project_id,
                AutotagDB.is_active == True
            )
        ).first()
        
        if existing_config:
            # Update existing configuration
            logger.info(f"Updating existing autotag configuration for project {project_id}")
            
            try:
                # Update with new schema fields if they exist in the model
                if hasattr(existing_config, "name"):
                    existing_config.name = autotag_data.get("name", f"Auto-Tag Configuration for Project {project_id}")
                if hasattr(existing_config, "description"):
                    existing_config.description = autotag_data.get("description")
                if hasattr(existing_config, "property_id"):
                    existing_config.property_id = property_id
                if hasattr(existing_config, "company_id"):
                    existing_config.company_id = autotag_data.get("company_id")
                if hasattr(existing_config, "analytics_extension_id"):
                    existing_config.analytics_extension_id = autotag_data.get("analytics_extension_id")
                
                # Try to update old fields if they exist in the model
                if hasattr(existing_config, "ims"):
                    existing_config.ims = autotag_data.get("ims", "")
                if hasattr(existing_config, "client_id"):
                    existing_config.client_id = autotag_data.get("client_id", "")
                if hasattr(existing_config, "client_secret"):
                    existing_config.client_secret = autotag_data.get("client_secret", "")
                if hasattr(existing_config, "scopes"):
                    existing_config.scopes = autotag_data.get("scopes", "")
                if hasattr(existing_config, "report_suite_dev"):
                    existing_config.report_suite_dev = autotag_data.get("report_suite_dev", "")
                if hasattr(existing_config, "report_suite_staging"):
                    existing_config.report_suite_staging = autotag_data.get("report_suite_staging", "")
                if hasattr(existing_config, "report_suite_prod"):
                    existing_config.report_suite_prod = autotag_data.get("report_suite_prod", "")
                
                # Update timestamps
                if hasattr(existing_config, "updated_at"):
                    existing_config.updated_at = datetime.utcnow()
                elif hasattr(existing_config, "updated_date"):
                    existing_config.updated_date = datetime.utcnow()
                
                db.add(existing_config)
                db.commit()
                db.refresh(existing_config)
                
                logger.info(f"✅ Updated autotag configuration with property ID: {property_id}")
                
                # Create a response with all available fields
                response_data = {
                    "id": existing_config.id,
                    "project_id": existing_config.project_id,
                    "property_id": existing_config.property_id,  # Ensure property_id is in response
                    "message": "Autotag configuration updated successfully"
                }
                
                # Add fields that exist
                for field in ["company_id", "analytics_extension_id", "name", "description", 
                             "ims", "client_id", "report_suite_dev", "report_suite_staging", "report_suite_prod"]:
                    if hasattr(existing_config, field):
                        response_data[field] = getattr(existing_config, field)
                
                return response_data
            except Exception as update_error:
                logger.error(f"Error updating autotag config: {str(update_error)}")
                db.rollback()
                raise HTTPException(status_code=500, detail=f"Error updating autotag configuration: {str(update_error)}")
        else:
            # Create new configuration
            logger.info(f"Creating new autotag configuration for project {project_id}")
            
            try:
                # Create new autotag configuration
                new_config = AutotagDB(
                    project_id=project_id,
                    property_id=property_id,
                    name=autotag_data.get("name", f"Auto-Tag Configuration for Project {project_id}"),
                    description=autotag_data.get("description"),
                    company_id=autotag_data.get("company_id"),
                    ims=autotag_data.get("ims"),
                    client_id=autotag_data.get("client_id"),
                    client_secret=autotag_data.get("client_secret"),
                    scopes=autotag_data.get("scopes"),
                    report_suite_dev=autotag_data.get("report_suite_dev"),
                    report_suite_staging=autotag_data.get("report_suite_staging"),
                    report_suite_prod=autotag_data.get("report_suite_prod"),
                    is_active=True
                )
                
                db.add(new_config)
                db.commit()
                db.refresh(new_config)
                
                logger.info(f"✅ Created new autotag configuration with property ID: {property_id}")
                
                # Create response with all the data
                response_data = {
                    "id": new_config.id,
                    "project_id": project_id,
                    "property_id": property_id,  # Ensure property_id is in response
                    "message": "Autotag configuration created successfully"
                }
                
                # Add all other fields from the config
                for field in ["company_id", "analytics_extension_id", "name", "description", 
                            "ims", "client_id", "report_suite_dev", "report_suite_staging", "report_suite_prod"]:
                    if hasattr(new_config, field):
                        response_data[field] = getattr(new_config, field)
                
                return response_data
                
            except Exception as create_error:
                logger.error(f"Error creating autotag config: {str(create_error)}")
                db.rollback()
                raise HTTPException(status_code=500, detail=f"Error creating autotag configuration: {str(create_error)}")
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in create_autotag_config: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating autotag configuration: {str(e)}")

@router.post("/create-with-property", response_model=Autotag)
def create_autotag_with_property_update(
    autotag_data: AutotagCreate,
    db: Session = Depends(get_db)
):
    """Create autotag configuration and ensure property_id is properly saved"""
    try:
        logger.info(f"Creating autotag configuration with property update")
        logger.info(f"Project ID: {autotag_data.project_id}")
        logger.info(f"Property ID: {autotag_data.property_id}")
        logger.info(f"Company ID: {autotag_data.company_id}")
        
        # Check if project exists
        if autotag_data.project_id:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                logger.error(f"Project {autotag_data.project_id} not found")
                raise HTTPException(status_code=404, detail="Project not found")
            logger.info(f"Project found: {project.project_name or 'Unnamed Project'}")
        
        # Check if autotag config already exists for this project
        existing_autotag = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == autotag_data.project_id,
                AutotagDB.is_active == True
            )
        ).first()
        
        if existing_autotag:
            logger.info(f"Updating existing autotag configuration: {existing_autotag.id}")
            # Update existing configuration with new property_id
            for field, value in autotag_data.dict(exclude_unset=True).items():
                setattr(existing_autotag, field, value)
            existing_autotag.updated_at = datetime.utcnow()
            
            db.add(existing_autotag)
            db.commit()
            db.refresh(existing_autotag)
            
            logger.info(f"✅ Autotag configuration updated with ID: {existing_autotag.id}")
            logger.info(f"✅ Property ID updated: {existing_autotag.property_id}")
            
            return existing_autotag
        else:
            logger.info("Creating new autotag configuration")
            # Create new autotag configuration
            db_autotag = AutotagDB(**autotag_data.dict())
            db.add(db_autotag)
            db.commit()
            db.refresh(db_autotag)
            
            logger.info(f"✅ New autotag configuration created with ID: {db_autotag.id}")
            logger.info(f"✅ Property ID saved: {db_autotag.property_id}")
            
            return db_autotag
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Error creating/updating autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating/updating autotag configuration: {str(e)}")

@router.get("/", response_model=List[Autotag])
def get_autotag_configs(
    project_id: Optional[int] = Query(None, description="Filter by project ID"),
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return"),
    db: Session = Depends(get_db)
):
    """Get autotag configurations with optional filtering"""
    try:
        statement = select(AutotagDB)
        
        # Apply filters
        if project_id is not None:
            statement = statement.where(AutotagDB.project_id == project_id)
        if is_active is not None:
            statement = statement.where(AutotagDB.is_active == is_active)
        
        # Apply pagination and ordering
        statement = statement.order_by(desc(AutotagDB.created_at)).offset(skip).limit(limit)
        
        autotag_configs = db.exec(statement).all()
        return autotag_configs
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configurations: {str(e)}")

@router.get("/{autotag_id}", response_model=Autotag)
def get_autotag_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get a specific autotag configuration by ID"""
    autotag = db.get(AutotagDB, autotag_id)
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")
    return autotag

@router.put("/{autotag_id}", response_model=Autotag)
def update_autotag_config(
    autotag_id: int,
    autotag_data: AutotagUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Check if project exists if project_id is being updated
        if autotag_data.project_id is not None:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
        
        # Update fields
        update_data = autotag_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(autotag, field, value)
        
        # Update the updated_at
        from datetime import datetime
        autotag.updated_at = datetime.utcnow()
        
        db.add(autotag)
        db.commit()
        db.refresh(autotag)
        
        return autotag
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating autotag configuration: {str(e)}")

@router.delete("/{autotag_id}")
def delete_autotag_config(autotag_id: int, db: Session = Depends(get_db)):
    """Delete an autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        db.delete(autotag)
        db.commit()
        
        return {"message": "Autotag configuration deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting autotag configuration: {str(e)}")

@router.get("/project/{project_id}", response_model=List[Autotag])
def get_autotag_configs_by_project(
    project_id: int,
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    db: Session = Depends(get_db)
):
    """Get all autotag configurations for a specific project"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        statement = select(AutotagDB).where(AutotagDB.project_id == project_id)
        
        if is_active is not None:
            statement = statement.where(AutotagDB.is_active == is_active)
        
        statement = statement.order_by(desc(AutotagDB.created_at))
        
        autotag_configs = db.exec(statement).all()
        return autotag_configs 
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configurations for project: {str(e)}")

@router.patch("/{autotag_id}/status")
def update_autotag_status(
    autotag_id: int,
    is_active: bool,
    db: Session = Depends(get_db)
):
    """Update the active status of an autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        autotag.is_active = is_active
        
        # Update the updated_at
        from datetime import datetime
        autotag.updated_at = datetime.utcnow()
        
        db.add(autotag)
        db.commit()
        db.refresh(autotag)
        
        return {
            "message": f"Autotag configuration {'activated' if is_active else 'deactivated'} successfully",
            "autotag_id": autotag_id,
            "is_active": is_active
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating autotag status: {str(e)}")

@router.get("/stats/summary", response_model=Dict)
def get_autotag_stats(db: Session = Depends(get_db)):
    """Get summary statistics for autotag configurations"""
    try:
        total_statement = select(AutotagDB)
        active_statement = select(AutotagDB).where(AutotagDB.is_active == True)
        inactive_statement = select(AutotagDB).where(AutotagDB.is_active == False)
        
        total_count = len(db.exec(total_statement).all())
        active_count = len(db.exec(active_statement).all())
        inactive_count = len(db.exec(inactive_statement).all())
        
        # Get project counts
        project_statement = select(AutotagDB.project_id).distinct()
        unique_projects = len(db.exec(project_statement).all())
        
        return {
            "total_configurations": total_count,
            "active_configurations": active_count,
            "inactive_configurations": inactive_count,
            "projects_with_autotag": unique_projects,
            "stats": {
                "active_percentage": round((active_count / total_count * 100) if total_count > 0 else 0, 2),
                "inactive_percentage": round((inactive_count / total_count * 100) if total_count > 0 else 0, 2)
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag statistics: {str(e)}")

@router.get("/{autotag_id}/adobe-config", response_model=Dict)
def get_autotag_adobe_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get Adobe-specific configuration for an autotag setup"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Return Adobe-specific configuration that can be used with Adobe AEP APIs
        adobe_config = {
            "ims": autotag.ims,
            "client_id": autotag.client_id,
            "scopes": autotag.scopes.split(",") if autotag.scopes else [],
            "company_id": autotag.company_id,
            "property_id": autotag.property_id,
            "report_suites": {
                "development": autotag.report_suite_dev,
                "staging": autotag.report_suite_staging,
                "production": autotag.report_suite_prod
            },
            "is_active": autotag.is_active,
            "project_id": autotag.project_id
        }
        
        return {
            "autotag_id": autotag_id,
            "adobe_configuration": adobe_config,
            "ready_for_adobe_integration": autotag.is_active and all([
                autotag.ims,
                autotag.client_id,
                autotag.client_secret,
                autotag.company_id,
                autotag.property_id
            ])
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving Adobe configuration: {str(e)}")

@router.get("/{autotag_id}/process", response_model=Dict)
def get_autotag_process_status(
    autotag_id: int,
    db: Session = Depends(get_db)
):
    """Get the current status of the auto-tag process for a specific configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # In a real implementation, you would check the actual status from a job queue or database
        # For now, we'll return a mock status
        import random
        
        # Generate a random progress percentage between 0 and 100
        progress = random.randint(0, 100)
        
        # Determine which steps are completed based on the progress
        steps_completed = {
            "property_created": progress >= 25,
            "extension_created": progress >= 50,
            "data_element_created": progress >= 75,
            "rules_created": progress >= 100
        }
        
        # Mock extension ID - in a real implementation, this would be retrieved from the database
        # For this example, we'll generate a mock extension ID when the extension is created
        extension_id = None
        if steps_completed["extension_created"]:
            # Use the actual extension_id from the database if available
            if autotag.analytics_extension_id:
                extension_id = autotag.analytics_extension_id
            else:
                extension_id = f"EX{autotag.property_id.replace('PR', '')}" if autotag.property_id else None
        
        # Generate some mock logs
        logs = [
            {"timestamp": "10:54:47", "level": "INFO", "message": f"Initializing Auto-Tag for project {autotag.project_id}..."},
            {"timestamp": "10:54:48", "level": "DEBUG", "message": "Analyzing website structure..."},
            {"timestamp": "10:54:50", "level": "SUCCESS", "message": "Identified 5 key elements for tagging."},
            {"timestamp": "10:54:51", "level": "INFO", "message": "Generating tag configuration based on XDR goals."}
        ]
        
        if steps_completed["property_created"]:
            logs.append({"timestamp": "10:55:02", "level": "SUCCESS", "message": f"Created property {autotag.property_id}"})
        
        if steps_completed["extension_created"]:
            logs.append({"timestamp": "10:55:15", "level": "SUCCESS", "message": f"Created extensions for property {autotag.property_id} with ID {extension_id}"})
        
        if steps_completed["data_element_created"]:
            logs.append({"timestamp": "10:55:30", "level": "SUCCESS", "message": "Created data elements for tracking"})
        
        if steps_completed["rules_created"]:
            logs.append({"timestamp": "10:55:45", "level": "SUCCESS", "message": "Created rules for event tracking"})
            logs.append({"timestamp": "10:56:00", "level": "INFO", "message": "Auto-Tag process completed successfully"})
        
        return {
            "autotag_id": autotag_id,
            "project_id": autotag.project_id,
            "status": "completed" if progress == 100 else "in_progress",
            "progress": progress,
            "steps": steps_completed,
            "logs": logs,
            "property_id": autotag.property_id,
            "company_id": autotag.company_id,
            "extension_id": extension_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag process status: {str(e)}")

@router.post("/{autotag_id}/process")
async def start_autotag_process(
    autotag_id: int,
    process_data: AutotagProcess,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    # Get the autotag configuration
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    # Store the process data in the database
    autotag.property_id = process_data.property_id
    autotag.report_suites = json.dumps({
        "development": process_data.report_suites.development,
        "staging": process_data.report_suites.staging,
        "production": process_data.report_suites.production
    })
    autotag.status = "running"
    autotag.progress = 0
    autotag.updated_at = datetime.utcnow()
    
    try:
        db.commit()
        return {"status": "started", "message": "Autotag process started successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.patch("/autotag/{autotag_id}")
async def update_extension_ids(
    autotag_id: int,
    extension_data: AutotagProcess,
    db: Session = Depends(get_db)
):
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    # Update extension IDs
    if extension_data.analytics_extension_id:
        autotag.analytics_extension_id = extension_data.analytics_extension_id
    if extension_data.plugins_extension_id:
        autotag.plugins_extension_id = extension_data.plugins_extension_id
    if extension_data.datalayer_extension_id:
        autotag.datalayer_extension_id = extension_data.datalayer_extension_id

    autotag.updated_at = datetime.utcnow()
    
    try:
        db.commit()
        return {"status": "updated", "message": "Extension IDs updated successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/autotag/{autotag_id}/status")
async def get_process_status(autotag_id: int, db: Session = Depends(get_db)):
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    return {
        "status": autotag.status,
        "progress": autotag.progress,
        "steps": {
            "property_created": autotag.property_id is not None,
            "extension_created": all([
                autotag.analytics_extension_id,
                autotag.plugins_extension_id,
                autotag.datalayer_extension_id
            ]),
            "data_element_created": autotag.data_elements_created,
            "rules_created": autotag.rules_created
        },
        "extension_ids": {
            "analytics": autotag.analytics_extension_id,
            "plugins": autotag.plugins_extension_id,
            "datalayer": autotag.datalayer_extension_id
        },
        "logs": json.loads(autotag.logs) if autotag.logs else []
    }

@router.get("/verify/{project_id}", response_model=Dict)
def verify_autotag_config(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Verify autotag configuration for a project and clean up duplicates"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get all autotag configurations for this project
        autotag_configs = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == project_id
            )
        ).all()
        
        # Get all configure entries for this project
        configure_entries = db.exec(
            select(AutotagConfigureDB).where(
                AutotagConfigureDB.project_id == project_id
            )
        ).all()
        
        # Initialize response data
        response_data = {
            "success": True,
            "message": [],
            "property_ids": [],
            "active_config_id": None,
            "cleaned_up": False
        }
        
        # Clean up old configurations
        if autotag_configs:
            logger.info(f"Found {len(autotag_configs)} autotag configurations for project {project_id}")
            
            # Keep the most recent one active and deactivate others
            sorted_configs = sorted(autotag_configs, key=lambda x: x.created_at if hasattr(x, 'created_at') else x.created_date, reverse=True)
            
            for i, config in enumerate(sorted_configs):
                if i == 0:
                    # Keep the most recent one active
                    if not config.is_active:
                        config.is_active = True
                        config.updated_at = datetime.utcnow()
                        db.add(config)
                    response_data["active_config_id"] = config.id
                    if config.property_id:
                        response_data["property_ids"].append(config.property_id)
                else:
                    # Deactivate and clean up older configurations
                    config.is_active = False
                    config.status = "archived"
                    config.updated_at = datetime.utcnow()
                    if config.property_id:
                        response_data["property_ids"].append(config.property_id)
                    db.add(config)
            
            response_data["message"].append(f"Found and cleaned up {len(autotag_configs) - 1} old configurations")
            response_data["cleaned_up"] = True
        
        # Clean up configure entries
        if configure_entries:
            logger.info(f"Found {len(configure_entries)} configure entries for project {project_id}")
            
            # Keep only the most recent configure entry
            sorted_entries = sorted(configure_entries, key=lambda x: x.created_at, reverse=True)
            
            for i, entry in enumerate(sorted_entries):
                if i == 0:
                    # Update status of most recent entry if needed
                    if entry.auto_tag_status not in ["completed", "failed"]:
                        entry.auto_tag_status = "configured"
                        entry.updated_at = datetime.utcnow()
                        db.add(entry)
                else:
                    # Archive old entries
                    entry.auto_tag_status = "archived"
                    entry.updated_at = datetime.utcnow()
                    db.add(entry)
            
            response_data["message"].append(f"Found and archived {len(configure_entries) - 1} old configure entries")
        
        # Clean up in-memory implementation data
        from autotag_main import implementations
        cleaned_impls = []
        for impl_id in list(implementations.keys()):
            impl = implementations[impl_id]
            # Clean up old implementations for this project
            if impl.status in ["completed", "error"] or (datetime.now() - impl.started_at).total_seconds() > 3600:
                cleaned_impls.append(impl_id)
                del implementations[impl_id]
        
        if cleaned_impls:
            response_data["message"].append(f"Cleaned up {len(cleaned_impls)} old implementation(s)")
        
        # Commit all changes
        db.commit()
        
        # Format final message
        response_data["message"] = " | ".join(response_data["message"]) if response_data["message"] else "No cleanup needed"
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying project: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying project: {str(e)}")

@router.get("/table-info", response_model=Dict)
def get_autotag_table_info(db: Session = Depends(get_db)):
    """Get information about the autotag table structure"""
    try:
        # Use raw SQL to get table information
        result = db.execute("DESCRIBE autotag")
        columns = result.fetchall()
        
        # Format column information
        column_info = []
        for column in columns:
            column_info.append({
                "name": column[0],
                "type": column[1],
                "null": column[2],
                "key": column[3],
                "default": column[4],
                "extra": column[5]
            })
        
        return {
            "success": True,
            "table": "autotag",
            "columns": column_info
        }
    except Exception as e:
        logger.error(f"Error getting autotag table info: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting table info: {str(e)}")

@router.get("/by-project/{project_id}", response_model=Dict)
def get_autotag_by_project(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Get autotag configuration for a specific project"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get autotag configurations for this project using AutotagConfigureDB
        autotag_configs = db.exec(
            select(AutotagConfigureDB).where(
                AutotagConfigureDB.project_id == project_id
            ).order_by(desc(AutotagConfigureDB.created_at))
        ).all()
        
        if not autotag_configs:
            raise HTTPException(status_code=404, detail=f"No autotag configuration found for project {project_id}")
        
        # Convert configurations to dictionaries
        configurations = []
        for config in autotag_configs:
            config_dict = {
                "id": config.id,
                "project_id": config.project_id,
                "auto_tag_status": config.auto_tag_status,
                "implementation_id": config.implementation_id,
                "created_at": config.created_at.isoformat() if config.created_at else None,
                "updated_at": config.updated_at.isoformat() if config.updated_at else None
            }
            
            # Parse JSON fields if they exist
            if config.auto_tag_schema_details:
                try:
                    config_dict["auto_tag_schema_details"] = json.loads(config.auto_tag_schema_details)
                except json.JSONDecodeError:
                    config_dict["auto_tag_schema_details"] = {}
            
            if config.auto_tag_project_details:
                try:
                    config_dict["auto_tag_project_details"] = json.loads(config.auto_tag_project_details)
                except json.JSONDecodeError:
                    config_dict["auto_tag_project_details"] = {}
            
            configurations.append(config_dict)
        
        return {
            "project_id": project_id,
            "configurations": configurations,
            "total_configurations": len(configurations)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configuration: {str(e)}")

@router.post("/extensions/create-all", response_model=ComprehensiveExtensionResponse)
async def create_all_extensions_comprehensive(
    extension_data: ComprehensiveExtensionRequest, 
    db: Session = Depends(get_db)
):
    """
    Create all three Adobe Launch extensions (Analytics, Plugins, Data Layer) 
    with comprehensive logging and database storage
    """
    logger.info("=" * 80)
    logger.info("🚀 STARTING COMPREHENSIVE EXTENSION CREATION PROCESS")
    logger.info("=" * 80)
    logger.info(f"Property ID: {extension_data.property_id}")
    logger.info(f"Company ID: {extension_data.company_id}")
    logger.info(f"Organization ID: {extension_data.organization_id}")
    logger.info(f"Client ID: {extension_data.client_id}")
    logger.info(f"Autotag ID: {extension_data.autotag_id}")
    
    results: List[ExtensionResult] = []
    successful_extensions = 0
    
    # Prepare report suites
    report_suites = {
        "production": extension_data.report_suite_prod,
        "development": extension_data.report_suite_dev,
        "staging": extension_data.report_suite_staging
    }
    
    logger.info(f"📊 Report Suites: {report_suites}")
    
    # Extension creation tasks
    extension_tasks = [
        ("adobe_analytics", report_suites),
        ("common_analytics_plugins", None),
        ("adobe_client_data_layer", None)
    ]
    
    # Create extensions sequentially with detailed logging
    for i, (extension_type, suites) in enumerate(extension_tasks, 1):
        logger.info(f"\n🔧 STEP {i}/3: Creating {extension_type}")
        logger.info("-" * 60)
        
        try:
            result = await create_single_extension(
                extension_data.property_id,
                extension_type,
                extension_data.access_token,
                extension_data.client_id,
                extension_data.organization_id,
                suites
            )
            
            if result["success"]:
                successful_extensions += 1
                logger.info(f"✅ SUCCESS: {extension_type}")
                logger.info(f"🆔 Extension ID: {result['extension_id']}")
                
                results.append(ExtensionResult(
                    extension_type=extension_type,
                    extension_id=result["extension_id"],
                    success=True,
                    response_data=result.get("response_data")
                ))
            else:
                logger.error(f"❌ FAILED: {extension_type}")
                logger.error(f"💥 Error: {result.get('error_message')}")
                
                results.append(ExtensionResult(
                    extension_type=extension_type,
                    success=False,
                    error_message=result.get("error_message")
                ))
                
        except Exception as e:
            logger.error(f"💥 EXCEPTION during {extension_type}: {str(e)}")
            results.append(ExtensionResult(
                extension_type=extension_type,
                success=False,
                error_message=str(e)
            ))
    
    # Update database if autotag_id provided
    database_updated = False
    if extension_data.autotag_id:
        try:
            autotag = db.get(AutotagDB, extension_data.autotag_id)
            if autotag:
                # Update extension IDs
                for result in results:
                    if result.success and result.extension_id:
                        if result.extension_type == "adobe_analytics":
                            autotag.analytics_extension_id = result.extension_id
                        elif result.extension_type == "common_analytics_plugins":
                            autotag.plugins_extension_id = result.extension_id
                        elif result.extension_type == "adobe_client_data_layer":
                            autotag.datalayer_extension_id = result.extension_id
                
                autotag.updated_at = datetime.utcnow()
                db.commit()
                database_updated = True
                logger.info(f"💾 Database updated for autotag ID: {extension_data.autotag_id}")
            else:
                logger.warning(f"⚠️ Autotag not found with ID: {extension_data.autotag_id}")
        except Exception as e:
            logger.error(f"❌ Database update failed: {str(e)}")
    
    # Prepare response
    response = ComprehensiveExtensionResponse(
        property_id=extension_data.property_id,
        autotag_id=extension_data.autotag_id,
        total_extensions=3,
        successful_extensions=successful_extensions,
        failed_extensions=3 - successful_extensions,
        results=results,
        session_data_stored=True,  # Session storage handled by frontend
        database_updated=database_updated
    )
    
    logger.info("\n" + "=" * 80)
    logger.info("🏁 COMPREHENSIVE EXTENSION CREATION COMPLETED")
    logger.info("=" * 80)
    logger.info(f"📊 SUMMARY:")
    logger.info(f"  - Total Extensions: {response.total_extensions}")
    logger.info(f"  - Successful: {response.successful_extensions}")
    logger.info(f"  - Failed: {response.failed_extensions}")
    logger.info(f"  - Database Updated: {response.database_updated}")
    logger.info("=" * 80)
    
    return response

# Cleanup background tasks (run every hour)
@router.on_event("startup")
async def cleanup_old_tasks():
    """Clean up old background tasks to prevent memory leaks"""
    def cleanup():
        current_time = datetime.now()
        tasks_to_remove = []
        
        for task_id, data in background_tasks_progress.items():
            if "start_time" in data:
                start_time = datetime.fromisoformat(data["start_time"])
                if (current_time - start_time).total_seconds() > 3600:  # 1 hour
                    tasks_to_remove.append(task_id)
        
        for task_id in tasks_to_remove:
            del background_tasks_progress[task_id]
            logger.info(f"🧹 Cleaned up old task: {task_id}")
    
    # Schedule cleanup every hour
    import threading
    def schedule_cleanup():
        cleanup()
        threading.Timer(3600, schedule_cleanup).start()
    
    schedule_cleanup()

async def create_single_extension(
    property_id: str,
    extension_type: str,
    access_token: str,
    client_id: str,
    organization_id: str,
    report_suites: Optional[dict] = None
) -> dict:
    """Create a single Adobe Launch extension"""
    
    config = EXTENSION_CONFIGS.get(extension_type)
    if not config:
        raise ValueError(f"Unknown extension type: {extension_type}")
    
    logger.info(f"🔧 Creating {config['name']} extension...")
    
    # Prepare settings based on extension type
    if extension_type == "adobe_analytics" and report_suites:
        settings = {
            "libraryCode": {
                "type": "managed",
                "accounts": {
                    "production": [report_suites.get("production", "")],
                    "development": [report_suites.get("development", "")], 
                    "staging": [report_suites.get("staging", "")]
                },
                "useActivityMap": True,
                "scopeTrackerGlobally": False
            },
            "trackerProperties": {
                "currencyCode": "USD",
                "trackInlineStats": True,
                "trackDownloadLinks": True,
                "trackExternalLinks": True,
                "linkDownloadFileTypes": [
                    "doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", 
                    "pptx", "pdf", "xlsx", "tab", "csv", "zip", "txt", "vsd", 
                    "vxd", "xml", "js", "css", "rar", "exe", "wma", "mov", 
                    "avi", "wmv", "mp3", "wav", "m4v"
                ]
            },
            "orgId": organization_id.split('@')[0] if '@' in organization_id else organization_id
        }
    elif extension_type == "common_analytics_plugins":
        settings = {
            "ns": {
                "id": "ns",
                "obj": "window", 
                "desc": "The Numbers Suite is a series of plugins that allow for...",
                "name": "Numbers Suite",
                "display": True,
                "doclink": "//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/numberssuite.html",
                "version": "1.0",
                "depricated": True
            },
            "pt": {
                "id": "pt",
                "obj": "tracker",
                "desc": "Executes a function on a list of Adobe Analytics variables.",
                "name": "pt", 
                "display": True,
                "doclink": "//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/pt-plugin.html",
                "version": "3.0",
                "depricated": False
            }
        }
    elif extension_type == "adobe_client_data_layer":
        settings = {
            "dataLayerName": "adobeDataLayer",
            "injectLibrary": True
        }
    else:
        settings = {}

    # Prepare request payload
    payload = {
        "data": {
            "type": "extensions",
            "attributes": {
                "delegate_descriptor_id": config["delegate_descriptor_id"],
                "settings": json.dumps(settings)
            },
            "relationships": {
                "extension_package": {
                    "data": {
                        "id": config["package_id"],
                        "type": "extension_packages"
                    }
                }
            }
        }
    }

    headers = {
        'Accept': 'application/vnd.api+json;revision=1',
        'Content-Type': 'application/vnd.api+json',
        'Authorization': access_token,
        'X-Api-Key': client_id,
        'X-Gw-Ims-Org-Id': organization_id
    }

    url = f"https://reactor.adobe.io/properties/{property_id}/extensions"
    
    logger.info(f"📡 Making API call to: {url}")
    logger.info(f"🎛️ Extension Type: {extension_type}")
    logger.info(f"📦 Package ID: {config['package_id']}")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        
        logger.info(f"📊 Response Status: {response.status_code}")
        
        if response.status_code == 201:
            response_data = response.json()
            extension_id = response_data["data"]["id"]
            logger.info(f"✅ SUCCESS: {extension_type}")
            logger.info(f"🆔 Extension ID: {extension_id}")
            return {
                "success": True,
                "extension_id": extension_id,
                "response_data": response_data
            }
        else:
            error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {"error": response.text}
            logger.error(f"❌ FAILED: {extension_type}")
            logger.error(f"💥 Error: {error_data}")
            return {
                "success": False,
                "error_message": str(error_data),
                "status_code": response.status_code
            }

async def process_extensions_background(
    task_id: str,
    request_data: BackgroundExtensionRequest,
    db: Session
):
    """Process extension creation in background with progress tracking"""
    
    logger.info(f"🚀 Starting background extension processing for task: {task_id}")
    
    # Initialize progress tracking
    background_tasks_progress[task_id] = {
        "current_step": 0,
        "total_steps": 3,
        "current_extension": "Initializing...",
        "status": "creating",
        "analytics_extension_id": None,
        "plugins_extension_id": None,
        "datalayer_extension_id": None,
        "error_message": None,
        "start_time": datetime.now().isoformat()
    }
    
    try:
        report_suites = {
            "production": request_data.report_suite_prod,
            "development": request_data.report_suite_dev,
            "staging": request_data.report_suite_staging
        }
        
        # Create all extensions in parallel using asyncio.gather
        extensions_to_create = [
            ("adobe_analytics", request_data, report_suites),
            ("common_analytics_plugins", request_data, None),
            ("adobe_client_data_layer", request_data, None)
        ]
        
        results = {}
        successful_count = 0
        
        # Process extensions sequentially for better progress tracking
        for i, (ext_type, req_data, suites) in enumerate(extensions_to_create, 1):
            # Update progress
            background_tasks_progress[task_id].update({
                "current_step": i,
                "current_extension": EXTENSION_CONFIGS[ext_type]["name"]
            })
            
            try:
                result = await create_single_extension(
                    req_data.property_id,
                    ext_type,
                    req_data.access_token,
                    req_data.client_id,
                    req_data.organization_id,
                    suites
                )
                
                results[ext_type] = result
                
                if result["success"]:
                    successful_count += 1
                    # Store extension ID in progress
                    field_map = {
                        "adobe_analytics": "analytics_extension_id",
                        "common_analytics_plugins": "plugins_extension_id", 
                        "adobe_client_data_layer": "datalayer_extension_id"
                    }
                    background_tasks_progress[task_id][field_map[ext_type]] = result["extension_id"]
                    
            except Exception as e:
                logger.error(f"❌ Error creating {ext_type}: {str(e)}")
                results[ext_type] = {
                    "success": False,
                    "error_message": str(e)
                }
        
        # Update database if autotag_id provided
        if request_data.autotag_id:
            try:
                autotag = db.get(AutotagDB, request_data.autotag_id)
                if autotag:
                    autotag.analytics_extension_id = background_tasks_progress[task_id]["analytics_extension_id"]
                    autotag.plugins_extension_id = background_tasks_progress[task_id]["plugins_extension_id"]
                    autotag.datalayer_extension_id = background_tasks_progress[task_id]["datalayer_extension_id"]
                    autotag.updated_at = datetime.utcnow()
                    db.commit()
                    logger.info(f"💾 Database updated for autotag ID: {request_data.autotag_id}")
            except Exception as e:
                logger.error(f"❌ Error updating database: {str(e)}")
        
        # Determine final status
        if successful_count == 3:
            final_status = "completed"
        elif successful_count > 0:
            final_status = "partial_success"
        else:
            final_status = "failed"
        
        # Update final progress
        background_tasks_progress[task_id].update({
            "status": final_status,
            "end_time": datetime.now().isoformat()
        })
        
        logger.info(f"🏁 Background processing completed for task: {task_id}")
        logger.info(f"📊 Status: {final_status}, Successful: {successful_count}/3")
        
    except Exception as e:
        logger.error(f"💥 Background processing failed for task: {task_id}")
        logger.error(f"❌ Error: {str(e)}")
        
        background_tasks_progress[task_id].update({
            "status": "failed",
            "error_message": str(e),
            "end_time": datetime.now().isoformat()
        })

@router.post("/extensions/create-background", response_model=BackgroundExtensionResponse)
async def create_extensions_background(
    extension_data: BackgroundExtensionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Start background extension creation process"""
    
    # Generate unique task ID
    task_id = f"ext_{int(time.time())}_{extension_data.property_id[:8]}"
    
    logger.info(f"🚀 Starting background extension creation")
    logger.info(f"📋 Task ID: {task_id}")
    logger.info(f"🏠 Property ID: {extension_data.property_id}")
    
    # Add background task
    background_tasks.add_task(
        process_extensions_background,
        task_id,
        extension_data,
        db
    )
    
    return BackgroundExtensionResponse(
        task_id=task_id,
        message="Extension creation started in background",
        autotag_id=extension_data.autotag_id
    )

@router.get("/extensions/progress/{task_id}", response_model=ExtensionProgressUpdate)
async def get_extension_progress(task_id: str):
    """Get the progress of a background extension creation task"""
    if task_id not in background_tasks_progress:
        raise HTTPException(status_code=404, detail="Task not found")
    
    progress_data = background_tasks_progress[task_id]
    return ExtensionProgressUpdate(**progress_data)

@router.post("/migrate/add-columns", response_model=Dict)
async def run_autotag_migration(db: Session = Depends(get_db)):
    """Run the autotag table migration to add missing columns"""
    try:
        logger.info("Starting autotag table migration...")
        
        # Import required modules
        from sqlalchemy import text
        import json
        
        migration_results = []
        
        # Check and add missing columns
        columns_to_add = [
            {
                "name": "name",
                "sql": "ALTER TABLE autotag ADD COLUMN name VARCHAR(255) NOT NULL DEFAULT 'Auto-Tag Configuration'",
                "check": "SHOW COLUMNS FROM autotag LIKE 'name'"
            },
            {
                "name": "description", 
                "sql": "ALTER TABLE autotag ADD COLUMN description TEXT",
                "check": "SHOW COLUMNS FROM autotag LIKE 'description'"
            },
            {
                "name": "created_at",
                "sql": "ALTER TABLE autotag ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP",
                "check": "SHOW COLUMNS FROM autotag LIKE 'created_at'"
            },
            {
                "name": "updated_at",
                "sql": "ALTER TABLE autotag ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP",
                "check": "SHOW COLUMNS FROM autotag LIKE 'updated_at'"
            },
            {
                "name": "extension_id",
                "sql": "ALTER TABLE autotag ADD COLUMN extension_id VARCHAR(255)",
                "check": "SHOW COLUMNS FROM autotag LIKE 'extension_id'"
            }
        ]
        
        for column in columns_to_add:
            try:
                # Check if column exists
                result = db.execute(text(column["check"]))
                exists = result.fetchone() is not None
                
                if not exists:
                    logger.info(f"Adding column '{column['name']}' to autotag table")
                    db.execute(text(column["sql"]))
                    migration_results.append({
                        "column": column["name"],
                        "action": "added",
                        "success": True
                    })
                else:
                    logger.info(f"Column '{column['name']}' already exists")
                    migration_results.append({
                        "column": column["name"],
                        "action": "skipped (already exists)",
                        "success": True
                    })
            except Exception as e:
                logger.error(f"Error adding column '{column['name']}': {str(e)}")
                migration_results.append({
                    "column": column["name"],
                    "action": "failed",
                    "success": False,
                    "error": str(e)
                })
        
        # Update existing records with default names if name column was added
        try:
            name_added = any(r["column"] == "name" and r["action"] == "added" for r in migration_results)
            if name_added:
                logger.info("Updating existing records with default names")
                update_result = db.execute(text("""
                    UPDATE autotag 
                    SET name = CONCAT('Auto-Tag Configuration for Project ', project_id) 
                    WHERE name = 'Auto-Tag Configuration'
                """))
                migration_results.append({
                    "column": "name_updates",
                    "action": f"updated {update_result.rowcount} existing records",
                    "success": True
                })
        except Exception as e:
            logger.error(f"Error updating existing record names: {str(e)}")
            migration_results.append({
                "column": "name_updates",
                "action": "failed",
                "success": False,
                "error": str(e)
            })
        
        # Migrate data from old columns to new columns
        try:
            # Check if old columns exist and copy data
            old_created_result = db.execute(text("SHOW COLUMNS FROM autotag LIKE 'created_date'"))
            if old_created_result.fetchone():
                logger.info("Migrating data from created_date to created_at")
                db.execute(text("UPDATE autotag SET created_at = created_date WHERE created_at IS NULL"))
                migration_results.append({
                    "column": "created_date_migration",
                    "action": "data migrated to created_at",
                    "success": True
                })
            
            old_updated_result = db.execute(text("SHOW COLUMNS FROM autotag LIKE 'updated_date'"))
            if old_updated_result.fetchone():
                logger.info("Migrating data from updated_date to updated_at")
                db.execute(text("UPDATE autotag SET updated_at = updated_date WHERE updated_at IS NULL"))
                migration_results.append({
                    "column": "updated_date_migration", 
                    "action": "data migrated to updated_at",
                    "success": True
                })
        except Exception as e:
            logger.error(f"Error migrating timestamp data: {str(e)}")
            migration_results.append({
                "column": "timestamp_migration",
                "action": "failed",
                "success": False,
                "error": str(e)
            })
        
        # Commit all changes
        db.commit()
        
        successful_operations = sum(1 for r in migration_results if r["success"])
        total_operations = len(migration_results)
        
        logger.info(f"Migration completed: {successful_operations}/{total_operations} operations successful")
        
        return {
            "message": "Autotag table migration completed",
            "success": successful_operations == total_operations,
            "operations_completed": successful_operations,
            "total_operations": total_operations,
            "details": migration_results,
            "timestamp": datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        db.rollback()
        logger.error(f"Migration failed: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Migration failed: {str(e)}"
        )

@router.post("/update-config", response_model=Dict[str, Any])
async def update_config_file_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "credentials": {
                "client_secret": "your_client_secret_here",
                "api_key": "your_api_key_here",
                "ims_org": "your_ims_org_here",
                "technical_account_id": "your_technical_account_id_here",
                "ims": "ims-na1.adobelogin.com",
                "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
                "company_id": "your_company_id_here"
            },
            "xdr_config": {
                "goals": [],
                "project_title": "Project",
                "project_details": None,
                "project_domain": "example.com",
                "project_platform": "web"
            }
        }
    )
):
    """Update config_example.py file with new credentials and XDR configuration"""
    try:
        credentials = request.get("credentials", {})
        xdr_config = request.get("xdr_config", {})
        
        # Validate required fields
        if not credentials:
            raise HTTPException(status_code=400, detail="Credentials data is required")
        
        if not xdr_config:
            raise HTTPException(status_code=400, detail="XDR config data is required")
        
        # Read the current config file
        config_file_path = os.path.join(os.path.dirname(__file__), "..", "config_example.py")
        
        if not os.path.exists(config_file_path):
            raise HTTPException(status_code=404, detail="config_example.py file not found")
        
        # Create backup of the original file
        backup_path = config_file_path + ".backup"
        try:
            with open(config_file_path, 'r', encoding='utf-8') as original:
                with open(backup_path, 'w', encoding='utf-8') as backup:
                    backup.write(original.read())
        except Exception as e:
            logger.warning(f"Could not create backup file: {str(e)}")
        
        with open(config_file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        # Update SAMPLE_CREDENTIALS
        credentials_str = json.dumps(credentials, indent=4)
        credentials_pattern = r'SAMPLE_CREDENTIALS\s*=\s*\{[^}]*\}'
        credentials_replacement = f'SAMPLE_CREDENTIALS = {credentials_str}'
        
        if re.search(credentials_pattern, content, re.DOTALL):
            content = re.sub(credentials_pattern, credentials_replacement, content, flags=re.DOTALL)
        else:
            # If pattern not found, add it before the last line
            lines = content.split('\n')
            lines.insert(-1, f'\nSAMPLE_CREDENTIALS = {credentials_str}')
            content = '\n'.join(lines)
        
        # Update SAMPLE_XDR_CONFIG
        xdr_config_str = json.dumps(xdr_config, indent=4)
        xdr_config_pattern = r'SAMPLE_XDR_CONFIG\s*=\s*\{[^}]*\}'
        xdr_config_replacement = f'SAMPLE_XDR_CONFIG = {xdr_config_str}'
        
        if re.search(xdr_config_pattern, content, re.DOTALL):
            content = re.sub(xdr_config_pattern, xdr_config_replacement, content, flags=re.DOTALL)
        else:
            # If pattern not found, add it before SAMPLE_CREDENTIALS
            lines = content.split('\n')
            # Find the line with SAMPLE_CREDENTIALS and insert before it
            cred_index = -1
            for i, line in enumerate(lines):
                if 'SAMPLE_CREDENTIALS' in line:
                    cred_index = i
                    break
            
            if cred_index >= 0:
                lines.insert(cred_index, f'SAMPLE_XDR_CONFIG = {xdr_config_str}')
            else:
                # If SAMPLE_CREDENTIALS not found, add at the end
                lines.append(f'\nSAMPLE_XDR_CONFIG = {xdr_config_str}')
            
            content = '\n'.join(lines)
        
        # Write the updated content back to the file
        with open(config_file_path, 'w', encoding='utf-8') as file:
            file.write(content)
        
        # Verify the file was written correctly
        try:
            with open(config_file_path, 'r', encoding='utf-8') as file:
                verification_content = file.read()
                if 'SAMPLE_CREDENTIALS' not in verification_content or 'SAMPLE_XDR_CONFIG' not in verification_content:
                    raise Exception("File verification failed - required constants not found")
        except Exception as e:
            # Restore from backup if verification fails
            if os.path.exists(backup_path):
                with open(backup_path, 'r', encoding='utf-8') as backup:
                    with open(config_file_path, 'w', encoding='utf-8') as original:
                        original.write(backup.read())
            raise HTTPException(status_code=500, detail=f"File verification failed: {str(e)}")
        
        return {
            "success": True,
            "message": "Configuration file updated successfully",
            "credentials_updated": True,
            "xdr_config_updated": True,
            "timestamp": datetime.utcnow().isoformat(),
            "file_path": config_file_path,
            "backup_created": os.path.exists(backup_path),
            "goals_count": len(xdr_config.get("goals", [])),
            "project_title": xdr_config.get("project_title", "Unknown")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating config file: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Error updating config file: {str(e)}"
        )

@router.post("/update-config-direct", response_model=Dict[str, Any])
async def update_config_file_direct(
    request: Dict[str, Any] = Body(..., 
        example={
            "credentials": {
                "client_secret": "your_client_secret_here",
                "api_key": "your_api_key_here",
                "ims_org": "your_ims_org_here",
                "technical_account_id": "your_technical_account_id_here",
                "ims": "ims-na1.adobelogin.com",
                "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
                "company_id": "your_company_id_here"
            },
            "xdr_config": {
                "goals": [],
                "project_title": "Project",
                "project_details": None,
                "project_domain": "example.com",
                "project_platform": "web"
            }
        }
    )
):
    """Direct file writing approach for updating config_example.py"""
    try:
        credentials = request.get("credentials", {})
        xdr_config = request.get("xdr_config", {})
        
        # Validate required fields
        if not credentials:
            raise HTTPException(status_code=400, detail="Credentials data is required")
        
        if not xdr_config:
            raise HTTPException(status_code=400, detail="XDR config data is required")
        
        # Create the config file content
        config_content = f"""# Configuration example for testing the FastAPI service
# Generated on: {datetime.utcnow().isoformat()}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(xdr_config, indent=4)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(credentials, indent=4)}
"""
        
        # Get the path to the config file
        config_file_path = os.path.join(os.path.dirname(__file__), "..", "config_example.py")
        
        # Write the file
        with open(config_file_path, 'w', encoding='utf-8') as file:
            file.write(config_content)
        
        logger.info(f"✅ Config file updated directly: {config_file_path}")
        
        return {
            "success": True,
            "message": "Config file updated successfully via direct file writing",
            "timestamp": datetime.utcnow().isoformat(),
            "file_path": config_file_path,
            "goals_count": len(xdr_config.get("goals", [])),
            "project_title": xdr_config.get("project_title", "Unknown")
        }
        
    except Exception as e:
        logger.error(f"Error with direct file writing: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Error updating config file: {str(e)}"
        )

@router.get("/debug-goals/{project_id}", response_model=Dict[str, Any])
async def debug_goals_endpoint(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Debug endpoint to get goals data for a project"""
    try:
        # Get project details
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get complete project details if available
        from models import ProjectCompleteDetailsDB
        complete_details = db.exec(
            select(ProjectCompleteDetailsDB)
            .where(ProjectCompleteDetailsDB.project_id == project_id)
        ).first()
        
        result = {
            "project_id": project_id,
            "project_title": project.title,
            "project_domain": project.domain,
            "project_platform": project.platform,
            "has_complete_details": complete_details is not None
        }
        
        if complete_details:
            result["goals"] = complete_details.goals
            result["goals_count"] = len(complete_details.goals) if complete_details.goals else 0
        else:
            result["goals"] = []
            result["goals_count"] = 0
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error debugging goals: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error debugging goals: {str(e)}")

@router.get("/property/{property_id}", response_model=Dict[str, Any])
async def get_property_details(
    property_id: str,
    db: Session = Depends(get_db)
):
    """Get property details by ID"""
    try:
        # This would typically call Adobe's API to get property details
        # For now, return a mock response
        return {
            "property_id": property_id,
            "name": f"Property {property_id}",
            "platform": "web",
            "domains": ["example.com"],
            "created_at": datetime.utcnow().isoformat(),
            "status": "active"
        }
        
    except Exception as e:
        logger.error(f"Error getting property details: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting property details: {str(e)}")

@router.post("/oauth", response_model=Dict[str, Any])
async def oauth_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "client_id": "your_client_id",
            "client_secret": "your_client_secret",
            "scope": "AdobeID,openid,read_organizations"
        }
    )
):
    """OAuth endpoint for Adobe authentication"""
    try:
        client_id = request.get("client_id")
        client_secret = request.get("client_secret")
        scope = request.get("scope")
        
        if not all([client_id, client_secret, scope]):
            raise HTTPException(status_code=400, detail="Missing required OAuth parameters")
        
        # This would typically call Adobe's OAuth endpoint
        # For now, return a mock response
        return {
            "access_token": "mock_access_token",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": scope,
            "client_id": client_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in OAuth: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error in OAuth: {str(e)}")

@router.post("/create-with-property", response_model=Dict[str, Any])
async def create_with_property_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "project_id": 1,
            "property_name": "Test Property",
            "company_id": "CO123456789",
            "domains": ["example.com"],
            "platform": "web"
        }
    ),
    db: Session = Depends(get_db)
):
    """Create autotag configuration with property creation"""
    try:
        project_id = request.get("project_id")
        property_name = request.get("property_name")
        company_id = request.get("company_id")
        
        if not all([project_id, property_name, company_id]):
            raise HTTPException(status_code=400, detail="Missing required parameters")
        
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Create autotag configuration
        autotag_config = AutotagDB(
            project_id=project_id,
            name=property_name,
            company_id=company_id,
            property_id=f"PR{project_id}",  # Mock property ID
            status="pending"
        )
        
        db.add(autotag_config)
        db.commit()
        db.refresh(autotag_config)
        
        return {
            "id": autotag_config.id,
            "project_id": autotag_config.project_id,
            "property_id": autotag_config.property_id,
            "company_id": autotag_config.company_id,
            "name": autotag_config.name,
            "status": autotag_config.status,
            "message": "Autotag configuration created successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating autotag with property: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating autotag with property: {str(e)}")

@router.get("/verify/{project_id}", response_model=Dict[str, Any])
async def verify_project_endpoint(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Verify project configuration and readiness for autotag"""
    try:
        # Get project details
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get autotag configurations
        autotag_configs = db.exec(
            select(AutotagConfigureDB)
            .where(AutotagConfigureDB.project_id == project_id)
        ).all()
        
        # Get complete project details
        from models import ProjectCompleteDetailsDB
        complete_details = db.exec(
            select(ProjectCompleteDetailsDB)
            .where(ProjectCompleteDetailsDB.project_id == project_id)
        ).first()
        
        verification_result = {
            "project_id": project_id,
            "project_title": project.title,
            "project_domain": project.domain,
            "project_platform": project.platform,
            "has_complete_details": complete_details is not None,
            "autotag_configs_count": len(autotag_configs),
            "ready_for_implementation": False,
            "issues": []
        }
        
        # Check if project is ready for autotag implementation
        if not complete_details:
            verification_result["issues"].append("No complete project details found")
        else:
            verification_result["ready_for_implementation"] = True
        
        if not autotag_configs:
            verification_result["issues"].append("No autotag configurations found")
        
        return verification_result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying project: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying project: {str(e)}")

async def execute_autotag_implementation_with_db_update(
    implementation_id: str,
    implementation_request: ImplementationRequest,
    config_id: int,
    db: Session
):
    """Execute auto-tag implementation and update database with results"""
    try:
        # Import the autotag service
        from autotag_main import autotag_service, execute_implementation
        
        # Execute the implementation
        await execute_implementation(implementation_id, implementation_request)
        
        # Get the updated progress
        from autotag_main import implementations
        progress = implementations[implementation_id]
        
        # Update database with results
        config = db.get(AutotagConfigureDB, config_id)
        if config:
            config.auto_tag_status = progress.status
            config.implementation_results = json.dumps(progress.results)
            config.updated_at = datetime.utcnow()
            
            if progress.status == "error" and progress.current_step < len(progress.steps):
                error_step = progress.steps[progress.current_step]
                error_details = {
                    "step": error_step.name,
                    "error": error_step.error,
                    "step_index": progress.current_step
                }
                config.error_details = json.dumps(error_details)
            
            db.add(config)
            db.commit()
            
            logger.info(f"✅ Database updated with implementation results for config {config_id}")
        
    except Exception as e:
        logger.error(f"❌ Error in background implementation execution: {str(e)}")
        
        # Update database with error
        try:
            config = db.get(AutotagConfigureDB, config_id)
            if config:
                config.auto_tag_status = "failed"
                config.error_details = json.dumps({
                    "error": str(e),
                    "timestamp": datetime.utcnow().isoformat()
                })
                config.updated_at = datetime.utcnow()
                
                db.add(config)
                db.commit()
        except Exception as db_error:
            logger.error(f"❌ Error updating database with error: {str(db_error)}")

@router.post("/configure", response_model=Dict[str, Any])
async def save_autotag_configuration(
    request: Dict[str, Any] = Body(..., 
        examples={
            "default": {
                "summary": "Autotag configuration request",
                "value": {
                    "project_id": 1,
                    "auto_tag_schema_details": {
                        "client_id": "your_client_id",
                        "client_secret": "your_client_secret",
                        "scope": "AdobeID,openid,read_organizations",
                        "organization_id": "your_org_id",
                        "company_id": "your_company_id",
                        "report_suite_dev": "dev_suite",
                        "report_suite_staging": "staging_suite",
                        "report_suite_prod": "prod_suite",
                        "property_name": "Test Property",
                        "access_token": "your_access_token"
                    },
                    "auto_tag_project_details": {
                        "project_title": "Test Project",
                        "project_domain": "example.com",
                        "project_platform": "web",
                        "goals": []
                    }
                }
            }
        }
    ),
    db: Session = Depends(get_db)
):
    """Save autotag configuration to database"""
    try:
        project_id = request.get("project_id")
        auto_tag_schema_details = request.get("auto_tag_schema_details", {})
        auto_tag_project_details = request.get("auto_tag_project_details", {})
        
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Create new autotag configuration
        autotag_config = AutotagConfigureDB(
            project_id=project_id,
            auto_tag_schema_details=json.dumps(auto_tag_schema_details),
            auto_tag_project_details=json.dumps(auto_tag_project_details),
            auto_tag_status="configured",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        
        db.add(autotag_config)
        db.commit()
        db.refresh(autotag_config)
        
        logger.info(f"✅ Autotag configuration saved for project {project_id} with ID {autotag_config.id}")
        
        return {
            "id": autotag_config.id,
            "project_id": autotag_config.project_id,
            "status": autotag_config.auto_tag_status,
            "message": "Configuration saved successfully",
            "created_at": autotag_config.created_at.isoformat(),
            "updated_at": autotag_config.updated_at.isoformat()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error saving autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error saving autotag configuration: {str(e)}")

@router.post("/trigger-implementation", response_model=Dict[str, Any])
async def trigger_autotag_implementation(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    request: Dict[str, Any] = Body(..., 
        examples={
            "default": {
                "summary": "Trigger implementation request",
                "value": {
                    "config_id": 1,
                    "project_id": 1
                }
            }
        }
    )
):
    """Trigger autotag implementation for a configuration"""
    try:
        config_id = request.get("config_id")
        project_id = request.get("project_id")
        
        if not config_id:
            raise HTTPException(status_code=400, detail="Config ID is required")
        
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Get the autotag configuration
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {config_id} not found")
        
        # Parse the configuration data
        try:
            schema_details = json.loads(config.auto_tag_schema_details)
            project_details = json.loads(config.auto_tag_project_details)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid configuration data: {str(e)}")
        
        # Generate implementation ID
        implementation_id = f"impl_{config_id}_{int(datetime.utcnow().timestamp())}"
        
        # Create implementation request
        implementation_request = ImplementationRequest(
            credentials=AdobeCredentials(
                client_secret=schema_details.get("client_secret", ""),
                api_key=schema_details.get("client_id", ""),
                ims_org=schema_details.get("organization_id", ""),
                technical_account_id=schema_details.get("company_id", ""),
                ims="ims-na1.adobelogin.com",
                scopes=schema_details.get("scope", "AdobeID,openid,read_organizations"),
                company_id=schema_details.get("company_id", "")
            ),
            xdr_config=project_details
        )
        
        # Update config status
        config.auto_tag_status = "implementing"
        config.implementation_id = implementation_id
        config.updated_at = datetime.utcnow()
        db.add(config)
        db.commit()
        
        # Start implementation in background
        background_tasks.add_task(
            execute_autotag_implementation_with_db_update,
            implementation_id,
            implementation_request,
            config_id,
            db
        )
        
        logger.info(f"✅ Autotag implementation triggered for config {config_id} with ID {implementation_id}")
        
        return {
            "implementation_id": implementation_id,
            "config_id": config_id,
            "project_id": project_id,
            "status": "started",
            "message": "Implementation started successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering autotag implementation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error triggering autotag implementation: {str(e)}")

@router.get("/implementation-status/{implementation_id}", response_model=Dict[str, Any])
async def get_implementation_status(
    implementation_id: str,
    db: Session = Depends(get_db)
):
    """Get the status of an implementation with proper persistence"""
    try:
        # First, check if implementation exists in memory
        from autotag_main import implementations
        
        if implementation_id in implementations:
            implementation = implementations[implementation_id]
            
            # Return in-memory status immediately
            return {
                "implementation_id": implementation_id,
                "status": implementation.status,
                "current_step": implementation.current_step,
                "total_steps": implementation.total_steps,
                "steps": [
                    {
                        "id": step.id,
                        "name": step.name,
                        "description": step.description,
                        "status": step.status,
                        "started_at": step.started_at.isoformat() if step.started_at else None,
                        "completed_at": step.completed_at.isoformat() if step.completed_at else None,
                        "result": step.result,
                        "error": step.error
                    }
                    for step in implementation.steps
                ],
                "started_at": implementation.started_at.isoformat(),
                "completed_at": implementation.completed_at.isoformat() if implementation.completed_at else None,
                "results": implementation.results
            }
        
        # If not in memory, check the autotag_configure table first
        try:
            config = db.exec(
                select(AutotagConfigureDB)
                .where(AutotagConfigureDB.implementation_id == implementation_id)
            ).first()
            
            if config:
                return {
                    "implementation_id": implementation_id,
                    "status": "completed" if config.auto_tag_status else "error",
                    "current_step": 5,
                    "total_steps": 5,
                    "steps": [],
                    "started_at": config.created_at.isoformat(),
                    "completed_at": config.updated_at.isoformat(),
                    "results": {
                        "config_id": config.id,
                        "project_id": config.project_id,
                        "auto_tag_status": config.auto_tag_status
                    }
                }
        except Exception as e:
            logger.warning(f"Error checking autotag_configure table: {str(e)}")
            # Continue to next check if this fails
        
        # Finally, try the implementation_status table if it exists
        try:
            # Check if table exists first
            table_exists = False
            try:
                db.execute(text("SELECT 1 FROM implementation_status LIMIT 1"))
                table_exists = True
            except Exception:
                logger.warning("implementation_status table does not exist")
            
            if table_exists:
                result = db.execute(
                    text("SELECT * FROM implementation_status WHERE implementation_id = :implementation_id"),
                    {"implementation_id": implementation_id}
                ).fetchone()
                
                if result:
                    return {
                        "implementation_id": result.implementation_id,
                        "status": result.status,
                        "current_step": result.current_step,
                        "total_steps": result.total_steps,
                        "started_at": result.started_at.isoformat(),
                        "completed_at": result.completed_at.isoformat() if result.completed_at else None,
                        "results": json.loads(result.results) if result.results else None,
                        "error": result.error
                    }
        except Exception as e:
            logger.warning(f"Error checking implementation_status table: {str(e)}")
            # Continue to 404 if this fails
        
        # If not found anywhere, provide a helpful response
        logger.warning(f"Implementation {implementation_id} not found in any storage location")
        raise HTTPException(
            status_code=404,
            detail=f"Implementation {implementation_id} not found. It may have expired or the server may have restarted. Please start a new implementation."
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting implementation status: {str(e)}")
        # Return a more graceful error response
        return {
            "implementation_id": implementation_id,
            "status": "error",
            "error": "Internal server error while fetching implementation status",
            "current_step": 0,
            "total_steps": 5,
            "steps": [],
            "started_at": datetime.utcnow().isoformat(),
            "completed_at": None,
            "results": None
        }

@router.post("/dynamic-implementations", response_model=Dict[str, Any])
async def trigger_dynamic_autotag_implementation(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    request: DynamicImplementationRequest = Body(..., 
        examples={
            "default": {
                "summary": "Dynamic implementation request",
                "value": {
                    "xdr_config": {
                        "project_title": "Test Project",
                        "project_domain": "example.com",
                        "project_platform": "web",
                        "goals": []
                    },
                    "credentials": {
                        "client_secret": "your_client_secret",
                        "api_key": "your_api_key",
                        "ims_org": "your_org_id",
                        "technical_account_id": "your_account_id",
                        "company_id": "your_company_id"
                    },
                    "config_structure": "auto",
                    "credentials_structure": "auto"
                }
            }
        }
    )
):
    """Trigger dynamic autotag implementation with flexible data structures"""
    try:
        # Log the incoming request for debugging
        logger.info(f"Dynamic implementation request received")
        logger.info(f"XDR config keys: {list(request.xdr_config.keys())}")
        logger.info(f"Credentials keys: {list(request.credentials.keys())}")
        
        # Validate required fields
        required_credential_fields = ['client_secret', 'api_key', 'ims_org', 'technical_account_id', 'company_id']
        missing_credentials = [field for field in required_credential_fields if not request.credentials.get(field)]
        
        if missing_credentials:
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required credential fields: {missing_credentials}"
            )
        
        # Validate XDR config
        required_xdr_fields = ['project_title', 'project_domain', 'project_platform']
        missing_xdr_fields = [field for field in required_xdr_fields if not request.xdr_config.get(field)]
        
        if missing_xdr_fields:
            raise HTTPException(
                status_code=400, 
                detail=f"Missing required XDR config fields: {missing_xdr_fields}"
            )
        
        # Normalize the dynamic data structures
        normalized_xdr = data_processor.normalize_xdr_config(request.xdr_config)
        normalized_credentials = data_processor.normalize_credentials(request.credentials)
        
        # Log normalized data
        logger.info(f"Normalized XDR config: {normalized_xdr.get('project_title')} - {normalized_xdr.get('project_domain')}")
        logger.info(f"Normalized credentials - Company ID: {normalized_credentials.company_id}")
        logger.info(f"Normalized credentials - IMS Org: {normalized_credentials.ims_org}")
        
        # Create standard implementation request
        standard_request = ImplementationRequest(
            xdr_config=normalized_xdr,
            credentials=normalized_credentials
        )
        
        # Generate implementation ID
        implementation_id = f"dynamic_impl_{int(datetime.utcnow().timestamp())}"
        
        # Start implementation in background using autotag_main
        from autotag_main import execute_implementation, implementations, ImplementationProgress, ImplementationStep, StepStatus
        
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
            started_at=datetime.utcnow()
        )
        
        # Start implementation in background
        background_tasks.add_task(execute_implementation, implementation_id, standard_request)
        
        # Save implementation state immediately
        from autotag_main import save_implementations
        save_implementations()
        
        logger.info(f"✅ Dynamic autotag implementation triggered with ID {implementation_id}")
        
        return {
            "implementation_id": implementation_id,
            "status": "started",
            "message": "Dynamic implementation started successfully",
            "normalized_config": True,
            "config_structure": data_processor.detect_structure_type(request.xdr_config),
            "credentials_structure": "standard",
            "project_title": normalized_xdr.get('project_title'),
            "project_domain": normalized_xdr.get('project_domain')
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering dynamic autotag implementation: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error triggering dynamic autotag implementation: {str(e)}")