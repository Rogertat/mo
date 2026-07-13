"""API routes for DB-backed audit interaction filter configuration."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from database import get_db
from middleware.jwt_auth import get_current_user
from models import UserDB
from core.governance.deploy_authz import require_admin
from db.query.audit_interaction_filter_queries import (
    create_filter_key_row,
    create_mapping_row,
    deactivate_filter_key_row,
    delete_mapping_row,
    get_filter_key_row,
    update_filter_key_row,
    update_mapping_row,
)
from core.audit.interaction_filter_service import (
    AuditInteractionFilterConfigError,
    bootstrap_audit_interaction_filters,
    invalidate_audit_interaction_filters_cache,
    refresh_audit_interaction_filters,
)
from core.contract.goals import get_goals_manager

from models.audit_interaction_filter_api_schemas import FilterKeyPayload, FilterKeyPatchPayload, FilterMappingPayload, FilterMappingPatchPayload, AuditInteractionFiltersPayload
router = APIRouter(prefix="/api/audit", tags=["Audit Interaction Filters"])












@router.get("/interaction-filters", response_model=Dict[str, Any])
def read_audit_interaction_filters(response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "private, max-age=300"
    try:
        filters = get_goals_manager().get_interaction_scope()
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
    filters = get_goals_manager().get_interaction_scope()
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
    filters = get_goals_manager().get_interaction_scope()
    return _filter_key_response(
        row,
        heal_issue_types=filters.filter_key_to_issue_types.get(row.key, []),
    )


@router.put("/interaction-filters", response_model=Dict[str, Any])
def write_audit_interaction_filters(
    payload: AuditInteractionFiltersPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    # Filter config changes what EVERY audit detects — admin-gated like the
    # settings tab that edits it.
    require_admin(current_user)
    try:
        filters = get_goals_manager().save_interaction_scope(db, payload.model_dump())
        return filters.to_api_dict()
    except AuditInteractionFilterConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/interaction-filters/keys", response_model=Dict[str, Any])
def create_filter_key(
    payload: FilterKeyPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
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
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    row = update_filter_key_row(db, key, payload.model_dump(exclude_unset=True))
    if not row:
        raise HTTPException(status_code=404, detail=f"Filter key '{key}' not found")
    invalidate_audit_interaction_filters_cache()
    return _filter_key_response(row)


@router.delete("/interaction-filters/keys/{key}")
def delete_filter_key(
    key: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, str]:
    require_admin(current_user)
    if not deactivate_filter_key_row(db, key):
        raise HTTPException(status_code=404, detail=f"Filter key '{key}' not found")
    invalidate_audit_interaction_filters_cache()
    return {"status": "deactivated", "key": key}


@router.post("/interaction-filters/mappings", response_model=Dict[str, Any])
def create_filter_mapping(
    payload: FilterMappingPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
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
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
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
def remove_filter_mapping(
    mapping_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, str]:
    require_admin(current_user)
    if not delete_mapping_row(db, mapping_id):
        raise HTTPException(status_code=404, detail=f"Mapping '{mapping_id}' not found")
    invalidate_audit_interaction_filters_cache()
    return {"status": "deleted", "id": str(mapping_id)}


@router.post("/interaction-filters/bootstrap")
def bootstrap_filters(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    inserted = bootstrap_audit_interaction_filters()
    filters = get_goals_manager().get_interaction_scope()
    return {"inserted": inserted, "active_keys": filters.active_keys()}
