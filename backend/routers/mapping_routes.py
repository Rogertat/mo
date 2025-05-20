from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Dict
from database import get_db
from models import (
    MapGoalKpiDB, MapGoalKpiCategoryDB, MapKpiCategoryKpiDB, 
    MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB,
    MapDimensionEvarDB, MapDimensionPropertyDB, 
    GoalDB, KpiCategoryDB, KpiDB, MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB
)
from schemas import (
    MapGoalKpiCreate, MapGoalKpiUpdate,
    MapGoalKpiCategoryCreate, MapGoalKpiCategoryUpdate,
    MapKpiCategoryKpiCreate, MapKpiCategoryKpiUpdate,
    MapKpiMetricCreate, MapKpiMetricUpdate,
    MapKpiDimensionCreate, MapKpiDimensionUpdate,
    MapMetricEventCreate, MapMetricEventUpdate,
    MapDimensionEvarCreate, MapDimensionEvarUpdate,
    MapDimensionPropertyCreate, MapDimensionPropertyUpdate
)

router = APIRouter()

# Goal-KPI Category Mapping Routes
@router.get("/api/map-goal-kpi-category", response_model=Dict)
def get_map_goal_kpi_categories(
    goal_id: Optional[int] = None,
    kpi_category_id: Optional[int] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get all goal-KPI category mappings with optional filtering"""
    query = db.query(MapGoalKpiCategoryDB)
    
    # Apply filters if provided
    if goal_id is not None:
        query = query.filter(MapGoalKpiCategoryDB.goal_id_bigint == goal_id)
    if kpi_category_id is not None:
        query = query.filter(MapGoalKpiCategoryDB.kpi_category_id_bigint == kpi_category_id)
    if is_active is not None:
        query = query.filter(MapGoalKpiCategoryDB.is_active == is_active)
    
    mappings = query.all()
    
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

@router.post("/api/goals/{goal_id}/kpi-categories", response_model=Dict)
def add_kpi_categories_to_goal(
    goal_id: int, 
    category_ids: List[int], 
    db: Session = Depends(get_db)
):
    """
    Add multiple KPI categories to a goal at once.
    """
    # Verify that the goal exists
    goal = db.query(GoalDB).filter(GoalDB.id == goal_id).first()
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    
    # Verify that all KPI categories exist
    existing_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(category_ids)).all()
    found_category_ids = [cat.id for cat in existing_categories]
    
    missing_category_ids = [cat_id for cat_id in category_ids if cat_id not in found_category_ids]
    if missing_category_ids:
        raise HTTPException(
            status_code=404, 
            detail=f"The following KPI category IDs were not found: {missing_category_ids}"
        )
    
    # Find existing mappings to avoid duplicates
    existing_mappings = db.query(MapGoalKpiCategoryDB).filter(
        MapGoalKpiCategoryDB.goal_id_bigint == goal_id,
        MapGoalKpiCategoryDB.kpi_category_id_bigint.in_(category_ids)
    ).all()
    
    existing_category_mappings = [mapping.kpi_category_id_bigint for mapping in existing_mappings]
    
    # Create new mappings for categories that aren't already mapped
    new_mappings = []
    already_mapped = []
    
    for category_id in category_ids:
        if category_id in existing_category_mappings:
            already_mapped.append(category_id)
        else:
            mapping = MapGoalKpiCategoryDB(
                goal_id_bigint=goal_id,
                kpi_category_id_bigint=category_id,
                is_active=True
            )
            db.add(mapping)
            new_mappings.append(category_id)
    
    db.commit()
    
    # Get category names for more informative response
    new_category_details = []
    if new_mappings:
        new_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(new_mappings)).all()
        new_category_details = [{"id": cat.id, "name": cat.name} for cat in new_categories]
    
    already_mapped_details = []
    if already_mapped:
        already_mapped_categories = db.query(KpiCategoryDB).filter(KpiCategoryDB.id.in_(already_mapped)).all()
        already_mapped_details = [{"id": cat.id, "name": cat.name} for cat in already_mapped_categories]
    
    return {
        "message": f"Added {len(new_mappings)} new KPI categories to goal",
        "goal_id": goal_id,
        "goal_name": goal.name,
        "new_mappings": new_category_details,
        "already_mapped": already_mapped_details
    }

@router.delete("/api/goals/{goal_id}/kpi-categories", response_model=Dict)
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
@router.get("/api/map-kpi-category-kpi", response_model=Dict)
def get_map_kpi_category_kpis(
    kpi_category_id: Optional[int] = None,
    kpi_id: Optional[int] = None,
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
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    return {
        "count": len(mappings),
        "data": [{
            "id": mapping.id,
            "kpi_category_id_bigint": mapping.kpi_category_id_bigint,
            "kpi_id_bigint": mapping.kpi_id_bigint,
            "is_active": mapping.is_active,
            "created_date": mapping.created_date.isoformat() if mapping.created_date else None
        } for mapping in mappings]
    }

@router.get("/api/kpi-categories/{kpi_category_id}/kpis", response_model=Dict)
def get_kpis_by_category(kpi_category_id: int, is_active: Optional[bool] = None, db: Session = Depends(get_db)):
    """
    Get all KPIs associated with a specific KPI category.
    """
    # Verify that the KPI category exists
    kpi_category = db.query(KpiCategoryDB).filter(KpiCategoryDB.id == kpi_category_id).first()
    if kpi_category is None:
        raise HTTPException(status_code=404, detail="KPI category not found")
    
    # Query for mappings with this KPI category
    query = db.query(MapKpiCategoryKpiDB).filter(MapKpiCategoryKpiDB.kpi_category_id_bigint == kpi_category_id)
    
    # Apply additional filters if provided
    if is_active is not None:
        query = query.filter(MapKpiCategoryKpiDB.is_active == is_active)
    
    mappings = query.all()
    
    # Get the KPIs for these mappings
    kpi_ids = [mapping.kpi_id_bigint for mapping in mappings]
    kpis = db.query(KpiDB).filter(KpiDB.id.in_(kpi_ids)).all()
    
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
                "kpi_id": kpi_info["id"],
                "kpi_name": kpi_info["name"],
                "is_kpi_active": kpi_info["is_active"]
            }
            result.append(mapping_info)
    
    return {
        "kpi_category_id": kpi_category_id,
        "kpi_category_name": kpi_category.name,
        "count": len(result),
        "data": result
    }

@router.post("/api/kpi-categories/{kpi_category_id}/kpis", response_model=Dict)
def add_kpis_to_category(
    kpi_category_id: int, 
    kpi_ids: List[int], 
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
        "new_mappings": new_kpi_details,
        "already_mapped": already_mapped_details
    }

# KPI to Metric/Dimension and complete hierarchy endpoints
@router.get("/api/kpis/{kpi_id}/metrics-and-dimensions", response_model=Dict)
def get_metrics_and_dimensions_by_kpi(kpi_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get all metrics and dimensions associated with a specific KPI.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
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

@router.post("/api/kpis/{kpi_id}/assign-metric-and-dimension", response_model=Dict)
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
        raise HTTPException(status_code=404, detail="KPI not found")
    
    # Verify that the metric exists
    metric = db.query(MetricDB).filter(MetricDB.id == metric_id).first()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metric not found")
    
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

@router.get("/api/kpis/{kpi_id}/complete-details", response_model=Dict)
def get_complete_kpi_details(kpi_id: int, is_active: Optional[bool] = True, db: Session = Depends(get_db)):
    """
    Get complete details for a KPI including metrics with events, and dimensions with eVars and properties.
    """
    # Verify that the KPI exists
    kpi = db.query(KpiDB).filter(KpiDB.id == kpi_id).first()
    if kpi is None:
        raise HTTPException(status_code=404, detail="KPI not found")
    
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
        
        event_list = [{
            "event_id": event.id,
            "event_name": event.name,
            "is_active": event.is_active
        } for event in events]
        
        metric_result.append({
            "metric_id": metric.id,
            "metric_name": metric.name,
            "is_active": metric.is_active,
            "events": {
                "count": len(event_list),
                "data": event_list
            }
        })
    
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
        
        evar_list = [{
            "evar_id": evar.id,
            "evar_name": evar.name,
            "is_active": evar.is_active
        } for evar in evars]
        
        # Get properties for this dimension
        property_mappings = db.query(MapDimensionPropertyDB).filter(
            MapDimensionPropertyDB.dimension_id_bigint == dimension.id
        )
        
        if is_active is not None:
            property_mappings = property_mappings.filter(MapDimensionPropertyDB.is_active == is_active)
            
        property_mappings = property_mappings.all()
        property_ids = [mapping.property_id_bigint for mapping in property_mappings]
        properties = db.query(PropertyDB).filter(PropertyDB.id.in_(property_ids)).all()
        
        property_list = [{
            "property_id": prop.id,
            "property_name": prop.name,
            "is_active": prop.is_active
        } for prop in properties]
        
        dimension_result.append({
            "dimension_id": dimension.id,
            "dimension_name": dimension.name,
            "is_active": dimension.is_active,
            "evars": {
                "count": len(evar_list),
                "data": evar_list
            },
            "properties": {
                "count": len(property_list),
                "data": property_list
            }
        })
    
    # 3. Create the combined result
    result = {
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
    
    return result