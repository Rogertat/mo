from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

class HealInteractionMappingsPayload(BaseModel):
    interaction_trigger_types: Dict[str, list[str]] = Field(default_factory=dict)
    issue_type_to_interaction: Dict[str, str] = Field(default_factory=dict)
    form_phase_trigger_types: Dict[str, list[str]] = Field(default_factory=dict)
    path_roots_by_interaction: Dict[str, list[str]] = Field(default_factory=dict)
    scenario_issue_types: Dict[str, list[str]] = Field(default_factory=dict)
    launch_infrastructure_scenario_ids: list[str] = Field(default_factory=list)
    interaction_types_requiring_rules: list[str] = Field(default_factory=list)
    interaction_types_requiring_data_layer: list[str] = Field(default_factory=list)

