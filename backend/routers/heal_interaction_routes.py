"""API routes for DB-backed heal interaction mapping configuration."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from database import get_db
from services.heal_interaction_config_service import (
    HealInteractionConfigError,
    get_heal_interaction_mappings,
    refresh_heal_interaction_mappings,
    update_heal_interaction_mappings,
)

router = APIRouter(prefix="/api/heal", tags=["Heal Interaction Config"])


class HealInteractionMappingsPayload(BaseModel):
    interaction_trigger_types: Dict[str, list[str]] = Field(default_factory=dict)
    issue_type_to_interaction: Dict[str, str] = Field(default_factory=dict)
    form_phase_trigger_types: Dict[str, list[str]] = Field(default_factory=dict)
    path_roots_by_interaction: Dict[str, list[str]] = Field(default_factory=dict)
    scenario_issue_types: Dict[str, list[str]] = Field(default_factory=dict)
    launch_infrastructure_scenario_ids: list[str] = Field(default_factory=list)
    interaction_types_requiring_rules: list[str] = Field(default_factory=list)
    interaction_types_requiring_data_layer: list[str] = Field(default_factory=list)


@router.get("/interaction-mappings", response_model=Dict[str, Any])
def read_heal_interaction_mappings(db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        mappings = refresh_heal_interaction_mappings(db)
        return mappings.to_api_dict()
    except HealInteractionConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.put("/interaction-mappings", response_model=Dict[str, Any])
def write_heal_interaction_mappings(
    payload: HealInteractionMappingsPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        mappings = update_heal_interaction_mappings(db, payload.model_dump())
        return mappings.to_api_dict()
    except HealInteractionConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
