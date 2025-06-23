from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select, desc
from typing import List, Optional, Dict
from database import get_db
from models import AutotagDB, ProjectDB
from schemas import AutotagCreate, AutotagUpdate, Autotag

router = APIRouter(prefix="/api/autotag", tags=["Autotag Configuration"])

@router.post("/", response_model=Autotag)
def create_autotag_config(
    autotag_data: AutotagCreate,
    db: Session = Depends(get_db)
):
    """Create a new autotag configuration"""
    try:
        # Check if project exists if project_id is provided
        if autotag_data.project_id:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
        
        # Create autotag configuration
        db_autotag = AutotagDB(**autotag_data.dict())
        db.add(db_autotag)
        db.commit()
        db.refresh(db_autotag)
        
        return db_autotag
        
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error creating autotag configuration: {str(e)}")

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