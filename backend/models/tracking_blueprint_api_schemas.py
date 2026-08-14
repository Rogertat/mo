from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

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

