"""API routes for DB-backed audit interaction filter configuration."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from database import get_db
from repositories.audit_interaction_filter_repository import (
    create_filter_key_row,
    create_mapping_row,
    deactivate_filter_key_row,
    delete_mapping_row,
    get_filter_key_row,
    update_filter_key_row,
    update_mapping_row,
)
from services.audit_interaction_filter_service import (
    AuditInteractionFilterConfigError,
    bootstrap_audit_interaction_filters,
    get_audit_interaction_filters,
    invalidate_audit_interaction_filters_cache,
    refresh_audit_interaction_filters,
    update_audit_interaction_filters,
)

router = APIRouter(prefix="/api/audit", tags=["Audit Interaction Filters"])


class FilterKeyPayload(BaseModel):
    key: str
    label: str
    description: Optional[str] = None
    engine_gate: Optional[str] = None
    taxonomy_category_key: Optional[str] = None
    taxonomy_category_label: Optional[str] = None
    taxonomy_category_sort_order: int = 0
    execution_profile: Optional[str] = None
    is_active: bool = True
    sort_order: int = 0


class FilterKeyPatchPayload(BaseModel):
    label: Optional[str] = None
    description: Optional[str] = None
    engine_gate: Optional[str] = None
    taxonomy_category_key: Optional[str] = None
    taxonomy_category_label: Optional[str] = None
    taxonomy_category_sort_order: Optional[int] = None
    execution_profile: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class FilterMappingPayload(BaseModel):
    mapping_kind: str
    source_key: str
    target_key: Optional[str] = None
    canonical_trigger: Optional[str] = None
    is_active: bool = True
    sort_order: int = 0


class FilterMappingPatchPayload(BaseModel):
    mapping_kind: Optional[str] = None
    source_key: Optional[str] = None
    target_key: Optional[str] = None
    canonical_trigger: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class AuditInteractionFiltersPayload(BaseModel):
    filter_keys: List[Dict[str, Any]] = Field(default_factory=list)
    scenario_filter_key: Dict[str, str] = Field(default_factory=dict)
    scenario_filter_key_prefix: Dict[str, str] = Field(default_factory=dict)
    link_kind_filter_key: Dict[str, str] = Field(default_factory=dict)
    placement_filter_key: Dict[str, str] = Field(default_factory=dict)
    interaction_kind_filter_key: Dict[str, str] = Field(default_factory=dict)
    logo_home_rule: Dict[str, str] = Field(default_factory=dict)
    default_click_filter_key: Optional[str] = None
    filter_key_to_issue_types: Dict[str, List[str]] = Field(default_factory=dict)


@router.get("/interaction-filters", response_model=Dict[str, Any])
def read_audit_interaction_filters(response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "private, max-age=300"
    try:
        filters = get_audit_interaction_filters()
        return filters.to_api_dict()
    except AuditInteractionFilterConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


def _filter_key_response(row, heal_issue_types: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "key": row.key,
        "label": row.label,
        "description": row.description,
        "engine_gate": row.engine_gate,
        "taxonomy_category_key": row.taxonomy_category_key,
        "taxonomy_category_label": row.taxonomy_category_label,
        "taxonomy_category_sort_order": row.taxonomy_category_sort_order,
        "execution_profile": row.execution_profile,
        "is_active": row.is_active,
        "sort_order": row.sort_order,
        "heal_issue_types": heal_issue_types or [],
    }


@router.get("/interaction-filters/keys", response_model=List[Dict[str, Any]])
def read_active_filter_keys(response: Response) -> List[Dict[str, Any]]:
    response.headers["Cache-Control"] = "private, max-age=300"
    filters = get_audit_interaction_filters()
    return [
        _filter_key_response(item)
        for item in filters.filter_keys
        if item.is_active
    ]


@router.get("/interaction-filters/keys/{key}", response_model=Dict[str, Any])
def read_filter_key(key: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    row = get_filter_key_row(db, key)
    if not row:
        raise HTTPException(status_code=404, detail=f"Filter key '{key}' not found")
    filters = get_audit_interaction_filters()
    return _filter_key_response(
        row,
        heal_issue_types=filters.filter_key_to_issue_types.get(row.key, []),
    )


@router.put("/interaction-filters", response_model=Dict[str, Any])
def write_audit_interaction_filters(
    payload: AuditInteractionFiltersPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        filters = update_audit_interaction_filters(db, payload.model_dump())
        return filters.to_api_dict()
    except AuditInteractionFilterConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/interaction-filters/keys", response_model=Dict[str, Any])
def create_filter_key(payload: FilterKeyPayload, db: Session = Depends(get_db)) -> Dict[str, Any]:
    if get_filter_key_row(db, payload.key):
        raise HTTPException(status_code=409, detail=f"Filter key '{payload.key}' already exists")
    row = create_filter_key_row(db, payload.model_dump())
    invalidate_audit_interaction_filters_cache()
    return _filter_key_response(row)


@router.patch("/interaction-filters/keys/{key}", response_model=Dict[str, Any])
def patch_filter_key(
    key: str,
    payload: FilterKeyPatchPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    row = update_filter_key_row(db, key, payload.model_dump(exclude_unset=True))
    if not row:
        raise HTTPException(status_code=404, detail=f"Filter key '{key}' not found")
    invalidate_audit_interaction_filters_cache()
    return _filter_key_response(row)


@router.delete("/interaction-filters/keys/{key}")
def delete_filter_key(key: str, db: Session = Depends(get_db)) -> Dict[str, str]:
    if not deactivate_filter_key_row(db, key):
        raise HTTPException(status_code=404, detail=f"Filter key '{key}' not found")
    invalidate_audit_interaction_filters_cache()
    return {"status": "deactivated", "key": key}


@router.post("/interaction-filters/mappings", response_model=Dict[str, Any])
def create_filter_mapping(
    payload: FilterMappingPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    row = create_mapping_row(db, payload.model_dump())
    invalidate_audit_interaction_filters_cache()
    return {
        "id": row.id,
        "mapping_kind": row.mapping_kind,
        "source_key": row.source_key,
        "target_key": row.target_key,
        "canonical_trigger": row.canonical_trigger,
        "is_active": row.is_active,
        "sort_order": row.sort_order,
    }


@router.patch("/interaction-filters/mappings/{mapping_id}", response_model=Dict[str, Any])
def patch_filter_mapping(
    mapping_id: int,
    payload: FilterMappingPatchPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    row = update_mapping_row(db, mapping_id, payload.model_dump(exclude_unset=True))
    if not row:
        raise HTTPException(status_code=404, detail=f"Mapping '{mapping_id}' not found")
    invalidate_audit_interaction_filters_cache()
    return {
        "id": row.id,
        "mapping_kind": row.mapping_kind,
        "source_key": row.source_key,
        "target_key": row.target_key,
        "canonical_trigger": row.canonical_trigger,
        "is_active": row.is_active,
        "sort_order": row.sort_order,
    }


@router.delete("/interaction-filters/mappings/{mapping_id}")
def remove_filter_mapping(mapping_id: int, db: Session = Depends(get_db)) -> Dict[str, str]:
    if not delete_mapping_row(db, mapping_id):
        raise HTTPException(status_code=404, detail=f"Mapping '{mapping_id}' not found")
    invalidate_audit_interaction_filters_cache()
    return {"status": "deleted", "id": str(mapping_id)}


@router.post("/interaction-filters/bootstrap")
def bootstrap_filters(db: Session = Depends(get_db)) -> Dict[str, Any]:
    inserted = bootstrap_audit_interaction_filters()
    filters = get_audit_interaction_filters()
    return {"inserted": inserted, "active_keys": filters.active_keys()}
