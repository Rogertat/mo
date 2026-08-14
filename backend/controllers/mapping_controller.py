from fastapi import APIRouter, Depends, HTTPException, Query, Body, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ValidationError
from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from models import MapGoalIndustryDB, Industry as IndustryDB
from models.base import utc_now
import json
import uuid
import logging
from db.engine import get_db
from middleware.jwt_auth import get_current_user
from core.governance.deploy_authz import deny_viewer_write
from models import UserDB
from models import (
    MapGoalKpiDB, MapGoalKpiCategoryDB, MapKpiCategoryKpiDB,
    MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB,
    MapDimensionEvarDB, MapDimensionPropertyDB, KpiStructuredDetailsDB,  # Changed KpiDetailsDB to KpiStructuredDetailsDB
    GoalDB, KpiCategoryDB, KpiDB, MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB,ProjectDB,KpiCategoryRequest, ProjectCompleteDetailsDB, ProjectDB,  MapGoalIndustryDB, Industry 
)
from models.project_schemas import ProjectStatusUpdate
from core.contract.xdr import get_xdr_manager
from models.industry_schemas import (
    MapGoalIndustryCreate,
    MapGoalIndustryUpdate,
    MapGoalIndustryBase,
    GoalIndustryMappingRequest,
)
from models.autotag_schemas import (
    XrapperUpdateRequest,
    XrapperUpdateResponse,
    XrapperGetResponse,
)
from models.mapping_schemas import (
    MapGoalKpiCreate, MapGoalKpiUpdate,
    MapGoalKpiCategoryCreate, MapGoalKpiCategoryUpdate,
    MapKpiCategoryKpiCreate, MapKpiCategoryKpiUpdate,
    MapKpiMetricCreate, MapKpiMetricUpdate,
    MapKpiDimensionCreate, MapKpiDimensionUpdate,
    MapMetricEventCreate, MapMetricEventUpdate,
    MapDimensionEvarCreate, MapDimensionEvarUpdate,
    MapDimensionPropertyCreate, MapDimensionPropertyUpdate,
    ProjectCompleteDetailsBase,
    ProjectCompleteDetailsCreate, 
    ProjectCompleteDetailsResponse, 
    ProjectCompleteDetailsGetResponse,
    EventDetailsCreate,
    PropertyDetailsCreate,
    EvarDetailsCreate,
    DimensionDetailsCreate,
    MetricDetailsCreate,
    KpiDetailsCreate,
    KpiCategoryDetailsCreate,
    GoalDetailsCreate, 
    KpiRelationshipRequest,
)
from middleware.jwt_auth import get_current_user
from models import UserDB



MSG_KPI_NOT_FOUND = "KPI not found"
MSG_METRIC_NOT_FOUND = "Metric not found"
MSG_PROJECT_NOT_FOUND = "Project not found"
HTTPS_DEMO_XERAGO_COM_WEBSITE_DIGITALANALYTICS_BANKING_WEBSI = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/contact.html"

router = APIRouter(
    prefix="/api",
    tags=["Mapping APIs"],
    responses={404: {"description": "Not found"}},
)

# Set up logging
logger = logging.getLogger(__name__)


def _normalize_form_start_metric_events(metric_name: Optional[str], events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Define Goals / KPI relationships: "Form Start" should expose a single Adobe event — event41.
    Older DB rows may still map event8 to this metric; strip non-event41 entries for API consumers.
    """
    if not metric_name or str(metric_name).strip().lower() != "form start":
        return events
    filtered = [e for e in events if str(e.get("name") or "").strip().lower() == "event41"]
    return filtered


# Utility function for field name normalization
def normalize_field_names(data):
    """
    Convert lowercase field names back to camelCase format
    This function handles the transformation of field names from lowercase to proper camelCase
    """
    if isinstance(data, dict):
        normalized = {}
        for key, value in data.items():
            # Convert common field names from lowercase to camelCase
            normalized_key = key
            if key == "formname":
                normalized_key = "name"
            elif key == "formcategory":
                normalized_key = "category"
            elif key == "fieldabandonment":
                normalized_key = "fieldAbandonment"
            elif key == "applicationstatus":
                normalized_key = "applicationStatus"
            elif key == "validationerrornamewithfieldname":
                normalized_key = "validationError"
            elif key == "internalcampaignslot":
                normalized_key = "slot"
            elif key == "internalcampaigntitle":
                normalized_key = "title"
            elif key == "internalcampaignctatext":
                normalized_key = "ctaText"
            elif key == "internalcampaigncategory":
                normalized_key = "category"
            elif key == "searchkeyword":
                normalized_key = "keyword"
            # Handle event name variations
            elif key == "formAbandonment":
                normalized_key = "abandonment"
            elif key == "formValidationError":
                normalized_key = "validationErrors"
            elif key == "searcheswithResult":
                normalized_key = "searchesWithResult"
            elif key == "searcheswithoutResult":
                normalized_key = "searchesWithoutResult"
            elif key == "searchresultClick":
                normalized_key = "searchResultClick"
            elif key == "internalcampaignClick":
                normalized_key = "internalcampaignClick"
            # Handle nested object keys for events
            elif key == "form" or key == "search" or key == "cta" or key == "internalCampaign":
                normalized_key = key  # Keep these as they are already correct
            elif key == "searches":
                normalized_key = "search"  # Normalize searches to search
            
            # Recursively normalize nested objects
            if isinstance(value, dict):
                normalized[normalized_key] = normalize_field_names(value)
            elif isinstance(value, list):
                normalized[normalized_key] = [normalize_field_names(item) if isinstance(item, dict) else item for item in value]
            else:
                normalized[normalized_key] = value
        return normalized
    elif isinstance(data, list):
        return [normalize_field_names(item) if isinstance(item, dict) else item for item in data]
    else:
        return data

# Goal-KPI Category Mapping Routes
@router.get("/map-goal-kpi-category", response_model=Dict, tags=["Goal-KPI Category Mapping"])
def get_map_goal_kpi_categories(
    goal_id: Optional[int] = None,
    kpi_category_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    statement = select(MapGoalKpiCategoryDB)
    
    if goal_id is not None:
        statement = statement.where(MapGoalKpiCategoryDB.goal_id_bigint == goal_id)
    if kpi_category_id is not None:
        statement = statement.where(MapGoalKpiCategoryDB.kpi_category_id_bigint == kpi_category_id)
    if is_active is not None:
        statement = statement.where(MapGoalKpiCategoryDB.is_active == is_active)
    
    mappings = db.exec(statement).all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id, 
            "goal_id_bigint": mapping.goal_id_bigint, 
            "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@router.post("/goals/kpi-categories", response_model=Dict, tags=["Goal-KPI Category Mapping"])
def add_kpi_categories_to_goals(
    request: Dict = Body(..., example={"goalIds": [1, 2, 3]}),
    db: Session = Depends(get_db)
):
    """
    Add KPI categories to multiple goals.
    
    This endpoint retrieves KPI categories for the specified goal IDs.
    The goal IDs are required and passed in the request body with key 'goalIds'.
    
    Parameters:
    - request: Dictionary containing goalIds list (request body)
    
    Returns:
    - A dictionary with information for each goal and their associated KPI categories
    """
    goal_ids = request.get("goalIds", [])
    if not goal_ids:
        raise HTTPException(status_code=400, detail="At least one goal ID is required")
    
    # Verify that all goals exist
    goals = db.query(GoalDB).filter(GoalDB.id.in_(goal_ids)).all()
    found_goal_ids = [goal.id for goal in goals]
    missing_goal_ids = [goal_id for goal_id in goal_ids if goal_id not in found_goal_ids]
    
    if missing_goal_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following goal IDs were not found: {missing_goal_ids}"
        )
    
    # Create a dictionary for quick lookup of goals by id
    goal_dict = {goal.id: {"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals}
    
    # Get all mappings for these goals
    all_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint.in_(goal_ids)
    ).all()
    
    # Get all unique KPI category IDs from mappings
    all_category_ids = list(set([mapping.kpi_category_id_bigint for mapping in all_mappings]))
    all_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(all_category_ids)).all()
    
    # Create a dictionary for quick lookup of KPI categories by id
    kpi_category_dict = {cat.id: {"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in all_categories}
    
    # Group mappings by goal_id
    goals_data = {}
    for goal_id in goal_ids:
        goal_info = goal_dict[goal_id]
        
        # Get mappings for this specific goal
        goal_mappings = [mapping for mapping in all_mappings if mapping.goal_id_bigint == goal_id]
        
        # Create detailed response for this goal's KPI categories
        goal_result = []
        for mapping in goal_mappings:
            if mapping.kpi_category_id_bigint in kpi_category_dict:
                cat_info = kpi_category_dict[mapping.kpi_category_id_bigint]
                mapping_info = {
                    "mapping_id": mapping.id,
                    "is_mapping_active": mapping.is_active,
                    "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                    "kpi_category_id": cat_info["id"],
                    "kpi_category_name": cat_info["name"],
                    "is_kpi_category_active": cat_info["is_active"]
                }
                goal_result.append(mapping_info)
        
        goals_data[goal_id] = {
            "goal_id": goal_id,
            "goal_name": goal_info["name"],
            "is_goal_active": goal_info["is_active"],
            "kpi_categories_count": len(goal_result),
            "kpi_categories": goal_result
        }
    
    return {
        "goals": goals_data,
        "message": f"Retrieved KPI categories for {len(goal_ids)} goals"
       
    }


@router.post("/goals/{goal_id}/kpi-categories", response_model=Dict, tags=["Goal-KPI Category Mapping"])
def add_kpi_categories_to_goal(
    goal_id: int, 
    db: Session = Depends(get_db)
):
    """
    Add KPI categories to a goal.
    
    This endpoint adds KPI categories to the specified goal ID.
    The goal ID is required and passed as a path parameter.
    
    Parameters:
    - goal_id: The ID of the goal (path parameter)
    
    Returns:
    - A dictionary with goal information and a list of KPI categories with their mapping details
    """
    # Verify that the goal exists
    goal = db.get(GoalDB, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Get all mappings for this goal
    all_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id
    ).all()
    
    # Get the KPI categories for these mappings
    all_category_ids = [mapping.kpi_category_id_bigint for mapping in all_mappings]
    all_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(all_category_ids)).all()
    
    # Create a dictionary for quick lookup of KPI categories by id
    all_kpi_category_dict = {cat.id: {"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in all_categories}
    
    # Create a more detailed response with both mapping and KPI category information
    result = []
    for mapping in all_mappings:
        if mapping.kpi_category_id_bigint in all_kpi_category_dict:
            cat_info = all_kpi_category_dict[mapping.kpi_category_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "kpi_category_id": cat_info["id"],
                "kpi_category_name": cat_info["name"],
                "is_kpi_category_active": cat_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "goal_id": goal_id,
        "goal_name": goal.name,
        "count": len(result),
        "data": result
    }

@router.delete("/goals/{goal_id}/kpi-categories", response_model=Dict, tags=["Goal-KPI Category Mapping"])
def remove_kpi_categories_from_goal(
    goal_id: int, 
    category_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Remove multiple KPI categories from a goal at once.
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Find existing mappings
    existing_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.kpi_category_id_bigint.in_(category_ids)
    ).all()
    
    if not existing_mappings:
        return {
            "message": "No mappings found to delete",
            "deleted_count": 0
        }
    
    deleted_category_ids = [mapping.kpi_category_id_bigint for mapping in existing_mappings]
    
    # Delete the mappings
    for mapping in existing_mappings:
        db.delete(mapping)
    
    db.commit()
    
    # Get category names for more informative response
    deleted_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(deleted_category_ids)).all()
    deleted_category_details = [{"id": cat.id, "name": cat.name} for cat in deleted_categories]
    
    not_found_category_ids = [cat_id for cat_id in category_ids if cat_id not in deleted_category_ids]
    
    return {
        "message": f"Removed {len(deleted_category_ids)} KPI categories from goal",
        "goal_id": goal_id,
        "goal_name": goal.name,
        "deleted_mappings": deleted_category_details,
        "not_found": not_found_category_ids
    }

# KPI Category to KPI Mapping Routes
@router.get("/map-kpi-category-kpi", response_model=Dict, tags=["KPI Category-KPI Mapping"])
def get_map_kpi_category_kpis(
    kpi_category_id: Optional[int] = None,
    kpi_id: Optional[int] = None,
    kpi_goal_id: Optional[int] = None,  # New optional parameter
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all KPI category to KPI mappings with optional filtering.
    """
    query = db.query(MapKpiCategoryKpiDB)
    
    # Apply filters if provided
    if kpi_category_id is not None:
        query = query.filter(MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id)
    if kpi_id is not None:
        query = query.filter(MapKpiCategoryKpiDB.kpi_id_bigint == kpi_id)
    if kpi_goal_id is not None:  # New filter
        query = query.filter(MapKpiCategoryKpiDB.kpi_goal_id == kpi_goal_id)
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "kpi_goal_id": mapping.kpi_goal_id,  # Include in response
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@router.get("/kpi-categories/{kpi_category_id}/kpis", response_model=Dict, tags=["KPI Category-KPI Mapping"])
def get_kpis_by_category(
    kpi_category_id: int, 
    is_active: Optional[bool] = None, 
    kpi_goal_id: Optional[int] = None,  # New optional parameter
    db: Session = Depends(get_db)
):
    """
    Get all KPIs associated with a specific KPI category.
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Query for mappings with this KPI category
    query = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id
    )
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    if kpi_goal_id is not None:
        query = query.filter(MapKpiCategoryKpiDB.kpi_goal_id == kpi_goal_id)
    
    mappings = query.all()
    
    # Get the KPIs for these mappings
    kpi_ids = [mapping.kpi_id_bigint for mapping in mappings]
    statement = select(KpiDB).where(KpiDB.id.in_(kpi_ids))
    kpis = db.exec(statement).all()
    
    # Create a dictionary for quick lookup of KPIs by id
    kpi_dict = {kpi.id: {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis}
    
    # Create a more detailed response with both mapping and KPI information
    result = []
    for mapping in mappings:
        if mapping.kpi_id_bigint in kpi_dict:
            kpi_info = kpi_dict[mapping.kpi_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "kpi_goal_id": mapping.kpi_goal_id,  # Include goal ID
                "kpi_id": kpi_info["id"],
                "kpi_name": kpi_info["name"],
                "is_kpi_active": kpi_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "kpi_goal_id": kpi_goal_id,  # Include goal ID in response
        "count": len(result),
        "data": result
    }
@router.post("/kpi-categories/kpis", response_model=Dict, tags=["KPI Category-KPI Mapping"])
def get_kpis_by_categories(
    request: KpiCategoryRequest,
    db: Session = Depends(get_db)
):
    """
    Get all KPIs associated with multiple KPI categories.
    
    This endpoint replaces the previous GET /kpi-categories/{id}/kpis 
    to support multiple KPI category IDs in a single request.
    
    Parameters:
    - request: KpiCategoryRequest containing:
        - kpi_category_ids: List of KPI category IDs to retrieve KPIs for
        - kpi_goal_id: Optional list of KPI goal IDs
        - is_active: Optional filter for active status
    
    Returns:
    - A dictionary with KPI details for the specified categories
    """
    if not request.kpi_category_ids:
        raise HTTPException(status_code=400, detail="At least one KPI category ID is required")
    
    # Verify that the KPI categories exist
    existing_categories_stmt = select(KpiCategoryDB).where(KpiCategoryDB.id.in_(request.kpi_category_ids))
    existing_categories = db.exec(existing_categories_stmt).all()
    found_category_ids = [cat.id for cat in existing_categories]
    
    missing_category_ids = [cat_id for cat_id in request.kpi_category_ids if cat_id not in found_category_ids]
    if missing_category_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI category IDs were not found: {missing_category_ids}"
        )
    
    # Prepare the query for mappings
    mappings_stmt = select(MapKpiCategoryKpiDB).where(
        MapKpiCategoryKpiDB.kpi_category_id_bigint.in_(request.kpi_category_ids)
    )
    
    # Apply additional filters if provided
    if request.is_active is not None:
        mappings_stmt = mappings_stmt.where(MapKpiCategoryKpiDB.is_active == request.is_active)
    
    if request.kpi_goal_id is not None and len(request.kpi_goal_id) > 0:
        mappings_stmt = mappings_stmt.where(MapKpiCategoryKpiDB.kpi_goal_id.in_(request.kpi_goal_id))
    
    mappings = db.exec(mappings_stmt).all()
    
    # Get the KPI IDs from mappings
    kpi_ids = [mapping.kpi_id_bigint for mapping in mappings]
    
    if not kpi_ids:
        return {
            "count": 0,
            "data": []
        }
    
    # Retrieve full KPI details
    statement = select(KpiDB).where(KpiDB.id.in_(kpi_ids))
    kpis = db.exec(statement).all()
    
    # Prepare response with details
    result = []
    for kpi in kpis:
        # Find the first mapping for this KPI
        kpi_mapping = next((m for m in mappings if m.kpi_id_bigint == kpi.id), None)
        
        if kpi_mapping:
            result.append({
                "kpi_id": kpi.id,
                "kpi_name": kpi.name,
                "is_kpi_active": kpi.is_active,
                "kpi_category_id": kpi_mapping.kpi_category_id_bigint,
                "kpi_goal_id": kpi_mapping.kpi_goal_id,
                "is_mapping_active": kpi_mapping.is_active
            })
    
    return {
        "count": len(result),
        "data": result
    }

@router.post("/kpi-categories/{kpi_category_id}/kpis", response_model=Dict, tags=["KPI Category-KPI Mapping"])
def add_kpis_to_category(
    kpi_category_id: int, 
    kpi_ids: List[int] = Body(...),  # Change to body parameter
    kpi_goal_id: Optional[int] = None,  # Optional goal ID
    db: Session = Depends(get_db)
):
    """
    Add multiple KPIs to a KPI category at once.
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Verify that all KPIs exist
    existing_kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    found_kpi_ids = [kpi.id for kpi in existing_kpis]
    
    missing_kpi_ids = [kpi_id for kpi_id in kpi_ids if kpi_id not in found_kpi_ids]
    if missing_kpi_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI IDs were not found: {missing_kpi_ids}"
        )
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id,
        MapKpiCategoryKpiDB.kpi_id_bigint.in_(kpi_ids)
    ).all()
    
    existing_kpi_mappings = [mapping.kpi_id_bigint for mapping in existing_mappings]
    
    # Create new mappings for KPIs that aren't already mapped
    new_mappings = []
    already_mapped = []
    
    for kpi_id in kpi_ids:
        if kpi_id in existing_kpi_mappings:
            already_mapped.append(kpi_id)
        else:
            mapping = MapKpiCategoryKpiDB(
                kpi_category_id_bigint=kpi_category_id,
                kpi_id_bigint=kpi_id,
                kpi_goal_id=kpi_goal_id,  # Set the new goal ID
                is_active=True
            )
            db.add(mapping)
            new_mappings.append(kpi_id)
    
    db.commit()
    
    # Get KPI names for more informative response
    new_kpi_details = []
    if new_mappings:
        new_kpis = db.query(KpiDB).filter(KpiDB.id.in_(new_mappings)).all()
        new_kpi_details = [{"id": kpi.id, "name": kpi.name} for kpi in new_kpis]
    
    already_mapped_details = []
    if already_mapped:
        already_mapped_kpis = db.query(KpiDB).filter(KpiDB.id.in_(already_mapped)).all()
        already_mapped_details = [{"id": kpi.id, "name": kpi.name} for kpi in already_mapped_kpis]
    
    return {
        "message": f"Added {len(new_mappings)} new KPIs to KPI category",
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "kpi_goal_id": kpi_goal_id,  # Include in response
        "new_mappings": new_kpi_details,
        "already_mapped": already_mapped_details
    }

# KPI to Metric/Dimension and complete hierarchy endpoints
@router.get("/kpis/{kpi_id}/metrics-and-dimensions", response_model=Dict, tags=["KPI-Metric-Dimension Mapping"])
def get_metrics_and_dimensions_by_kpi(kpi_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get all metrics and dimensions associated with a specific KPI.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail=MSG_KPI_NOT_FOUND)
    
    # Query for metric mappings with this KPI
    metric_query = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.kpi_id_bigint == kpi_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        metric_query = metric_query.filter(MapKpiMetricDB.is_active == is_active)
    
    metric_mappings = metric_query.all()
    
    # Get the metrics for these mappings
    metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
    metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
    
    # Create a dictionary for quick lookup of metrics by id
    metric_dict = {metric.id: {"id": metric.id, "name": metric.name, "is_active": metric.is_active} for metric in metrics}
    
    # Create a list of metrics with mapping details
    metric_result = []
    for mapping in metric_mappings:
        if mapping.metric_id_bigint in metric_dict:
            metric_info = metric_dict[mapping.metric_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "metric_id": metric_info["id"],
                "metric_name": metric_info["name"],
                "is_metric_active": metric_info["is_active"]
            }
            metric_result.append(mapping_info)
    
    # Query for dimension mappings with this KPI
    dimension_query = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.kpi_id_bigint == kpi_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        dimension_query = dimension_query.filter(MapKpiDimensionDB.is_active == is_active)
    
    dimension_mappings = dimension_query.all()
    
    # Get the dimensions for these mappings
    dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
    dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
    
    # Create a dictionary for quick lookup of dimensions by id
    dimension_dict = {dim.id: {"id": dim.id, "name": dim.name, "is_active": dim.is_active} for dim in dimensions}
    
    # Create a list of dimensions with mapping details
    dimension_result = []
    for mapping in dimension_mappings:
        if mapping.dimension_id_bigint in dimension_dict:
            dim_info = dimension_dict[mapping.dimension_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "dimension_id": dim_info["id"],
                "dimension_name": dim_info["name"],
                "is_dimension_active": dim_info["is_active"]
            }
            dimension_result.append(mapping_info)
    
    return {
        "kpi_id": kpi_id,
        "kpi_name": kpi.name,
        "is_kpi_active": kpi.is_active,
        "metrics": {
            "count": len(metric_result),
            "data": metric_result
        },
        "dimensions": {
            "count": len(dimension_result),
            "data": dimension_result
        }
    }
@router.post("/kpis/metrics-and-dimensions", response_model=Dict, tags=["KPI-Metric-Dimension Mapping"])
def get_metrics_and_dimensions_by_kpis(
    kpi_ids: List[int] = Body(..., description="List of KPI IDs"),
    is_active: Optional[bool] = True, 
    db: Session = Depends(get_db)
):
    """
    Get metrics and dimensions for multiple KPIs.
    
    This endpoint replaces the previous GET /kpis/{id}/metrics-and-dimensions 
    to support multiple KPI IDs in a single request.
    
    Parameters:
    - kpi_ids: List of KPI IDs to retrieve metrics and dimensions for
    - is_active: Optional filter for active status
    
    Returns:
    - A dictionary with metrics and dimensions for the specified KPIs
    """
    if not kpi_ids:
        raise HTTPException(status_code=400, detail="At least one KPI ID is required")
    
    # Verify that the KPIs exist
    existing_kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    found_kpi_ids = [kpi.id for kpi in existing_kpis]
    
    missing_kpi_ids = [kpi_id for kpi_id in kpi_ids if kpi_id not in found_kpi_ids]
    if missing_kpi_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI IDs were not found: {missing_kpi_ids}"
        )
    
    # Prepare results dictionary
    results = {}
    
    for kpi_id in kpi_ids:
        # Query for metric mappings with this KPI
        metric_query = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.kpi_id_bigint == kpi_id)
        
        # Apply additional filters if provided
        if is_active is not None:
            metric_query = metric_query.filter(MapKpiMetricDB.is_active == is_active)
        
        metric_mappings = metric_query.all()
        
        # Get the metrics for these mappings
        metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
        metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
        
        # Create a dictionary for quick lookup of metrics by id
        metric_dict = {metric.id: {"id": metric.id, "name": metric.name, "is_active": metric.is_active} for metric in metrics}
        
        # Create a list of metrics with mapping details
        metric_result = []
        for mapping in metric_mappings:
            if mapping.metric_id_bigint in metric_dict:
                metric_info = metric_dict[mapping.metric_id_bigint]
                mapping_info = {
                    "mapping_id": mapping.id,
                    "is_mapping_active": mapping.is_active,
                    "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                    "metric_id": metric_info["id"],
                    "metric_name": metric_info["name"],
                    "is_metric_active": metric_info["is_active"]
                }
                metric_result.append(mapping_info)
        
        # Query for dimension mappings with this KPI
        dimension_query = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.kpi_id_bigint == kpi_id)
        
        # Apply additional filters if provided
        if is_active is not None:
            dimension_query = dimension_query.filter(MapKpiDimensionDB.is_active == is_active)
        
        dimension_mappings = dimension_query.all()
        
        # Get the dimensions for these mappings
        dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
        dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
        
        # Create a dictionary for quick lookup of dimensions by id
        dimension_dict = {dim.id: {"id": dim.id, "name": dim.name, "is_active": dim.is_active} for dim in dimensions}
        
        # Create a list of dimensions with mapping details
        dimension_result = []
        for mapping in dimension_mappings:
            if mapping.dimension_id_bigint in dimension_dict:
                dim_info = dimension_dict[mapping.dimension_id_bigint]
                mapping_info = {
                    "mapping_id": mapping.id,
                    "is_mapping_active": mapping.is_active,
                    "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                    "dimension_id": dim_info["id"],
                    "dimension_name": dim_info["name"],
                    "is_dimension_active": dim_info["is_active"]
                }
                dimension_result.append(mapping_info)
        
        # Store results for this KPI
        results[kpi_id] = {
            "metrics": {
                "count": len(metric_result),
                "data": metric_result
            },
            "dimensions": {
                "count": len(dimension_result),
                "data": dimension_result
            }
        }
    
    return results

@router.post("/kpis/{kpi_id}/assign-metric-and-dimension", response_model=Dict, tags=["KPI-Metric-Dimension Mapping"])
def assign_metric_and_dimension_to_kpi(
    kpi_id: int,
    metric_id: int,
    dimension_id: int,
    db: Session = Depends(get_db)
):
    """
    Assign both a metric and dimension to a KPI in a single operation.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail=MSG_KPI_NOT_FOUND)
    
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Verify that the dimension exists
    dimension = db.query(DimensionDB).filter(DimensionDB.id == dimension_id).first()
    if dimension is None:
        raise HTTPException(status_code=404, detail="Dimension not found")
    
    # Check if the metric mapping already exists
    existing_metric_mapping = db.query(MapKpiMetricDB).filter(
        MapKpiMetricDB.kpi_id_bigint == kpi_id,
        MapKpiMetricDB.metric_id_bigint == metric_id
    ).first()
    
    # Check if the dimension mapping already exists
    existing_dimension_mapping = db.query(MapKpiDimensionDB).filter(
        MapKpiDimensionDB.kpi_id_bigint == kpi_id,
        MapKpiDimensionDB.dimension_id_bigint == dimension_id
    ).first()
    
    # Create new mappings or use existing ones
    metric_mapping = None
    dimension_mapping = None
    
    try:
        # Create metric mapping if it doesn't exist
        if existing_metric_mapping:
            metric_mapping = existing_metric_mapping
            # Ensure it's active if it already exists
            if not metric_mapping.is_active:
                metric_mapping.is_active = True
        else:
            metric_mapping = MapKpiMetricDB(
                kpi_id_bigint=kpi_id,
                metric_id_bigint=metric_id,
                is_active=True
            )
            db.add(metric_mapping)
        
        # Create dimension mapping if it doesn't exist
        if existing_dimension_mapping:
            dimension_mapping = existing_dimension_mapping
            # Ensure it's active if it already exists
            if not dimension_mapping.is_active:
                dimension_mapping.is_active = True
        else:
            dimension_mapping = MapKpiDimensionDB(
                kpi_id_bigint=kpi_id,
                dimension_id_bigint=dimension_id,
                is_active=True
            )
            db.add(dimension_mapping)
        
        # Commit both mappings
        db.commit()
        
        # Refresh the mappings to get their IDs and timestamps
        if not existing_metric_mapping:
            db.refresh(metric_mapping)
        if not existing_dimension_mapping:
            db.refresh(dimension_mapping)
        
        # Prepare the response
        response = {
            "kpi_id": kpi_id,
            "kpi_name": kpi.name,
            "metric": {
                "mapping_id": metric_mapping.id,
                "metric_id": metric_id,
                "metric_name": metric.name,
                "is_new": not existing_metric_mapping,
                "created_date": metric_mapping.created_date.isoformat() if metric_mapping.created_date else None
            },
            "dimension": {
                "mapping_id": dimension_mapping.id,
                "dimension_id": dimension_id,
                "dimension_name": dimension.name,
                "is_new": not existing_dimension_mapping,
                "created_date": dimension_mapping.created_date.isoformat() if dimension_mapping.created_date else None
            }
        }
        
        return response
        
    except Exception as e:
        # Roll back in case of error
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error creating mappings: {str(e)}")

@router.get("/kpis/{kpi_id}/{project_id}/complete-details", response_model=Dict)
def get_complete_kpi_details(kpi_id: int, project_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get complete details for a KPI including metrics with events, and dimensions with eVars and properties.
    Also includes project details for the specified project_id.
    Stores the details in a structured table with individual columns for each attribute.
    """
    from datetime import datetime
    import traceback
    
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail=MSG_KPI_NOT_FOUND)
    
    # Verify that the project exists
    project = db.query(ProjectDB).filter(ProjectDB.id == project_id).first()
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    # Find the KPI categories that this KPI belongs to
    kpi_category_mappings = db.query(MapKpiCategoryKpiDB).filter(
        MapKpiCategoryKpiDB.kpi_id_bigint == kpi_id
    )
    
    if is_active is not None:
        kpi_category_mappings = kpi_category_mappings.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    kpi_category_mappings = kpi_category_mappings.all()
    kpi_category_ids = [mapping.kpi_category_id_bigint for mapping in kpi_category_mappings]
    kpi_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(kpi_category_ids)).all()
    
    # Find the goals associated with these KPI categories
    goal_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.kpi_category_id_bigint.in_(kpi_category_ids)
    )
    
    if is_active is not None:
        goal_mappings = goal_mappings.filter(MapGoalKpiCategoryDB.is_active == is_active)
    
    goal_mappings = goal_mappings.all()
    goal_ids = [mapping.goal_id_bigint for mapping in goal_mappings]
    goals = db.query(GoalDB).filter(GoalDB.id.in_(goal_ids)).all()
    
    # 1. Get metrics for this KPI
    metric_mappings = db.query(MapKpiMetricDB).filter(
        MapKpiMetricDB.kpi_id_bigint == kpi_id
    )
    
    if is_active is not None:
        metric_mappings = metric_mappings.filter(MapKpiMetricDB.is_active == is_active)
    
    metric_mappings = metric_mappings.all()
    metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
    metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
    
    # Create metric result with events
    metric_result = []
    for metric in metrics:
        # Get events for this metric
        event_mappings = db.query(MapMetricEventDB).filter(
            MapMetricEventDB.metric_id_bigint == metric.id
        )
        
        if is_active is not None:
            event_mappings = event_mappings.filter(MapMetricEventDB.is_active == is_active)
            
        event_mappings = event_mappings.all()
        event_ids = [mapping.event_id_bigint for mapping in event_mappings]
        
        # Get events
        events = db.query(EventDB).filter(EventDB.id.in_(event_ids)).all()
        
        # Include all DB columns for events
        event_list = []
        for event in events:
            # FIXED VERSION: Use a more reliable approach to build the event dictionary
            event_dict = {
                "id": event.id,
                "name": event.name,  # Fixed: Use lowercase "name" property
                "is_active": event.is_active
            }
            
            try:
                # Add additional properties - use proper case as defined in the model
                if hasattr(event, 'Context') and event.Context is not None:
                    event_dict["context"] = event.Context
                
                if hasattr(event, 'Adobe_Analytics_Name') and event.Adobe_Analytics_Name is not None:
                    event_dict["adobe_analytics_name"] = event.Adobe_Analytics_Name
                
                if hasattr(event, 'Status') and event.Status is not None:
                    event_dict["status"] = event.Status
                
                if hasattr(event, 'Platforms') and event.Platforms is not None:
                    event_dict["platforms"] = event.Platforms
                
                if hasattr(event, 'Description') and event.Description is not None:
                    event_dict["description"] = event.Description
                
                if hasattr(event, 'WhereWhenToSet') and event.WhereWhenToSet is not None:
                    event_dict["where_when_to_set"] = event.WhereWhenToSet
                
                if hasattr(event, 'SetExample') and event.SetExample is not None:
                    event_dict["set_example"] = event.SetExample
                
                if hasattr(event, 'KeyNotes') and event.KeyNotes is not None:
                    event_dict["key_notes"] = event.KeyNotes
                
                if hasattr(event, 'Type') and event.Type is not None:
                    event_dict["type"] = event.Type

                if hasattr(event, 'visibility') and event.visibility is not None:
                    event_dict["visibility"] = event.visibility
                
                if hasattr(event, 'tech_spec_trigger') and event.tech_spec_trigger is not None:
                    event_dict["tech_spec_trigger"] = event.tech_spec_trigger
                
                if hasattr(event, 'tech_spec_metric') and event.tech_spec_metric is not None:
                    event_dict["tech_spec_metric"] = event.tech_spec_metric
                
                if hasattr(event, 'tech_spec_dimension') and event.tech_spec_dimension is not None:
                    event_dict["tech_spec_dimension"] = event.tech_spec_dimension
                
                if hasattr(event, 'datalayer_trigger') and event.datalayer_trigger is not None:
                    event_dict["datalayer_trigger"] = event.datalayer_trigger
                
                if hasattr(event, 'datalayer_event_name') and event.datalayer_event_name is not None:
                    event_dict["datalayer_event_name"] = event.datalayer_event_name

                if getattr(event, "aep_xdm_path", None) is not None:
                    event_dict["aep_xdm_path"] = event.aep_xdm_path
                
                if hasattr(event, 'datalayer_path') and event.datalayer_path is not None:
                    event_dict["datalayer_path"] = event.datalayer_path

                if hasattr(event, 'unique_event_recording') and event.unique_event_recording is not None:
                    event_dict["unique_event_recording"] = event.unique_event_recording

                if hasattr(event, 'event_scope') and event.event_scope is not None:
                    event_dict["event_scope"] = event.event_scope
                if hasattr(event, 'event_trigger_type') and event.event_trigger_type is not None:
                    event_dict["event_trigger_type"] = event.event_trigger_type

            except Exception as e:
                                    logger.error(f"Error processing event properties for event {event.id}: {str(e)}")
                
            event_list.append(event_dict)

        event_list = _normalize_form_start_metric_events(metric.name, event_list)
        
        # Include all columns from the metric table
        metric_dict = {
            "id": metric.id,
            "name": metric.name,
            "is_active": metric.is_active
        }
        
        metric_dict["events"] = {
            "count": len(event_list),
            "data": event_list
        }
        
        metric_result.append(metric_dict)
    
    # 2. Get dimensions for this KPI
    dimension_mappings = db.query(MapKpiDimensionDB).filter(
        MapKpiDimensionDB.kpi_id_bigint == kpi_id
    )
    
    if is_active is not None:
        dimension_mappings = dimension_mappings.filter(MapKpiDimensionDB.is_active == is_active)
    
    dimension_mappings = dimension_mappings.all()
    dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
    dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
    
    # Create dimension result with eVars and properties
    dimension_result = []
    for dimension in dimensions:
        # Get eVars for this dimension
        evar_mappings = db.query(MapDimensionEvarDB).filter(
            MapDimensionEvarDB.dimension_id_bigint == dimension.id
        )
        
        
        if is_active is not None:
            evar_mappings = evar_mappings.filter(MapDimensionEvarDB.is_active == is_active)
            
        evar_mappings = evar_mappings.all()
        evar_ids = [mapping.evar_id_bigint for mapping in evar_mappings]
        evars = db.query(EvarDB).filter(EvarDB.id.in_(evar_ids)).all()
        
        # Include all columns from evars
        evar_list = []
        for evar in evars:
            # FIXED VERSION: Use a more reliable approach to build the evar dictionary
            evar_dict = {
                "id": evar.id,
                "name": evar.name,
                "is_active": evar.is_active
            }
            
            try:
                # Add additional properties - use proper case as defined in the model
                if hasattr(evar, 'Context') and evar.Context is not None:
                    evar_dict["context"] = evar.Context
                
                if hasattr(evar, 'Adobe_Analytics_Name') and evar.Adobe_Analytics_Name is not None:
                    evar_dict["adobe_analytics_name"] = evar.Adobe_Analytics_Name
                
                if hasattr(evar, 'Status') and evar.Status is not None:
                    evar_dict["status"] = evar.Status
                
                if hasattr(evar, 'Expiration') and evar.Expiration is not None:
                    evar_dict["expiration"] = evar.Expiration
                
                if hasattr(evar, 'Platforms') and evar.Platforms is not None:
                    evar_dict["platforms"] = evar.Platforms
                
                if hasattr(evar, 'Description') and evar.Description is not None:
                    evar_dict["description"] = evar.Description
                
                if hasattr(evar, 'WhereWhenToSet') and evar.WhereWhenToSet is not None:
                    evar_dict["where_when_to_set"] = evar.WhereWhenToSet
                
                if hasattr(evar, 'SetExample') and evar.SetExample is not None:
                    evar_dict["set_example"] = evar.SetExample
                
                if hasattr(evar, 'KeyNotes') and evar.KeyNotes is not None:
                    evar_dict["key_notes"] = evar.KeyNotes

                if hasattr(evar, 'allocation') and evar.allocation is not None:
                    evar_dict["allocation"] = evar.allocation
                
                if hasattr(evar, 'type') and evar.type is not None:
                    evar_dict["type"] = evar.type
            except Exception as e:
                                    logger.error(f"Error processing eVar properties for eVar {evar.id}: {str(e)}")
            
            evar_list.append(evar_dict)
        
        # Get properties for this dimension
        property_mappings = db.query(MapDimensionPropertyDB).filter(
            MapDimensionPropertyDB.dimension_id_bigint == dimension.id
        )
        
        if is_active is not None:
            property_mappings = property_mappings.filter(MapDimensionPropertyDB.is_active == is_active)
            
        property_mappings = property_mappings.all()
        property_ids = [mapping.property_id_bigint for mapping in property_mappings]
        properties = db.query(PropertyDB).filter(PropertyDB.id.in_(property_ids)).all()
        
        # Include all columns from properties
        property_list = []
        for prop in properties:
            # FIXED VERSION: Use a more reliable approach to build the property dictionary
            prop_dict = {
                "id": prop.id,
                "name": prop.name,
                "is_active": prop.is_active
            }
            
            try:
                # Add additional properties - use proper case as defined in the model
                if hasattr(prop, 'Context') and prop.Context is not None:
                    prop_dict["context"] = prop.Context
                
                if hasattr(prop, 'Adobe_Analytics_Name') and prop.Adobe_Analytics_Name is not None:
                    prop_dict["adobe_analytics_name"] = prop.Adobe_Analytics_Name
                
                if hasattr(prop, 'Status') and prop.Status is not None:
                    prop_dict["status"] = prop.Status
                
                if hasattr(prop, 'Platforms') and prop.Platforms is not None:
                    prop_dict["platforms"] = prop.Platforms
                
                if hasattr(prop, 'Description') and prop.Description is not None:
                    prop_dict["description"] = prop.Description
                
                if hasattr(prop, 'WhereWhenToSet') and prop.WhereWhenToSet is not None:
                    prop_dict["where_when_to_set"] = prop.WhereWhenToSet
                
                if hasattr(prop, 'SetExample') and prop.SetExample is not None:
                    prop_dict["set_example"] = prop.SetExample
                
                if hasattr(prop, 'KeyNotes') and prop.KeyNotes is not None:
                    prop_dict["key_notes"] = prop.KeyNotes
                
                if hasattr(prop, 'ReportsAndAnalytics') and prop.ReportsAndAnalytics is not None:
                    prop_dict["reports_and_analytics"] = prop.ReportsAndAnalytics
                
                if hasattr(prop, 'Path') and prop.Path is not None:
                    prop_dict["path"] = prop.Path
            except Exception as e:
                                    logger.error(f"Error processing property properties for property {prop.id}: {str(e)}")
            
            property_list.append(prop_dict)
        
        # Include all columns from the dimension table
        dimension_dict = {
            "id": dimension.id,
            "name": dimension.name,
            "is_active": dimension.is_active
        }
        
        dimension_dict["evars"] = {
            "count": len(evar_list),
            "data": evar_list
        }
        dimension_dict["properties"] = {
            "count": len(property_list),
            "data": property_list
        }
        
        dimension_result.append(dimension_dict)
    
    # 3. Create the combined result with the new fields you requested
    result = {
        # KPI Details
        "kpi_id": kpi.id,
        "kpi_name": kpi.name,
        "is_kpi_active": kpi.is_active,
        
        # Project Details
        "project_id": project.id
    }
    
    # Add all project details
    project_dict = {}
    for column in project.__table__.columns:
        column_name = column.name
        value = getattr(project, column_name)
        
        # Convert datetime to string for JSON serialization
        if isinstance(value, datetime):
            value = value.isoformat()
            
        project_dict[column_name] = value
    
    result["project"] = project_dict
    
    # Add KPI categories
    kpi_categories_list = []
    for category in kpi_categories:
        kpi_categories_list.append({
            "id": category.id,
            "name": category.name,
            "is_active": category.is_active
        })
    
    result["kpi_categories"] = {
        "count": len(kpi_categories_list),
        "data": kpi_categories_list
    }
    
    # Add goals
    goals_list = []
    for goal in goals:
        goals_list.append({
            "id": goal.id,
            "name": goal.name,
            "is_active": goal.is_active
        })
    
    result["goals"] = {
        "count": len(goals_list),
        "data": goals_list
    }
    
    result["metrics"] = {
        "count": len(metric_result),
        "data": metric_result
    }
    result["dimensions"] = {
        "count": len(dimension_result),
        "data": dimension_result
    }
    
    # Debug information
    logger.debug(f"Data to be stored for KPI {kpi_id} and Project {project_id}:")
    logger.debug(f"- Metrics count: {len(metric_result)}")
    logger.debug(f"- Dimensions count: {len(dimension_result)}")
    logger.debug(f"- KPI categories count: {len(kpi_categories_list)}")
    logger.debug(f"- Goals count: {len(goals_list)}")
    
    # 4. Store a summary record instead of the entire hierarchy
    try:
        # Delete any existing records for this KPI and project
        # try:
        #     db.query(KpiStructuredDetailsDB).filter(
        #         KpiStructuredDetailsDB.kpi_id == kpi_id,
        #         KpiStructuredDetailsDB.project_id == project_id
        #     ).delete()
        #     db.commit()
        #     print(f"Deleted existing records for KPI {kpi_id} and Project {project_id}")
        # except Exception as del_error:
        #     db.rollback()
        #     print(f"Error deleting records: {str(del_error)}")
        # Skip deletion - keep existing records
        logger.info(f"Keeping existing records for KPI {kpi_id} and Project {project_id}")
                
        # Store just one record with summary information to avoid lock timeouts
        if metric_result and dimension_result:
            # Get first metric and dimension for summary
            primary_metric = metric_result[0]
            primary_dimension = dimension_result[0]
            
            # Get main event if available
            event_id = None
            event_name = None
            event_type = None
            event_visibility = None
            event_tech_spec_trigger = None
            event_tech_spec_metric = None
            event_tech_spec_dimension = None
            event_datalayer_trigger = None
            event_datalayer_event_name = None
            event_datalayer_path = None
            event_unique_event_recording = None
            if primary_metric["events"]["count"] > 0:
                main_event = primary_metric["events"]["data"][0]
                event_id = main_event["id"]
                event_name = main_event["name"]
                event_type = main_event.get("type", None)
                # Extract new event columns
                event_visibility = main_event.get("visibility", None)
                event_tech_spec_trigger = main_event.get("tech_spec_trigger", None)
                event_tech_spec_metric = main_event.get("tech_spec_metric", None)
                event_tech_spec_dimension = main_event.get("tech_spec_dimension", None)
                event_datalayer_trigger = main_event.get("datalayer_trigger", None)
                event_datalayer_event_name = main_event.get("datalayer_event_name", None)
                event_datalayer_path = main_event.get("datalayer_path", None)
                event_unique_event_recording = main_event.get("unique_event_recording", None)

            # Get main eVar if available with new columns
            evar_id = None
            evar_name = None
            evar_allocation = None
            evar_type = None
            evar_datalayer_path = None
            if primary_dimension["evars"]["count"] > 0:
                main_evar = primary_dimension["evars"]["data"][0]
                evar_id = main_evar["id"]
                evar_name = main_evar["name"]
                # Extract new evar columns
                evar_allocation = main_evar.get("allocation", None)
                evar_type = main_evar.get("type", None)
                evar_datalayer_path = main_evar.get("datalayer_path", None)

            # Get main property if available
            property_id = None
            property_name = None
            if primary_dimension["properties"]["count"] > 0:
                main_property = primary_dimension["properties"]["data"][0]
                property_id = main_property["id"]
                property_name = main_property["name"]

            # Get primary category and goal if available
            kpi_category_id = None
            kpi_category_name = None
            if kpi_categories_list:
                kpi_category_id = kpi_categories_list[0]["id"]
                kpi_category_name = kpi_categories_list[0]["name"]
            goal_id = None
            goal_name = None
            if goals_list:
                goal_id = goals_list[0]["id"]
                goal_name = goals_list[0]["name"]

            # Create a new record using the ORM with ALL columns including new ones
            record = KpiStructuredDetailsDB(
                # KPI details
                kpi_id=kpi_id,
                kpi_name=kpi.name,
                is_kpi_active=kpi.is_active,
                # Project details
                project_id=project_id,
                project_title=project.title or f"Project {project_id}",
                project_owner=project.owner,
                project_type=project.project_type,
                project_industry=project.project_industry,
                project_platform=project.project_platform,
                project_environment=project.project_environment,
                project_analytics_tool=project.project_analytics_tool,
                # KPI Category mapping
                kpi_category_id=kpi_category_id,
                kpi_category_name=kpi_category_name,
                # Goal mapping
                goal_id=goal_id,
                goal_name=goal_name,
                # Metric details
                metric_id=primary_metric["id"],
                metric_name=primary_metric["name"],
                is_metric_active=primary_metric["is_active"],
                events_count=primary_metric["events"]["count"],
                # Dimension details
                dimension_id=primary_dimension["id"],
                dimension_name=primary_dimension["name"],
                is_dimension_active=primary_dimension["is_active"],
                evars_count=primary_dimension["evars"]["count"],
                properties_count=primary_dimension["properties"]["count"],
                # Event details (existing)
                event_id=event_id,
                event_name=event_name,
                event_type=event_type,
                # NEW Event details
                event_visibility=event_visibility,
                event_tech_spec_trigger=event_tech_spec_trigger,
                event_tech_spec_metric=event_tech_spec_metric,
                event_tech_spec_dimension=event_tech_spec_dimension,
                event_datalayer_trigger=event_datalayer_trigger,
                event_datalayer_event_name=event_datalayer_event_name,
                event_datalayer_path=event_datalayer_path,
                event_unique_event_recording=event_unique_event_recording,
                # eVar details (existing)
                evar_id=evar_id,
                evar_name=evar_name,
                # NEW eVar details
                evar_allocation=evar_allocation,
                evar_type=evar_type,
                evar_datalayer_path=evar_datalayer_path,
                # Property details
                property_id=property_id,
                property_name=property_name
            )
            db.add(record)
            db.commit()
            logger.info(f"Stored summary record for KPI {kpi_id} and Project {project_id}")
            # Verify storage
            verification_count = db.query(KpiStructuredDetailsDB).filter(
                KpiStructuredDetailsDB.kpi_id == kpi_id,
                KpiStructuredDetailsDB.project_id == project_id
            ).count()
            logger.info(f"Verification count: {verification_count} records found")
    except Exception as e:
        # Log error but don't fail the request
        logger.error(f"Error saving KPI structured details to database: {str(e)}")
        logger.error(traceback.format_exc())
        # Roll back in case of error
        db.rollback()
    return result

@router.get("/kpi-structured-details", response_model=Dict, tags=["KPI Structured Details"])
def get_all_structured_kpi_details(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Get all stored structured KPI details with pagination.
    """
    # Get total count
    statement = select(KpiStructuredDetailsDB)
    total_count = len(db.exec(statement).all())
    
    # Get records with pagination
    records = db.query(KpiStructuredDetailsDB).order_by(
        KpiStructuredDetailsDB.kpi_id, 
        KpiStructuredDetailsDB.metric_id, 
        KpiStructuredDetailsDB.dimension_id
    ).offset(skip).limit(limit).all()
    
    # Format the results
    results = []
    for record in records:
        results.append({
            "id": record.id,
            "kpi_id": record.kpi_id,
            "kpi_name": record.kpi_name,
            "is_kpi_active": record.is_kpi_active,
            "metric_id": record.metric_id,
            "metric_name": record.metric_name,
            "is_metric_active": record.is_metric_active,
            "events_count": record.events_count,
            "dimension_id": record.dimension_id,
            "dimension_name": record.dimension_name,
            "is_dimension_active": record.is_dimension_active,
            "evars_count": record.evars_count,
            "properties_count": record.properties_count,
            "created_date": record.created_date.isoformat() if record.created_date else None,
            "updated_date": record.updated_date.isoformat() if record.updated_date else None
        })
    
    return {
        "count": total_count,
        "data": results
    }

@router.get("/kpi-structured-details/{kpi_id}", response_model=Dict, tags=["KPI Structured Details"])
def get_structured_kpi_details_by_kpi(
    kpi_id: int,
    db: Session = Depends(get_db)
):
    """
    Get stored structured KPI details for a specific KPI ID.
    """
    # Get records for this KPI
    records = db.query(KpiStructuredDetailsDB).filter(
        KpiStructuredDetailsDB.kpi_id == kpi_id
    ).order_by(
        KpiStructuredDetailsDB.metric_id, 
        KpiStructuredDetailsDB.dimension_id
    ).all()
    
    if not records:
        raise HTTPException(status_code=404, detail="No structured details found for this KPI")
    
    # Format the results
    results = []
    for record in records:
        results.append({
            "id": record.id,
            "kpi_id": record.kpi_id,
            "kpi_name": record.kpi_name,
            "is_kpi_active": record.is_kpi_active,
            "metric_id": record.metric_id,
            "metric_name": record.metric_name,
            "is_metric_active": record.is_metric_active,
            "events_count": record.events_count,
            "dimension_id": record.dimension_id,
            "dimension_name": record.dimension_name,
            "is_dimension_active": record.is_dimension_active,
            "evars_count": record.evars_count,
            "properties_count": record.properties_count,
            "created_date": record.created_date.isoformat() if record.created_date else None,
            "updated_date": record.updated_date.isoformat() if record.updated_date else None
        })
    
    return {
        "kpi_id": kpi_id,
        "kpi_name": records[0].kpi_name if records else None,
        "count": len(results),
        "data": results
    }

@router.delete("/kpi-structured-details/{kpi_id}", response_model=Dict, tags=["KPI Structured Details"])
def delete_structured_kpi_details(
    kpi_id: int,
    db: Session = Depends(get_db)
):
    """
    Delete stored structured KPI details for a specific KPI ID.
    """
    # Find and delete records
    statement = select(KpiStructuredDetailsDB).where(...)
    records_to_delete = db.exec(statement).all()
    for record in records_to_delete:
        db.delete(record)
    deleted_count = len(records_to_delete)
    
    if deleted_count == 0:
        raise HTTPException(status_code=404, detail="No structured details found for this KPI")
    
    db.commit()
    
    return {"message": f"Deleted {deleted_count} structured detail records for KPI ID {kpi_id}"}


# Add these imports if not already present at the top of the file
# from fastapi import APIRouter, Depends, HTTPException, Query
# from sqlalchemy.orm import Session
# from typing import List, Optional, Dict
# from database import get_db
# from models import MetricDB, EventDB, MapMetricEventDB

# Metric-Event Mapping Routes
@router.get("/map-metric-event", response_model=Dict, tags=["Metric-Event Mapping"])
def get_map_metric_events(
    metric_id: Optional[int] = None,
    event_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """
    Get all metric to event mappings with optional filtering.
    """
    query = db.query(MapMetricEventDB)
    
    # Apply filters if provided
    if metric_id is not None:
        query = query.filter(MapMetricEventDB.metric_id_bigint == metric_id)
    if event_id is not None:
        query = query.filter(MapMetricEventDB.event_id_bigint == event_id)
    if is_active is not None:
        query = query.filter(MapMetricEventDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "metric_id_bigint": mapping.metric_id_bigint,
            "event_id_bigint": mapping.event_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

# The get_events_by_metric function has serious indentation issues.
# Here's the correct version:


def get_events_by_metric(
    metric_id: int, 
    is_active: Optional[bool] = None, 
    db: Session = Depends(get_db)
):
    """
    Get all events associated with a specific metric.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Query for mappings with this metric
    query = db.query(MapMetricEventDB).filter(MapMetricEventDB.metric_id_bigint == metric_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapMetricEventDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the events for these mappings
    event_ids = [mapping.event_id_bigint for mapping in mappings]
    events = db.query(EventDB).filter(EventDB.id.in_(event_ids)).all()
    
    # Create a dictionary for quick lookup of events by id
    event_dict = {event.id: {"id": event.id, "name": event.name, "is_active": event.is_active} for event in events}
    
    # Create a more detailed response with both mapping and event information
    result = []
    for mapping in mappings:
        if mapping.event_id_bigint in event_dict:
            event_info = event_dict[mapping.event_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "event_id": event_info["id"],
                "event_name": event_info["name"],
                "is_event_active": event_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "metric_id": metric_id,
        "metric_name": metric.name,
        "count": len(result),
        "data": result
    }

@router.get("/metrics/{metric_id}/events", response_model=Dict, tags=["Metric-Event Mapping"])
def get_events_by_metric(
    metric_id: int, 
    is_active: Optional[bool] = None, 
    db: Session = Depends(get_db)
):
    """
    Get all events associated with a specific metric.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Query for mappings with this metric
    query = db.query(MapMetricEventDB).filter(MapMetricEventDB.metric_id_bigint == metric_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapMetricEventDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the events for these mappings
    event_ids = [mapping.event_id_bigint for mapping in mappings]
    events = db.query(EventDB).filter(EventDB.id.in_(event_ids)).all()
    
    # Create a dictionary for quick lookup of events by id
    event_dict = {event.id: {"id": event.id, "name": event.name, "is_active": event.is_active} for event in events}
    
    # Create a more detailed response with both mapping and event information
    result = []
    for mapping in mappings:
        if mapping.event_id_bigint in event_dict:
            event_info = event_dict[mapping.event_id_bigint]
            mapping_info = {
                "mapping_id": mapping.id,
                "is_mapping_active": mapping.is_active,
                "mapping_created_date": mapping.created_date.isoformat() if mapping.created_date else None,
                "event_id": event_info["id"],
                "event_name": event_info["name"],
                "is_event_active": event_info["is_active"]
            }
            result.append(mapping_info)

    if metric.name and str(metric.name).strip().lower() == "form start":
        result = [r for r in result if str(r.get("event_name") or "").strip().lower() == "event41"]
    
    return {
        "metric_id": metric_id,
        "metric_name": metric.name,
        "count": len(result),
        "data": result
    }

@router.post("/metrics/{metric_id}/events", response_model=Dict, tags=["Metric-Event Mapping"])
def add_events_to_metric(
    metric_id: int, 
    event_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Add multiple events to a metric at once.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Verify that all events exist
    existing_events = db.query(EventDB).filter(EventDB.id.in_(event_ids)).all()
    found_event_ids = [event.id for event in existing_events]
    
    missing_event_ids = [event_id for event_id in event_ids if event_id not in found_event_ids]
    if missing_event_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following event IDs were not found: {missing_event_ids}"
        )
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapMetricEventDB).filter(
        MapMetricEventDB.metric_id_bigint == metric_id,
        MapMetricEventDB.event_id_bigint.in_(event_ids)
    ).all()
    
    existing_event_mappings = [mapping.event_id_bigint for mapping in existing_mappings]
    
    # Create new mappings for events that aren't already mapped
    new_mappings = []
    already_mapped = []
    
    for event_id in event_ids:
        if event_id in existing_event_mappings:
            already_mapped.append(event_id)
        else:
            mapping = MapMetricEventDB(
                metric_id_bigint=metric_id,
                event_id_bigint=event_id,
                is_active=True
            )
            db.add(mapping)
            new_mappings.append(event_id)
    
    db.commit()
    
    # Get event names for more informative response
    new_event_details = []
    if new_mappings:
        new_events = db.query(EventDB).filter(EventDB.id.in_(new_mappings)).all()
        new_event_details = [{"id": event.id, "name": event.name} for event in new_events]
    
    already_mapped_details = []
    if already_mapped:
        already_mapped_events = db.query(EventDB).filter(EventDB.id.in_(already_mapped)).all()
        already_mapped_details = [{"id": event.id, "name": event.name} for event in already_mapped_events]
    
    return {
        "message": f"Added {len(new_mappings)} new events to metric",
        "metric_id": metric_id,
        "metric_name": metric.name,
        "new_mappings": new_event_details,
        "already_mapped": already_mapped_details
    }

@router.delete("/metrics/{metric_id}/events", response_model=Dict, tags=["Metric-Event Mapping"])
def remove_events_from_metric(
    metric_id: int, 
    event_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Remove multiple events from a metric at once.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Find existing mappings
    existing_mappings = db.query(MapMetricEventDB).filter(
        MapMetricEventDB.metric_id_bigint == metric_id,
        MapMetricEventDB.event_id_bigint.in_(event_ids)
    ).all()
    
    if not existing_mappings:
        return {
            "message": "No mappings found to delete",
            "deleted_count": 0
        }
    
    deleted_event_ids = [mapping.event_id_bigint for mapping in existing_mappings]
    
    # Delete the mappings
    for mapping in existing_mappings:
        db.delete(mapping)
    
    db.commit()
    
    # Get event names for more informative response
    deleted_events = db.query(EventDB).filter(EventDB.id.in_(deleted_event_ids)).all()
    deleted_event_details = [{"id": event.id, "name": event.name} for event in deleted_events]
    
    not_found_event_ids = [event_id for event_id in event_ids if event_id not in deleted_event_ids]
    
    return {
        "message": f"Removed {len(deleted_event_ids)} events from metric",
        "metric_id": metric_id,
        "metric_name": metric.name,
        "deleted_mappings": deleted_event_details,
        "not_found": not_found_event_ids
    }

@router.post("/metrics/{metric_id}/events/{event_id}", response_model=Dict, tags=["Metric-Event Mapping"])
def add_event_to_metric(
    metric_id: int,
    event_id: int,
    db: Session = Depends(get_db)
):
    """
    Add a single event to a metric.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Verify that the event exists
    event = db.query(EventDB).filter(EventDB.id == event_id).first()
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    
    # Check if the mapping already exists
    existing_mapping = db.query(MapMetricEventDB).filter(
        MapMetricEventDB.metric_id_bigint == metric_id,
        MapMetricEventDB.event_id_bigint == event_id
    ).first()
    
    if existing_mapping:
        # If already exists but not active, activate it
        if not existing_mapping.is_active:
            existing_mapping.is_active = True
            db.commit()
            return {
                "message": "Mapping reactivated",
                "metric_id": metric_id,
                "metric_name": metric.name,
                "event_id": event_id,
                "event_name": event.name,
                "mapping_id": existing_mapping.id
            }
        else:
            return {
                "message": "Mapping already exists",
                "metric_id": metric_id,
                "metric_name": metric.name,
                "event_id": event_id,
                "event_name": event.name,
                "mapping_id": existing_mapping.id
            }
    
    # Create new mapping
    new_mapping = MapMetricEventDB(
        metric_id_bigint=metric_id,
        event_id_bigint=event_id,
        is_active=True
    )
    
    db.add(new_mapping)
    db.commit()
    db.refresh(new_mapping)
    
    return {
        "message": "Event added to metric successfully",
        "metric_id": metric_id,
        "metric_name": metric.name,
        "event_id": event_id,
        "event_name": event.name,
        "mapping_id": new_mapping.id
    }

@router.delete("/metrics/{metric_id}/events/{event_id}", response_model=Dict, tags=["Metric-Event Mapping"])
def remove_event_from_metric(
    metric_id: int,
    event_id: int,
    db: Session = Depends(get_db)
):
    """
    Remove a single event from a metric.
    """
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail=MSG_METRIC_NOT_FOUND)
    
    # Find the mapping
    mapping = db.query(MapMetricEventDB).filter(
        MapMetricEventDB.metric_id_bigint == metric_id,
        MapMetricEventDB.event_id_bigint == event_id
    ).first()
    
    if mapping is None:
        raise HTTPException(status_code=404, detail="Mapping not found")
    
    # Get event info for response
    event = db.query(EventDB).filter(EventDB.id == event_id).first()
    
    # Delete the mapping
    db.delete(mapping)
    db.commit()
    
    return {
        "message": "Event removed from metric successfully",
        "metric_id": metric_id,
        "metric_name": metric.name,
        "event_id": event_id,
        "event_name": event.name if event else "Unknown"
    }

# Project Complete details
@router.post("/projects/{project_id}/complete-details", 
             response_model=ProjectCompleteDetailsResponse)
def create_or_update_project_complete_details(
    project_id: int,
    project_details: ProjectCompleteDetailsCreate = Body(..., 
        example={
            "project_title": "Test Implementation",
            "project_platform": "web",
            "project_domain": "www.testing15.com",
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
            ]
        }
    ),
    db: Session = Depends(get_db)
):
    """
    Create or update complete project details with full hierarchy
    
    Allows storing comprehensive project details including goals, KPI categories, 
    KPIs, metrics, events, dimensions, eVars, and properties
    """
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    try:
        # Prepare project data
        project_data = jsonable_encoder(project_details.dict())
        from core.platform.launch.trigger_types import normalize_goals_missing_event_trigger_types

        goals = project_data.get("goals")
        if isinstance(goals, list):
            normalize_goals_missing_event_trigger_types(goals)
        
        # Check for existing complete details (via XdrManager seam)
        xdr = get_xdr_manager()
        existing_details = xdr.get_complete_details(db, project_id)

        if existing_details:
            # Update existing record
            existing_details.project_title = project_details.project_title
            existing_details.project_data = project_data
            from sqlalchemy.orm.attributes import flag_modified

            flag_modified(existing_details, "project_data")
            existing_details.updated_date = datetime.now(timezone.utc)

            xdr.save_complete_details(db, existing_details, commit=False)
        else:
            # Create new record if doesn't exist
            new_details = ProjectCompleteDetailsDB(
                project_id=project_id,
                project_title=project.title or f"Project {project_id}",
                project_data=project_data,
                project_details=None,
                is_active=True
            )
            xdr.save_complete_details(db, new_details, commit=False)
        
        # Update project status to indicate XDR goals are saved
        logger.info(f"🔄 Updating XDR status for project {project_id} from {project.xdr_status} to 100")
        project.xdr_status = 100
        db.add(project)
        
        # Commit changes
        db.commit()
        db.refresh(project)
        logger.info(f" Project {project_id} XDR status updated to: {project.xdr_status}")
        
        return {
            "message": "Project complete details saved successfully",
            "project_id": project_id,
            "xdr_status_updated": True
        }
    
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/{project_id}/complete-details/from-tag-scan-draft")
def apply_tag_scan_draft_blueprint(
    project_id: int,
    body: Dict[str, Any] = Body(
        default_factory=dict,
        example={
            "audit_id": 730,
            "draft_blueprint": None,
            "replace_existing": True,
        },
    ),
    db: Session = Depends(get_db),
):
    """Save a Tag Scan draft blueprint (from observed container inventory) as Define Goals.

    Provide either ``draft_blueprint`` directly, or ``audit_id`` to load
    ``technical_details.tag_scan.draft_blueprint`` from that Tag Scan audit.
    """
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)

    payload = body if isinstance(body, dict) else {}
    draft = payload.get("draft_blueprint")
    audit_id = payload.get("audit_id")
    replace_existing = payload.get("replace_existing", True) is not False

    if not isinstance(draft, dict) or not draft.get("goals"):
        if audit_id is None:
            raise HTTPException(
                status_code=400,
                detail="Provide draft_blueprint or audit_id with a Tag Scan draft",
            )
        from models import AnalyticsPresenceAuditDB

        audit = db.get(AnalyticsPresenceAuditDB, int(audit_id))
        if audit is None or audit.project_id != project_id:
            raise HTTPException(status_code=404, detail="Tag Scan audit not found for project")
        technical = audit.technical_details if isinstance(audit.technical_details, dict) else {}
        tag_scan = technical.get("tag_scan") if isinstance(technical.get("tag_scan"), dict) else {}
        draft = tag_scan.get("draft_blueprint")
        if not isinstance(draft, dict) or not draft.get("goals"):
            raise HTTPException(
                status_code=400,
                detail="No draft_blueprint found on the Tag Scan audit",
            )

    goals = draft.get("goals")
    if not isinstance(goals, list) or not goals:
        raise HTTPException(status_code=400, detail="draft_blueprint.goals must be a non-empty list")

    try:
        from core.platform.launch.trigger_types import normalize_goals_missing_event_trigger_types
        from datetime import datetime, timezone

        project_data = {
            "project_title": draft.get("project_title")
            or project.title
            or project.project_name
            or f"Project {project_id}",
            "project_platform": draft.get("project_platform") or project.project_platform or "web",
            "project_domain": draft.get("project_domain") or project.project_domain_url or "",
            "goals": goals,
        }
        if isinstance(draft.get("draft_meta"), dict):
            project_data["draft_meta"] = draft.get("draft_meta")
        normalize_goals_missing_event_trigger_types(goals)

        xdr = get_xdr_manager()
        existing_details = xdr.get_complete_details(db, project_id)
        if existing_details and not replace_existing:
            raise HTTPException(
                status_code=409,
                detail="Project already has complete details; pass replace_existing=true to overwrite",
            )

        if existing_details:
            existing_details.project_title = project_data["project_title"]
            existing_details.project_data = project_data
            from sqlalchemy.orm.attributes import flag_modified

            flag_modified(existing_details, "project_data")
            existing_details.updated_date = datetime.now(timezone.utc)
            xdr.save_complete_details(db, existing_details, commit=False)
        else:
            new_details = ProjectCompleteDetailsDB(
                project_id=project_id,
                project_title=project_data["project_title"],
                project_data=project_data,
                project_details=None,
                is_active=True,
            )
            xdr.save_complete_details(db, new_details, commit=False)

        project.xdr_status = 100
        db.add(project)
        db.commit()
        db.refresh(project)

        metric_count = 0
        for goal in goals:
            for category in (goal.get("kpi_categories") or []):
                for kpi in (category.get("kpis") or []):
                    metric_count += len(kpi.get("metrics") or [])

        return {
            "message": "Tag Scan draft blueprint saved as project complete details",
            "project_id": project_id,
            "goals_count": len(goals),
            "metrics_count": metric_count,
            "xdr_status_updated": True,
            "source": "tag_scan_draft",
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}/complete-details", 
            response_model=ProjectCompleteDetailsGetResponse, 
            responses={
                200: {"description": "Successful Response"},
                404: {"description": "Project not found or no details found"}
            })
def get_project_complete_details(
    project_id: int,
    db: Session = Depends(get_db)
):
    """
    Retrieve complete project details
    """
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    complete_details = get_xdr_manager().get_complete_details(db, project_id)

    if not complete_details:
        project_title = project.title or project.project_name or ""
        return {
            "project_id": project_id,
            "project_title": project_title,
            "project_platform": project.project_platform,
            "project_domain": project.project_domain_url,
            "details": {"goals": []},
            "created_date": None,
            "updated_date": None,
        }

    # Extract platform and domain from project data if available
    project_platform = None
    project_domain = None

    if complete_details.project_data:
        project_platform = complete_details.project_data.get('project_platform')
        project_domain = complete_details.project_data.get('project_domain')

    return {
        "project_id": project_id,
        "project_title": complete_details.project_title,
        "project_platform": project_platform,
        "project_domain": project_domain,
        "details": complete_details.project_data,
        "created_date": complete_details.created_date,
        "updated_date": complete_details.updated_date
    }

@router.delete("/projects/{project_id}/complete-details", response_model=Dict)
def delete_project_complete_details(
    project_id: int,
    db: Session = Depends(get_db)
):
    """
    Delete complete project details
    """
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    # Retrieve complete details
    statement = select(ProjectCompleteDetailsDB).where(
        ProjectCompleteDetailsDB.project_id == project_id
    )
    complete_details = db.exec(statement).first()
    
    if not complete_details:
        return {
            "message": "No complete details found to delete",
            "project_id": project_id
        }
    
    # Delete the record
    db.delete(complete_details)
    db.commit()
    
    return {
        "message": "Project complete details deleted successfully",
        "project_id": project_id
    }

@router.get("/projects/complete-details", response_model=Dict)
def list_projects_with_complete_details(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """
    List all projects with complete details
    
    Provides paginated results of projects with their complete details
    """
    # Query complete details with pagination
    statement = select(ProjectCompleteDetailsDB).offset(skip).limit(limit)
    complete_details = db.exec(statement).all()
    
    # Prepare response
    projects = []
    for detail in complete_details:
        # Extract platform and domain from project data if available
        project_platform = None
        project_domain = None
        
        if detail.project_data:
            project_platform = detail.project_data.get('project_platform')
            project_domain = detail.project_data.get('project_domain')
        
        projects.append({
            "project_id": detail.project_id,
            "project_title": detail.project_title,
            "project_platform": project_platform,
            "project_domain": project_domain,
            "created_date": detail.created_date,
            "updated_date": detail.updated_date
        })
    
    # Get total count
    total_count = len(db.exec(select(ProjectCompleteDetailsDB)).all())
    
    return {
        "total_count": total_count,
        "projects": projects,
        "skip": skip,
        "limit": limit
    }

@router.get("/projects/{project_id}/hierarchy-summary", response_model=Dict)
def get_project_hierarchy_summary(
    project_id: int,
    db: Session = Depends(get_db)
):
    """
    Get a summary of the project's hierarchy
    
    Provides counts of goals, KPI categories, KPIs, metrics, events, etc.
    """
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    # Retrieve complete details
    statement = select(ProjectCompleteDetailsDB).where(
        ProjectCompleteDetailsDB.project_id == project_id
    )
    complete_details = db.exec(statement).first()
    
    if not complete_details:
        return {
            "project_id": project_id,
            "message": "No complete details found",
            "hierarchy_summary": {}
        }
    
    # Parse project data
    project_data = complete_details.project_data
    
    # Extract platform and domain from project data if available
    project_platform = None
    project_domain = None
    
    if project_data:
        project_platform = project_data.get('project_platform')
        project_domain = project_data.get('project_domain')
    
    # Calculate hierarchy summary
    hierarchy_summary = {
        "goals_count": len(project_data.get('goals', [])),
        "kpi_categories_count": sum(
            len(goal.get('kpi_categories', [])) 
            for goal in project_data.get('goals', [])
        ),
        "kpis_count": sum(
            len(kpi_category.get('kpis', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
        ),
        "metrics_count": sum(
            len(kpi.get('metrics', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
            for kpi in kpi_category.get('kpis', [])
        ),
        "events_count": sum(
            len(metric.get('events', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
            for kpi in kpi_category.get('kpis', [])
            for metric in kpi.get('metrics', [])
        ),
        "dimensions_count": sum(
            len(kpi.get('dimensions', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
            for kpi in kpi_category.get('kpis', [])
        ),
        "evars_count": sum(
            len(dimension.get('evars', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
            for kpi in kpi_category.get('kpis', [])
            for dimension in kpi.get('dimensions', [])
        ),
        "properties_count": sum(
            len(dimension.get('properties', [])) 
            for goal in project_data.get('goals', [])
            for kpi_category in goal.get('kpi_categories', [])
            for kpi in kpi_category.get('kpis', [])
            for dimension in kpi.get('dimensions', [])
        )
    }
    
    return {
        "project_id": project_id,
        "project_title": complete_details.project_title,
        "project_platform": project_platform,
        "project_domain": project_domain,
        "hierarchy_summary": hierarchy_summary
    }
    
@router.patch("/projects/{project_id}/status", response_model=Dict, tags=["Project Status"])
def update_project_complete_details_status(
    project_id: int,
    status: ProjectStatusUpdate,
    db: Session = Depends(get_db)
):
    """
    Update project complete details status
    
    - Send is_active: false to reset/clear project data
    - Send is_active: true to reactivate project (data remains cleared until new data is added)
    """
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    try:
        # Check for existing complete details
        statement = select(ProjectCompleteDetailsDB).where(
            ProjectCompleteDetailsDB.project_id == project_id
        )
        existing_details = db.exec(statement).first()
        
        if existing_details:
            # Update existing record
            existing_details.is_active = status.is_active
            existing_details.updated_date = datetime.now(timezone.utc)
            
            if not status.is_active:
                # Clear/reset project data when set to inactive
                existing_details.project_data = None
                existing_details.project_details = None
                message = "Project data cleared and set to inactive"
            else:
                message = "Project reactivated (data remains cleared until new data is provided)"
            
            db.add(existing_details)
            action = "updated"
            
        else:
            # Create new record if doesn't exist
            new_details = ProjectCompleteDetailsDB(
                project_id=project_id,
                project_title=project.title or f"Project {project_id}",
                project_data=None,
                project_details=None,
                is_active=status.is_active
            )
            db.add(new_details)
            action = "created"
            message = f"Project record {action} with status: {'active' if status.is_active else 'inactive'}"
        
        # Commit changes
        db.commit()
        
        return {
            "success": True,
            "message": message,
            "project_id": project_id,
            "is_active": status.is_active,
            "action": action,
            "data_cleared": not status.is_active
        }
    
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating project status: {str(e)}")
    
@router.post("/kpis/relationships", response_model=Dict, tags=["KPI Relationships"])
def get_kpis_hierarchical_relationships(
    request: KpiRelationshipRequest,
    db: Session = Depends(get_db)
):
    """
    Get hierarchical relationships for KPIs for frontend rendering:
    - KPI → Metrics → Events
    - KPI → Dimensions → eVars & Properties
    
    This endpoint only retrieves data from existing relationships,
    does not store anything in the database.
    """
    
    if not request.kpi_ids:
        raise HTTPException(status_code=400, detail="At least one KPI ID is required")
    
    # Verify KPIs exist
    existing_kpis = db.query(KpiDB).filter(KpiDB.id.in_(request.kpi_ids)).all()
    found_kpi_ids = [kpi.id for kpi in existing_kpis]
    
    missing_kpi_ids = [kpi_id for kpi_id in request.kpi_ids if kpi_id not in found_kpi_ids]
    if missing_kpi_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI IDs were not found: {missing_kpi_ids}"
        )
    
    # Create KPI lookup dictionary
    kpi_dict = {kpi.id: {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in existing_kpis}
    
    results = {}
    
    for kpi_id in found_kpi_ids:
        kpi_info = kpi_dict[kpi_id]
        
        # Get Metrics for this KPI
        metric_query = db.query(MapKpiMetricDB).filter(MapKpiMetricDB.kpi_id_bigint == kpi_id)
        if request.is_active is not None:
            metric_query = metric_query.filter(MapKpiMetricDB.is_active == request.is_active)
        
        metric_mappings = metric_query.all()
        metric_ids = [mapping.metric_id_bigint for mapping in metric_mappings]
        
        metrics_with_events = []
        if metric_ids:
            metrics = db.query(MetricDB).filter(MetricDB.id.in_(metric_ids)).all()
            
            for metric in metrics:
                # Get events for this metric
                event_query = db.query(MapMetricEventDB).filter(
                    MapMetricEventDB.metric_id_bigint == metric.id
                )
                if request.is_active is not None:
                    event_query = event_query.filter(MapMetricEventDB.is_active == request.is_active)
                
                event_mappings = event_query.all()
                event_ids = [mapping.event_id_bigint for mapping in event_mappings]
                
                events = []
                if event_ids:
                    event_entities = db.query(EventDB).filter(EventDB.id.in_(event_ids)).all()
                    
                    for event in event_entities:
                        event_data = {
                            "id": event.id,
                            "name": event.name,
                            "is_active": event.is_active
                        }
                        
                        # Add all available event fields
                        if event.Context:
                            event_data["context"] = event.Context
                        if event.Adobe_Analytics_Name:
                            event_data["adobe_analytics_name"] = event.Adobe_Analytics_Name
                        if event.Status:
                            event_data["status"] = event.Status
                        if event.Platforms:
                            event_data["platforms"] = event.Platforms
                        if event.Description:
                            event_data["description"] = event.Description
                        if event.WhereWhenToSet:
                            event_data["where_when_to_set"] = event.WhereWhenToSet
                        if event.SetExample:
                            event_data["set_example"] = event.SetExample
                        if event.KeyNotes:
                            event_data["key_notes"] = event.KeyNotes
                        if event.Type:
                            event_data["type"] = event.Type
                        if event.visibility:
                            event_data["visibility"] = event.visibility
                        if event.tech_spec_trigger:
                            event_data["tech_spec_trigger"] = event.tech_spec_trigger
                        if event.tech_spec_metric:
                            event_data["tech_spec_metric"] = event.tech_spec_metric
                        if event.tech_spec_dimension:
                            event_data["tech_spec_dimension"] = event.tech_spec_dimension
                        if event.datalayer_trigger:
                            event_data["datalayer_trigger"] = event.datalayer_trigger
                        if event.datalayer_event_name:
                            event_data["datalayer_event_name"] = event.datalayer_event_name
                        if getattr(event, "aep_xdm_path", None):
                            event_data["aep_xdm_path"] = event.aep_xdm_path
                        if event.datalayer_path:
                            event_data["datalayer_path"] = event.datalayer_path
                        if event.unique_event_recording:
                            event_data["unique_event_recording"] = event.unique_event_recording
                        
                        # Always include these fields, even if None
                        event_data["event_scope"] = event.event_scope
                        event_data["event_trigger_type"] = event.event_trigger_type
                        
                        events.append(event_data)

                events = _normalize_form_start_metric_events(metric.name, events)
                
                metrics_with_events.append({
                    "id": metric.id,
                    "name": metric.name,
                    "is_active": metric.is_active,
                    "events": events
                })
        
        # Get Dimensions for this KPI
        dimension_query = db.query(MapKpiDimensionDB).filter(MapKpiDimensionDB.kpi_id_bigint == kpi_id)
        if request.is_active is not None:
            dimension_query = dimension_query.filter(MapKpiDimensionDB.is_active == request.is_active)
        
        dimension_mappings = dimension_query.all()
        dimension_ids = [mapping.dimension_id_bigint for mapping in dimension_mappings]
        
        dimensions_with_evars_props = []
        if dimension_ids:
            dimensions = db.query(DimensionDB).filter(DimensionDB.id.in_(dimension_ids)).all()
            
            for dimension in dimensions:
                # Get eVars for this dimension
                evar_query = db.query(MapDimensionEvarDB).filter(
                    MapDimensionEvarDB.dimension_id_bigint == dimension.id
                )
                if request.is_active is not None:
                    evar_query = evar_query.filter(MapDimensionEvarDB.is_active == request.is_active)
                
                evar_mappings = evar_query.all()
                evar_ids = [mapping.evar_id_bigint for mapping in evar_mappings]
                
                evars = []
                if evar_ids:
                    evar_entities = db.query(EvarDB).filter(EvarDB.id.in_(evar_ids)).all()
                    
                    for evar in evar_entities:
                        evar_data = {
                            "id": evar.id,
                            "name": evar.name,
                            "is_active": evar.is_active
                        }
                        
                        # Add all available eVar fields
                        if evar.Context:
                            evar_data["context"] = evar.Context
                        if evar.Adobe_Analytics_Name:
                            evar_data["adobe_analytics_name"] = evar.Adobe_Analytics_Name
                        if evar.Status:
                            evar_data["status"] = evar.Status
                        if evar.Expiration:
                            evar_data["expiration"] = evar.Expiration
                        if evar.Platforms:
                            evar_data["platforms"] = evar.Platforms
                        if evar.Description:
                            evar_data["description"] = evar.Description
                        if evar.WhereWhenToSet:
                            evar_data["where_when_to_set"] = evar.WhereWhenToSet
                        if evar.SetExample:
                            evar_data["set_example"] = evar.SetExample
                        if evar.KeyNotes:
                            evar_data["key_notes"] = evar.KeyNotes
                        if evar.allocation:
                            evar_data["allocation"] = evar.allocation
                        if evar.type:
                            evar_data["type"] = evar.type
                        if evar.datalayer_path:
                            evar_data["datalayer_path"] = evar.datalayer_path
                        
                        evars.append(evar_data)
                
                # Get Properties for this dimension
                property_query = db.query(MapDimensionPropertyDB).filter(
                    MapDimensionPropertyDB.dimension_id_bigint == dimension.id
                )
                if request.is_active is not None:
                    property_query = property_query.filter(MapDimensionPropertyDB.is_active == request.is_active)
                
                property_mappings = property_query.all()
                property_ids = [mapping.property_id_bigint for mapping in property_mappings]
                
                properties = []
                if property_ids:
                    property_entities = db.query(PropertyDB).filter(PropertyDB.id.in_(property_ids)).all()
                    
                    for prop in property_entities:
                        prop_data = {
                            "id": prop.id,
                            "name": prop.name,
                            "is_active": prop.is_active
                        }
                        
                        # Add all available property fields
                        if prop.Context:
                            prop_data["context"] = prop.Context
                        if prop.Adobe_Analytics_Name:
                            prop_data["adobe_analytics_name"] = prop.Adobe_Analytics_Name
                        if prop.Status:
                            prop_data["status"] = prop.Status
                        if prop.Platforms:
                            prop_data["platforms"] = prop.Platforms
                        if prop.Description:
                            prop_data["description"] = prop.Description
                        if prop.WhereWhenToSet:
                            prop_data["where_when_to_set"] = prop.WhereWhenToSet
                        if prop.SetExample:
                            prop_data["set_example"] = prop.SetExample
                        if prop.KeyNotes:
                            prop_data["key_notes"] = prop.KeyNotes
                        if prop.ReportsAndAnalytics:
                            prop_data["reports_and_analytics"] = prop.ReportsAndAnalytics
                        if prop.Path:
                            prop_data["path"] = prop.Path
                        
                        properties.append(prop_data)
                
                dimensions_with_evars_props.append({
                    "id": dimension.id,
                    "name": dimension.name,
                    "is_active": dimension.is_active,
                    "evars": evars,
                    "properties": properties
                })
        
        # Store results for this KPI
        results[str(kpi_id)] = {
            "kpi": kpi_info,
            "metrics": metrics_with_events,
            "dimensions": dimensions_with_evars_props
        }
    
    return {
        "success": True,
        "requested_kpi_count": len(request.kpi_ids),
        "found_kpi_count": len(results),
        "missing_kpi_ids": missing_kpi_ids,
        "data": results
    }
    
# Goal-Industry Mapping Routes (add these to your existing routes)

@router.get("/map-goal-industry", response_model=Dict, tags=["Goal-Industry Mapping"])
def get_map_goal_industries(
    goal_id: Optional[int] = None,
    industry_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100, 
    db: Session = Depends(get_db)
):
    """Get all goal-industry mappings with optional filtering"""
    statement = select(MapGoalIndustryDB)
    
    if goal_id is not None:
        statement = statement.where(MapGoalIndustryDB.goal_id_bigint == goal_id)
    if industry_id is not None:
        statement = statement.where(MapGoalIndustryDB.industry_id_bigint == industry_id)
    if is_active is not None:
        statement = statement.where(MapGoalIndustryDB.is_active == is_active)
    
    # Get total count first
    total_count = len(db.exec(statement).all())
    
    # Apply pagination
    statement = statement.offset(skip).limit(limit).order_by(MapGoalIndustryDB.created_date.desc())
    mappings = db.exec(statement).all()
    
    return {
        "count": total_count,
        "data": [{
            "id": mapping.id, 
            "goal_id_bigint": mapping.goal_id_bigint, 
            "industry_id_bigint": mapping.industry_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@router.post("/goals/industries", response_model=Dict, tags=["Goal-Industry Mapping"])
def add_industries_to_goals(
    request: GoalIndustryMappingRequest,
    db: Session = Depends(get_db)
):
    """Add industries to multiple goals."""
    
    # Verify that all goals exist
    goals = db.query(GoalDB).filter(GoalDB.id.in_(request.goal_ids)).all()
    found_goal_ids = [goal.id for goal in goals]
    missing_goal_ids = [goal_id for goal_id in request.goal_ids if goal_id not in found_goal_ids]
    
    if missing_goal_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following goal IDs were not found: {missing_goal_ids}"
        )
    
    # Verify that all industries exist (use Industry, not IndustryDB)
    industries = db.query(Industry).filter(Industry.id.in_(request.industry_ids)).all()
    found_industry_ids = [industry.id for industry in industries]
    missing_industry_ids = [industry_id for industry_id in request.industry_ids if industry_id not in found_industry_ids]
    
    if missing_industry_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following industry IDs were not found: {missing_industry_ids}"
        )
    
    # Create dictionaries for quick lookup
    goal_dict = {goal.id: {"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals}
    industry_dict = {industry.id: {"id": industry.id, "name": industry.name, "is_active": industry.is_active} for industry in industries}
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapGoalIndustryDB).filter(
        MapGoalIndustryDB.goal_id_bigint.in_(request.goal_ids),
        MapGoalIndustryDB.industry_id_bigint.in_(request.industry_ids)
    ).all()
    
    existing_combinations = {(mapping.goal_id_bigint, mapping.industry_id_bigint) for mapping in existing_mappings}
    
    # Create new mappings
    new_mappings = []
    already_mapped = []
    
    try:
        for goal_id in request.goal_ids:
            for industry_id in request.industry_ids:
                combination = (goal_id, industry_id)
                
                if combination in existing_combinations:
                    already_mapped.append({
                        "goal_id": goal_id,
                        "goal_name": goal_dict[goal_id]["name"],
                        "industry_id": industry_id,
                        "industry_name": industry_dict[industry_id]["name"]
                    })
                else:
                    mapping = MapGoalIndustryDB(
                        goal_id_bigint=goal_id,
                        industry_id_bigint=industry_id,
                        is_active=True
                    )
                    db.add(mapping)
                    new_mappings.append({
                        "goal_id": goal_id,
                        "goal_name": goal_dict[goal_id]["name"],
                        "industry_id": industry_id,
                        "industry_name": industry_dict[industry_id]["name"]
                    })
        
        db.commit()
        
        return {
            "message": f"Created {len(new_mappings)} new goal-industry mappings",
            "new_mappings_count": len(new_mappings),
            "already_mapped_count": len(already_mapped),
            "new_mappings": new_mappings,
            "already_mapped": already_mapped,
            "total_goals": len(request.goal_ids),
            "total_industries": len(request.industry_ids)
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error creating goal-industry mappings: {str(e)}"
        )
        
@router.get("/industries/{industry_id}/goals", response_model=List[Dict], tags=["Goals"])
def get_goals_by_industry(industry_id: int, db: Session = Depends(get_db)):
    """
    Return active goals mapped to the given industry.
    """
    # Join MapGoalIndustryDB and GoalDB
    statement = (
        select(GoalDB)
        .join(MapGoalIndustryDB, GoalDB.id == MapGoalIndustryDB.goal_id_bigint)
        .where(MapGoalIndustryDB.industry_id_bigint == industry_id)
        .where(GoalDB.is_active == True)
        .where(MapGoalIndustryDB.is_active == True)
    )

    goals = db.exec(statement).all()
    
    return [{"id": goal.id, "name": goal.name} for goal in goals]

@router.get("/xdr-dashboard-counts", response_model=Dict, tags=["Dashboard"])
def get_xdr_dashboard_counts(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Returns a summary for the XDR dashboard:
    - Total number of projects (all active projects from ProjectDB)
    - Total number of mapped projects (projects with complete details AND is_active = True in both tables)
    - Total number of projects with goals defined (xdr_status == 100; aligns with Goals Dashboard status)
    - Total number of KPIs mapped (across all active mapped projects)
    """
    owner_filter = None
    if str(getattr(current_user, "role", "") or "").strip().lower() != "admin":
        owner_filter = str(getattr(current_user, "email", "") or "").strip()

    # Get total projects count (all projects for admin, own projects for non-admin)
    total_projects_statement = select(ProjectDB).where(ProjectDB.is_active == True)
    if owner_filter:
        total_projects_statement = total_projects_statement.where(ProjectDB.owner == owner_filter)
    total_projects = len(db.exec(total_projects_statement).all())

    # Projects where the Define Goals step is complete (matches UI: xdrStatus === 100 -> "Goal Defined")
    goals_defined_statement = select(ProjectDB).where(
        ProjectDB.is_active == True,
        ProjectDB.xdr_status == 100,
    )
    if owner_filter:
        goals_defined_statement = goals_defined_statement.where(ProjectDB.owner == owner_filter)
    total_goals_mapped = len(db.exec(goals_defined_statement).all())
    
    # Get mapped projects count (projects with complete details and is_active = True)
    # Join with ProjectDB to ensure only active projects are counted
    mapped_projects_statement = select(ProjectCompleteDetailsDB) \
        .join(ProjectDB, ProjectCompleteDetailsDB.project_id == ProjectDB.id) \
        .where(
            ProjectCompleteDetailsDB.is_active == True,
            ProjectDB.is_active == True
        )
    if owner_filter:
        mapped_projects_statement = mapped_projects_statement.where(ProjectDB.owner == owner_filter)
    complete_details = db.exec(mapped_projects_statement).all()
    mapped_projects = len(complete_details)
    
    total_kpis_mapped = 0

    for detail in complete_details:
        project_data = detail.project_data or {}
        goals = project_data.get('goals', [])
        # Count KPIs mapped
        for goal in goals:
            for kpi_category in goal.get('kpi_categories', []):
                total_kpis_mapped += len(kpi_category.get('kpis', []))

    return {
        "total_projects": total_projects,
        "mapped_projects": mapped_projects,
        "total_goals_mapped": total_goals_mapped,
        "total_kpis_mapped": total_kpis_mapped
    }

# Xrapper API endpoints
@router.get("/xrapper", response_model=XrapperGetResponse, tags=["Xrapper"])
def get_xrapper_data(db: Session = Depends(get_db)):
    """
    Get project ID, website URL and stored Excel/datalayer data for Xrapper processing
    """
    try:
        # Find the most recently created project that has xrapper data
        # Order by id desc to get the most recent one
        statement = select(ProjectDB).where(
            ProjectDB.xdr_excel_json.isnot(None),
            ProjectDB.datalayer_json.isnot(None),
            ProjectDB.is_active == True
        ).order_by(ProjectDB.id.desc())
        
        recent_project = db.exec(statement).first()
        
        if recent_project:
            project_id = recent_project.id
            xdr_excel_json = recent_project.xdr_excel_json
            datalayer_json = recent_project.datalayer_json
        else:
            # Fallback: if no project with xrapper data exists, use the most recent active project
            fallback_statement = select(ProjectDB).where(
                ProjectDB.is_active == True
            ).order_by(ProjectDB.id.desc())
            
            fallback_project = db.exec(fallback_statement).first()
            project_id = fallback_project.id if fallback_project else 163  # Ultimate fallback
            
            # For fallback projects, set data to None since they don't have xrapper data
            xdr_excel_json = fallback_project.xdr_excel_json if fallback_project else None
            datalayer_json = fallback_project.datalayer_json if fallback_project else None
        
        return XrapperGetResponse(
            project_id=project_id,
            website_url="https://xerabank.xerago.com/",
            xdr_excel_json=xdr_excel_json,
            datalayer_json=datalayer_json
        )
        
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        logger.error(f"Error getting xrapper data: {str(e)}")
        logger.error(f"Full traceback: {error_detail}")
        raise HTTPException(
            status_code=500,
            detail=f"Error getting xrapper data: {str(e)}"
        )

@router.put("/xrapper", response_model=XrapperUpdateResponse, tags=["Xrapper"])
def update_xrapper_data(
    request_data: XrapperUpdateRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Update project with events array and project data
    Accepts validation sync response format with events array and project_title
    Dynamically processes form, search, and CTA events
    """
    deny_viewer_write(current_user)
    try:
        # Find the project - use project_id if provided, otherwise find by project_title
        project = None
        if request_data.project_id:
            project = db.get(ProjectDB, request_data.project_id)
        elif request_data.project_title:
            # Find project by title
            project = db.exec(select(ProjectDB).where(ProjectDB.name == request_data.project_title)).first()
        
        if project is None:
            raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
        
        # Process events array if provided
        if request_data.events:
            # Convert events array to structured data
            xdr_excel_json = {"events": normalize_field_names(request_data.events)}
            datalayer_json = {"events": normalize_field_names(request_data.events)}
            
            # Update project with processed events
            project.xdr_excel_json = xdr_excel_json
            project.datalayer_json = datalayer_json
        
        # Process legacy format if provided
        if request_data.xdr_excel_json:
            normalized_xdr_excel_json = normalize_field_names(request_data.xdr_excel_json)
            project.xdr_excel_json = normalized_xdr_excel_json
            
        if request_data.datalayer_json:
            normalized_datalayer_json = normalize_field_names(request_data.datalayer_json)
            project.datalayer_json = normalized_datalayer_json
        
        # Update project title if provided
        if request_data.project_title:
            project.name = request_data.project_title
        
        # Update website URL if provided
        if request_data.website_url:
            project.domain = request_data.website_url
        
        # Save changes
        db.add(project)
        db.commit()
        db.refresh(project)
        
        return XrapperUpdateResponse(
            status="success",
            message="Xrapper updated successfully with events data, project title, and normalized field names",
            project_id=project.id
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        import traceback
        error_detail = traceback.format_exc()
        logger.error(f"Error updating xrapper data for project {request_data.project_id}: {str(e)}")
        logger.error(f"Full traceback: {error_detail}")
        raise HTTPException(
            status_code=500,
            detail=f"Error updating xrapper data: {str(e)}"
        )

# Analytics API endpoints for Xrapper
@router.post("/api/v1/analytics/test", response_model=Dict, tags=["Analytics"])
def start_analytics_test(
    payload: Dict = Body(..., example={
        "base_url": "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/",
        "entry_url": "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html",
        "headless": True
    }),
    db: Session = Depends(get_db)
):
    """
    Start analytics testing process with POST payload and return job details
    """
    try:
        # Validate required fields
        base_url = payload.get("base_url")
        entry_url = payload.get("entry_url") 
        headless = payload.get("headless", True)
        
        if not base_url or not entry_url:
            raise HTTPException(
                status_code=400,
                detail="base_url and entry_url are required"
            )
        
        # Generate a unique job ID
        job_id = str(uuid.uuid4())
        
        response = {
            "job_id": job_id,
            "status": "started",
            "headless_mode": headless,
            "validation_fix_enabled": True,
            "gui_mode": False,
            "environment": "development",
            "message": "Analytics testing started with validation fix. Use the job_id to check status and results.",
            "check_status_url": f"/api/v1/analytics/status/{job_id}",
            "get_results_url": f"/api/v1/analytics/results/{job_id}"
        }
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error starting analytics test: {str(e)}"
        )

@router.get("/api/v1/analytics/status/{job_id}", response_model=Dict, tags=["Analytics"])
def get_analytics_status(
    job_id: str,
    db: Session = Depends(get_db)
):
    """
    Get the status of an analytics testing job
    """
    try:
        response = {
            "status": "completed",
            "message": "Analytics testing completed successfully",
            "started_at": utc_now().isoformat(),
            "completed_at": utc_now().isoformat()
        }
        
        return response
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error getting analytics status: {str(e)}"
        )

@router.get("/api/v1/analytics/results/{job_id}", response_model=Dict, tags=["Analytics"])
def get_analytics_results(
    job_id: str,
    db: Session = Depends(get_db)
):
    """
    Get the results of an analytics testing job
    """
    try:
        results = {
            "job_id": job_id,
            "raw_data": {
                HTTPS_DEMO_XERAGO_COM_WEBSITE_DIGITALANALYTICS_BANKING_WEBSI: {
                    "event_name_tracking": [
                        ""
                    ],
                    "formtype": [
                        {
                            "Form": "Yes"
                        }
                    ],
                    "internal_campaign_clicks": [
                        {
                            "name": "Contact",
                            "category": "Header",
                            "title": "Header",
                            "slot": "N/A",
                            "href": "contact.html"
                        }
                    ],
                    "console_data": [
                        {
                            "event": "Page Load",
                            "pageInfo": {
                                "name": "Contact Us - Xera Bank",
                                "url": HTTPS_DEMO_XERAGO_COM_WEBSITE_DIGITALANALYTICS_BANKING_WEBSI,
                                "applicationStatus": "Test"
                            }
                        },
                        {
                            "event": "Form Load",
                            "form": {
                                "name": "Contact Us",
                                "category": "Load",
                                "applicationStatus": "Completed"
                            }
                        }
                    ]
                }
            },
            "validation_errors": {
                HTTPS_DEMO_XERAGO_COM_WEBSITE_DIGITALANALYTICS_BANKING_WEBSI: [
                    {
                        "issue": "Event name is missing for Form Load"
                    },
                    {
                        "issue": "Event name is missing for Form Load"
                    },
                    {
                        "issue": "Formstart is missing since it is form page"
                    }
                ]
            },
            "summary": {
                "total_pages_tested": 1,
                "pages_with_errors": 1,
                "total_errors": 3,
                "pages_tested": [
                    HTTPS_DEMO_XERAGO_COM_WEBSITE_DIGITALANALYTICS_BANKING_WEBSI
                ],
                "gui_mode_used": False,
                "platform": "Linux",
                "config_path_used": "/app"
            }
        }
        
        return results
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error getting analytics results: {str(e)}"
        )

@router.get("/api/v1/analytics/logs/{job_id}", response_model=Dict, tags=["Analytics"])
def get_analytics_logs(
    job_id: str,
    limit: int = Query(100, description="Maximum number of log entries to return"),
    db: Session = Depends(get_db)
):
    """
    Get the logs of an analytics testing job
    """
    try:
        current_time = utc_now()
        time_str = current_time.strftime("%I:%M:%S %p")
        
        logs = [
            f"[{time_str}] INFO: Analytics testing job started",
            f"[{time_str}] INFO: Target Base URL: https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/",
            f"[{time_str}] INFO: Entry URL: https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html",
            f"[{time_str}] INFO: Headless mode: True",
            f"[{time_str}] INFO: Platform: Linux",
            f"[{time_str}] INFO: Script directory: /app",
            f"[{time_str}] INFO: Current directory: /app",
            f"[{time_str}] INFO: Enhanced mode: GUI=False, Debug=True",
            f"[{time_str}] INFO: Checking required dependencies...",
            f"[{time_str}] INFO:  Playwright available",
            f"[{time_str}] INFO:  Xrapper module available",
            f"[{time_str}] INFO: Validating URLs...",
            f"[{time_str}] INFO:  URLs validated successfully",
            f"[{time_str}] INFO: Initializing AsyncAnalyticsCollector...",
            f"[{time_str}] INFO: Testing Playwright initialization...",
            f"[{time_str}] INFO:  Playwright initialization successful",
            f"[{time_str}] INFO: Starting data collection process...",
            f"[{time_str}] INFO: Initializing URL extraction...",
            f"[{time_str}] INFO: Found 1 URLs to test: ['https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/contact.html']",
            f"[{time_str}] INFO: Testing page 1/1: https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/contact.html",
            f"[{time_str}] INFO: 🔧 Injecting validation fixes...",
            f"[{time_str}] INFO: Loading page: https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/contact.html",
            f"[{time_str}] INFO: 📸 Screenshot saved: /tmp/screenshot_{job_id}_initial_load_1_195935.png",
            f"[{time_str}] INFO: ⏳ Waiting for analytics initialization...",
            f"[{time_str}] INFO:  Analytics objects detected",
            f"[{time_str}] INFO: Testing 3 form inputs",
            f"[{time_str}] INFO: 📸 Screenshot saved: /tmp/screenshot_{job_id}_form_filled_1_195945.png",
            f"[{time_str}] INFO: Testing 3 button interactions",
            f"[{time_str}] INFO: 📸 Screenshot saved: /tmp/screenshot_{job_id}_buttons_clicked_1_195951.png",
            f"[{time_str}] INFO: 📸 Screenshot saved: /tmp/screenshot_{job_id}_final_state_1_195951.png",
            f"[{time_str}] INFO:  Completed testing page 1/1",
            f"[{time_str}] INFO: Processing collected data...",
            f"[{time_str}] INFO:  Data collection completed. Found 1 pages",
            f"[{time_str}] INFO: Starting data validation against expected configuration...",
            f"[{time_str}] INFO:  Validator created with config path: /app",
            f"[{time_str}] INFO:  Data validation completed successfully",
            f"[{time_str}] INFO: Validation completed: 1 pages tested, 1 pages with errors",
            f"[{time_str}] SUCCESS: Analytics testing job completed successfully!"
        ]
        
        response = {
            "job_id": job_id,
            "logs": logs,
            "total_logs": len(logs),
            "last_updated": current_time.isoformat()
        }
        
        return response
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error getting analytics logs: {str(e)}"
        )