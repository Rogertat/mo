from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from sqlmodel import Session, select, desc
from typing import List, Optional, Dict
from database import get_db
from models import AutotagDB, ProjectDB
from schemas import AutotagCreate, AutotagUpdate, Autotag
import httpx
import logging
from pydantic import BaseModel
from datetime import datetime
import json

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

class ExtensionUpdate(BaseModel):
    analytics_extension_id: Optional[str]
    plugins_extension_id: Optional[str]
    datalayer_extension_id: Optional[str]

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
            'Authorization': f'Bearer {property_data.access_token}',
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
            'Authorization': f'Bearer {extension_data.access_token}',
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
                    existing_config.updated_at = datetime.now()
                elif hasattr(existing_config, "updated_date"):
                    existing_config.updated_date = datetime.now()
                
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
            existing_autotag.updated_date = datetime.utcnow()
            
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
        statement = statement.order_by(desc(AutotagDB.created_date)).offset(skip).limit(limit)
        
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
        
        # Update the updated_date
        from datetime import datetime
        autotag.updated_date = datetime.utcnow()
        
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
        
        statement = statement.order_by(desc(AutotagDB.created_date))
        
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
        
        # Update the updated_date
        from datetime import datetime
        autotag.updated_date = datetime.utcnow()
        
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
    extension_data: ExtensionUpdate,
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
        
        if not autotag_configs:
            return {
                "success": False,
                "message": "No autotag configuration found for this project",
                "property_ids": []
            }
        
        # Check for duplicates and clean up if needed
        if len(autotag_configs) > 1:
            logger.warning(f"Found {len(autotag_configs)} autotag configurations for project {project_id}. Cleaning up duplicates.")
            
            # Keep the most recent one active and deactivate others
            sorted_configs = sorted(autotag_configs, key=lambda x: x.created_at if hasattr(x, 'created_at') else x.created_date, reverse=True)
            
            # Keep track of property IDs
            property_ids = []
            
            for i, config in enumerate(sorted_configs):
                if i == 0:
                    # Keep the most recent one active
                    if not config.is_active:
                        config.is_active = True
                        db.add(config)
                    
                    if hasattr(config, 'property_id') and config.property_id:
                        property_ids.append(config.property_id)
                else:
                    # Deactivate older duplicates
                    if config.is_active:
                        config.is_active = False
                        db.add(config)
                    
                    # Collect property IDs from inactive configs too
                    if hasattr(config, 'property_id') and config.property_id:
                        property_ids.append(config.property_id)
            
            db.commit()
            
            return {
                "success": True,
                "message": f"Found and cleaned up {len(autotag_configs) - 1} duplicate configurations",
                "active_config_id": sorted_configs[0].id,
                "property_ids": property_ids
            }
        
        # No duplicates, just return the property ID
        property_ids = [config.property_id for config in autotag_configs if hasattr(config, 'property_id') and config.property_id]
        
        return {
            "success": True,
            "message": "Autotag configuration verified",
            "active_config_id": autotag_configs[0].id if autotag_configs[0].is_active else None,
            "property_ids": property_ids
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying autotag configuration: {str(e)}")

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
        
        # Get autotag configuration for this project
        autotag = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == project_id,
                AutotagDB.is_active == True
            )
        ).first()
        
        if not autotag:
            raise HTTPException(status_code=404, detail=f"No active autotag configuration found for project {project_id}")
        
        # Create a dictionary with all available attributes
        result = {}
        for column in autotag.__table__.columns:
            column_name = column.name
            if hasattr(autotag, column_name):
                result[column_name] = getattr(autotag, column_name)
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configuration: {str(e)}")