"""API routes for DB-backed heal interaction mapping configuration."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from database import get_db
from middleware.jwt_auth import get_current_user
from models import UserDB
from core.governance.deploy_authz import require_admin
from core.heal.interaction_config import (
    HealInteractionConfigError,
    get_heal_interaction_mappings,
    refresh_heal_interaction_mappings,
    update_heal_interaction_mappings,
)

from models.heal_interaction_api_schemas import HealInteractionMappingsPayload
router = APIRouter(prefix="/api/heal", tags=["Heal Interaction Config"])




@router.get("/interaction-mappings", response_model=Dict[str, Any])
def read_heal_interaction_mappings(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        mappings = refresh_heal_interaction_mappings(db)
        return mappings.to_api_dict()
    except HealInteractionConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.put("/interaction-mappings", response_model=Dict[str, Any])
def write_heal_interaction_mappings(
    payload: HealInteractionMappingsPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    # These mappings drive Auto Heal rule generation for every project —
    # writable only from the admin-gated Heal Mappings settings tab.
    require_admin(current_user)
    try:
        mappings = update_heal_interaction_mappings(db, payload.model_dump())
        return mappings.to_api_dict()
    except HealInteractionConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
