from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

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

