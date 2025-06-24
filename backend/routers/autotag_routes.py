from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select, desc
from typing import List, Optional, Dict
from database import get_db
from models import AutotagDB, ProjectDB
from schemas import AutotagCreate, AutotagUpdate, Autotag
import httpx
import logging
from pydantic import BaseModel
from datetime import datetime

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

@router.post("/", response_model=Autotag)
def create_autotag_config(
    autotag_data: AutotagCreate,
    db: Session = Depends(get_db)
):
    """Create a new autotag configuration"""
    try:
        logger.info(f"Creating autotag configuration for project {autotag_data.project_id}")
        logger.info(f"Property ID: {autotag_data.property_id}")
        
        # Check if project exists if project_id is provided
        if autotag_data.project_id:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                logger.error(f"Project {autotag_data.project_id} not found")
                raise HTTPException(status_code=404, detail="Project not found")
            logger.info(f"Project found: {project.project_name or project.title}")
        
        # Create autotag configuration
        db_autotag = AutotagDB(**autotag_data.dict())
        db.add(db_autotag)
        db.commit()
        db.refresh(db_autotag)
        
        logger.info(f"✅ Autotag configuration created with ID: {db_autotag.id}")
        logger.info(f"✅ Property ID saved: {db_autotag.property_id}")
        
        return db_autotag
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Error creating autotag configuration: {str(e)}")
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
            "data_element_created": progress >= 50,
            "extension_created": progress >= 75,
            "rules_created": progress >= 100
        }
        
        # Generate some mock logs
        logs = [
            {"timestamp": "10:54:47", "level": "INFO", "message": f"Initializing Auto-Tag for project {autotag.project_id}..."},
            {"timestamp": "10:54:48", "level": "DEBUG", "message": "Analyzing website structure..."},
            {"timestamp": "10:54:50", "level": "SUCCESS", "message": "Identified 5 key elements for tagging."},
            {"timestamp": "10:54:51", "level": "INFO", "message": "Generating tag configuration based on XDR goals."}
        ]
        
        if steps_completed["property_created"]:
            logs.append({"timestamp": "10:55:02", "level": "SUCCESS", "message": f"Created property {autotag.property_id}"})
        
        if steps_completed["data_element_created"]:
            logs.append({"timestamp": "10:55:15", "level": "SUCCESS", "message": "Created data elements for tracking"})
        
        if steps_completed["extension_created"]:
            logs.append({"timestamp": "10:55:30", "level": "SUCCESS", "message": "Installed and configured extensions"})
        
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
            "company_id": autotag.company_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag process status: {str(e)}")

@router.post("/{autotag_id}/process/start", response_model=Dict)
def start_autotag_process(
    autotag_id: int,
    db: Session = Depends(get_db)
):
    """Start the auto-tag process for a specific configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # In a real implementation, you would start a background task or job
        # For now, we'll just return a success message
        
        return {
            "autotag_id": autotag_id,
            "project_id": autotag.project_id,
            "message": "Auto-tag process started successfully",
            "status": "in_progress",
            "job_id": f"autotag-job-{autotag_id}-{int(datetime.utcnow().timestamp())}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting autotag process: {str(e)}")

@router.get("/verify/{project_id}", response_model=Dict)
def verify_autotag_config(project_id: int, db: Session = Depends(get_db)):
    """Verify autotag configuration for a project and check property_id"""
    try:
        logger.info(f"Verifying autotag configuration for project {project_id}")
        
        # Get project
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        # Get autotag configurations for this project
        autotag_configs = db.exec(
            select(AutotagDB).where(AutotagDB.project_id == project_id)
        ).all()
        
        if not autotag_configs:
            logger.warning(f"No autotag configurations found for project {project_id}")
            return {
                "project_id": project_id,
                "project_name": project.project_name or project.title,
                "autotag_exists": False,
                "active_configs": 0,
                "total_configs": 0,
                "property_ids": [],
                "message": "No autotag configurations found"
            }
        
        active_configs = [config for config in autotag_configs if config.is_active]
        property_ids = [config.property_id for config in autotag_configs if config.property_id]
        
        logger.info(f"Found {len(autotag_configs)} total configs, {len(active_configs)} active")
        logger.info(f"Property IDs: {property_ids}")
        
        return {
            "project_id": project_id,
            "project_name": project.project_name or project.title,
            "autotag_exists": True,
            "active_configs": len(active_configs),
            "total_configs": len(autotag_configs),
            "property_ids": property_ids,
            "latest_config": {
                "id": autotag_configs[-1].id,
                "property_id": autotag_configs[-1].property_id,
                "company_id": autotag_configs[-1].company_id,
                "is_active": autotag_configs[-1].is_active,
                "created_date": autotag_configs[-1].created_date.isoformat() if autotag_configs[-1].created_date else None,
                "updated_date": autotag_configs[-1].updated_date.isoformat() if autotag_configs[-1].updated_date else None
            } if autotag_configs else None,
            "message": f"Found {len(autotag_configs)} autotag configurations"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error verifying autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying autotag configuration: {str(e)}")