"""API routes for tracking blueprint registry and contract preview."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session

from database import get_db
from services.tracking_blueprint_service import (
    TrackingBlueprintConfigError,
    get_tracking_blueprint,
    refresh_tracking_blueprint_registry,
    update_tracking_blueprint_registry,
)
from services.tracking_contract_generator import generate_contract

router = APIRouter(prefix="/api/tracking", tags=["Tracking Blueprints"])


class BlueprintItemPayload(BaseModel):
    interaction_filter_key: str
    platform: str
    label: str
    coarse_interaction: str
    contract: Dict[str, Any] = Field(default_factory=dict)
    heal: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    sort_order: int = 0


class TrackingBlueprintsPayload(BaseModel):
    blueprints: List[Dict[str, Any]] = Field(default_factory=list)


class ContractPreviewPayload(BaseModel):
    platform: str
    interaction_filter_key: str
    element: Dict[str, Any] = Field(default_factory=dict)
    discovery_id: Optional[str] = None


class GoalsGeneratePayload(BaseModel):
    contracts: List[Dict[str, Any]] = Field(default_factory=list)
    dedupe: bool = True


class ObservedGoalsGeneratePayload(BaseModel):
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    prefer_observed_over_expected: bool = True
    dedupe: bool = True


@router.get("/blueprints", response_model=Dict[str, Any])
def read_tracking_blueprints(
    platform: Optional[str] = Query(default=None),
    interaction_filter_key: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        registry = refresh_tracking_blueprint_registry(db)
        items = registry.list_blueprints(
            platform=platform,
            interaction_filter_key=interaction_filter_key,
        )
        return {"blueprints": [item.to_api_dict() for item in items]}
    except TrackingBlueprintConfigError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/blueprints/{interaction_filter_key}", response_model=Dict[str, Any])
def read_tracking_blueprint(
    interaction_filter_key: str,
    platform: str = Query(..., description="Platform id, e.g. adobe_launch"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    refresh_tracking_blueprint_registry(db)
    blueprint = get_tracking_blueprint(interaction_filter_key, platform, db)
    if blueprint is None:
        raise HTTPException(
            status_code=404,
            detail=f"No blueprint for {interaction_filter_key} on {platform}",
        )
    return blueprint.to_api_dict()


@router.put("/blueprints", response_model=Dict[str, Any])
def write_tracking_blueprints(
    payload: TrackingBlueprintsPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    try:
        registry = update_tracking_blueprint_registry(db, payload.model_dump())
        return registry.to_api_dict()
    except TrackingBlueprintConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/contracts/preview", response_model=Dict[str, Any])
def preview_tracking_contract(
    payload: ContractPreviewPayload,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    refresh_tracking_blueprint_registry(db)
    contract = generate_contract(
        payload.interaction_filter_key,
        payload.platform,
        payload.element,
        discovery_id=payload.discovery_id,
        session=db,
    )
    if contract is None:
        blueprint = get_tracking_blueprint(
            payload.interaction_filter_key,
            payload.platform,
            db,
        )
        if blueprint is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"No blueprint for {payload.interaction_filter_key} "
                    f"on {payload.platform}"
                ),
            )
        raise HTTPException(
            status_code=422,
            detail="interaction_filter_key is required to generate a contract",
        )

    return {
        "contract": contract.to_api_dict(),
        "snippet": {
            "adobe_launch": contract_to_snippet_safe(contract, "adobe_launch"),
            "gtm": contract_to_snippet_safe(contract, "gtm"),
        },
    }


@router.post("/goals/generate", response_model=Dict[str, Any])
def generate_tracking_goals(payload: GoalsGeneratePayload) -> Dict[str, Any]:
    from services.goal_generator import generate_from_contract_dicts

    if not payload.contracts:
        raise HTTPException(status_code=422, detail="At least one contract is required")
    result = generate_from_contract_dicts(payload.contracts, dedupe=payload.dedupe)
    if result["metric_count"] == 0:
        raise HTTPException(
            status_code=422,
            detail="No valid tracking contracts were provided",
        )
    return result


@router.post("/goals/generate-from-observed", response_model=Dict[str, Any])
def generate_tracking_goals_from_observed(
    payload: ObservedGoalsGeneratePayload,
) -> Dict[str, Any]:
    from services.goal_generator_from_observed import generate_from_observed_heal_rows

    if not payload.heal_rows:
        raise HTTPException(status_code=422, detail="At least one heal row is required")
    result = generate_from_observed_heal_rows(
        payload.heal_rows,
        prefer_observed_over_expected=payload.prefer_observed_over_expected,
        dedupe=payload.dedupe,
    )
    if result["metric_count"] == 0:
        raise HTTPException(
            status_code=422,
            detail="No observed data layer pushes were found on the provided heal rows",
        )
    return result


def contract_to_snippet_safe(contract, platform: str) -> str:
    from services.tracking_contract_generator import (
        contract_to_adobe_snippet,
        contract_to_gtm_snippet,
    )

    if platform == "gtm":
        return contract_to_gtm_snippet(contract)
    return contract_to_adobe_snippet(contract)
