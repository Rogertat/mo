from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, field_validator, model_validator
from datetime import datetime

from core.constants.discovery import DEFAULT_DISCOVERY_MODE


class AnalyticsPresenceScenarioBase(BaseModel):
    scenario_id: str = Field(..., max_length=100, description="Scenario identifier (e.g., scenario_1)")
    scenario_title: str = Field(..., max_length=255, description="Human-readable scenario title")
    status: str = Field(..., max_length=20, description="Scenario status (PASS, WARN, FAIL, INFO, UNKNOWN)")
    source_url: Optional[str] = Field(default=None, max_length=500, description="Normalized URL where this scenario was evaluated")
    evidence: Optional[List[str]] = Field(None, description="List of evidence items found")
    details: Optional[str] = Field(None, max_length=1000, description="Detailed description of findings")
    recommendation: Optional[str] = Field(None, max_length=1000, description="Recommendation for improvement")
    interaction_filter_key: Optional[str] = Field(default=None, max_length=32)
    category: Optional[str] = Field(default=None, max_length=128)
    ui_details: Optional[str] = Field(default=None)
    element_metadata: Optional[Dict[str, Any]] = Field(default=None)
    gap_code: Optional[str] = Field(default=None, max_length=64)
    expected_contract: Optional[Dict[str, Any]] = Field(default=None)
    observed_contract: Optional[Dict[str, Any]] = Field(default=None)
    prescriptive_mode: Optional[bool] = Field(default=None)
    gap_details: Optional[List[Union[str, Dict[str, Any]]]] = Field(default=None)

class AnalyticsPresenceScenarioCreate(AnalyticsPresenceScenarioBase):
    audit_id: int = Field(..., description="Parent audit ID")

class AnalyticsPresenceScenarioUpdate(BaseModel):
    scenario_id: Optional[str] = Field(None, max_length=100)
    scenario_title: Optional[str] = Field(None, max_length=255)
    status: Optional[str] = Field(None, max_length=20)
    evidence: Optional[List[str]] = None
    details: Optional[str] = Field(None, max_length=1000)
    recommendation: Optional[str] = Field(None, max_length=1000)

class AnalyticsPresenceScenario(AnalyticsPresenceScenarioBase):
    id: int
    audit_id: int
    created_date: datetime

    class Config:
        from_attributes = True

class AnalyticsPresenceAuditBase(BaseModel):
    project_id: int = Field(..., description="Project ID")
    audit_session_id: str = Field(..., max_length=255, description="Unique audit session identifier")
    url: str = Field(..., max_length=500, description="URL that was audited")
    overall_status: str = Field(..., max_length=20, description="Overall audit status (PASS, WARN, FAIL, UNKNOWN)")
    health_score: int = Field(0, ge=0, le=100, description="Health score (0-100)")
    total_scenarios: int = Field(0, ge=0, description="Total number of scenarios tested")
    passed_scenarios: int = Field(0, ge=0, description="Number of scenarios that passed")
    failed_scenarios: int = Field(0, ge=0, description="Number of scenarios that failed")
    warning_scenarios: int = Field(0, ge=0, description="Number of scenarios with warnings")
    evidence_summary: Optional[Dict] = Field(None, description="Summary of evidence found")
    recommendations: Optional[List[str]] = Field(None, description="List of recommendations")
    technical_details: Optional[Dict] = Field(None, description="Technical details and metadata")
    interaction_scope: Optional[List[str]] = Field(None, description="Interaction types selected at audit start")
    show_infrastructure_issues: bool = Field(False, description="Whether infrastructure rows are shown in results UI")
    performance_metrics: Optional[Dict] = Field(
        None,
        description="Workflow stage timing (audit, diagnosis, auto_heal, total)",
    )
    audit_group_id: Optional[str] = Field(
        None,
        max_length=64,
        description="Shared identifier for multi-platform audit runs",
    )

class AnalyticsPresenceAuditCreate(AnalyticsPresenceAuditBase):
    pass

class AnalyticsPresenceAuditUpdate(BaseModel):
    project_id: Optional[int] = None
    audit_session_id: Optional[str] = Field(None, max_length=255)
    url: Optional[str] = Field(None, max_length=500)
    overall_status: Optional[str] = Field(None, max_length=20)
    health_score: Optional[int] = Field(None, ge=0, le=100)
    total_scenarios: Optional[int] = Field(None, ge=0)
    passed_scenarios: Optional[int] = Field(None, ge=0)
    failed_scenarios: Optional[int] = Field(None, ge=0)
    warning_scenarios: Optional[int] = Field(None, ge=0)
    evidence_summary: Optional[Dict] = None
    recommendations: Optional[List[str]] = None
    technical_details: Optional[Dict] = None
    performance_metrics: Optional[Dict] = None

class AnalyticsPresenceAudit(AnalyticsPresenceAuditBase):
    id: int
    created_date: datetime
    last_progress_at: Optional[datetime] = None
    scenario_results: Optional[List[AnalyticsPresenceScenario]] = None

    class Config:
        from_attributes = True

class DetectLaunchersRequest(BaseModel):
    url: str = Field(..., max_length=500, description="URL to detect launchers on")

class DetectLaunchersResponse(BaseModel):
    adobe: bool = Field(..., description="True if Adobe Launch/DTM or Adobe Analytics detected")
    gtm: bool = Field(False, description="True if Google Tag Manager detected")
    aep: bool = Field(False, description="True if AEP Web SDK (Alloy) detected")
    error: Optional[str] = Field(None, description="Error message if detection failed")
    detection_method: str = Field("none", description="network, js, both, or none")


# Request/Response models for API endpoints

class AnalyticsPresenceAuditRequest(BaseModel):
    project_id: int = Field(..., description="Project ID to audit")
    url: str = Field(..., max_length=500, description="URL to audit")
    urls: Optional[List[str]] = Field(
        None,
        description=(
            "Optional explicit list of page URLs to audit. "
            "When provided, backend will audit these URLs (deduped/normalized) instead of crawling from `url`."
        ),
    )
    audit_depth: str = Field("single", description="Audit depth (single, 10, 25, 50, 100, all)")
    audit_type: str = Field("launch", description="Audit type: launch (Adobe Launch/Analytics) or aep_websdk (AEP Web SDK)")
    audit_types: Optional[List[str]] = Field(
        None,
        description=(
            "Optional multi-platform selection. When provided, takes precedence over audit_type. "
            "Values: launch, gtm, aep_websdk (aliases adobe_launch, adobe, aep accepted)."
        ),
    )
    interaction_scope: Optional[List[str]] = Field(
        None,
        description="Subset of interaction_filter_key values; omit to run all interaction checks",
    )
    interaction_scope_mode: Optional[str] = Field(
        None,
        description="default | tier — how the interaction catalog was chosen at audit start",
    )
    interaction_scope_tier_keys: Optional[List[str]] = Field(
        None,
        description="Selected tier keys when interaction_scope_mode is tier",
    )
    interaction_scope_by_tier: Optional[Dict[str, List[str]]] = Field(
        None,
        description="Per-tier interaction_filter_key lists for T1/T2/T3/NR markers",
    )
    show_infrastructure_issues: bool = Field(
        False,
        description="When false, infrastructure/Page Load rows are hidden in results UI",
    )
    discovery_mode: str = Field(
        DEFAULT_DISCOVERY_MODE,
        description="Interaction discovery mode: off | inventory_only | prescriptive",
    )
    scan_type: Optional[str] = Field(
        None,
        description="Explicit scan type: page_scan | tag_scan | deep_scan",
    )
    entry_url: Optional[str] = Field(
        None,
        max_length=500,
        description="Optional alias for url (brief compatibility)",
    )
    journeys: Optional[List[Dict[str, Any]]] = Field(
        None,
        description="Optional journey definitions for deep scan",
    )
    inventory_seeds: Optional[List[str]] = Field(
        None,
        description="Optional inventory seed URLs for deep scan discovery",
    )

    @field_validator("audit_type")
    @classmethod
    def _normalize_audit_type(cls, value: str) -> str:
        from core.audit.diagnosis_capabilities import normalize_capabilities_audit_type

        return normalize_capabilities_audit_type(value or "launch") or "launch"

    @field_validator("discovery_mode")
    @classmethod
    def _normalize_discovery_mode(cls, value: str) -> str:
        from core.interaction.discovery.discovery_engine import normalize_discovery_mode

        return normalize_discovery_mode(value)

    @field_validator("audit_types")
    @classmethod
    def _normalize_audit_types(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        from core.audit.diagnosis_capabilities import normalize_audit_types

        if value is None:
            return value
        return normalize_audit_types(value)

    @field_validator("scan_type")
    @classmethod
    def _normalize_scan_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        normalized = str(value).strip().lower()
        return normalized or None

    @model_validator(mode="after")
    def _coalesce_audit_types(self) -> "AnalyticsPresenceAuditRequest":
        if not self.audit_types:
            self.audit_types = [self.audit_type]
        return self

    @model_validator(mode="after")
    def _validate_scan_contract(self) -> "AnalyticsPresenceAuditRequest":
        from core.audit.scan_types import validate_scan_request

        validate_scan_request(self)
        return self


class PlatformAuditSlot(BaseModel):
    audit_type: str = Field(..., description="Normalized platform: launch | gtm | aep_websdk")
    audit_session_id: str = Field(..., description="Unique audit session identifier for this platform")
    audit_id: Optional[int] = Field(None, description="Database audit ID")
    status: str = Field("RUNNING", description="Audit status")
    supported_interaction_keys: Optional[List[str]] = Field(
        None,
        description="Interaction subtype keys supported for this platform",
    )

class MultiPlatformAuditResponse(BaseModel):
    audit_group_id: str = Field(..., description="Identifier tying platform runs together")
    platforms: List[PlatformAuditSlot] = Field(..., description="One slot per requested platform")
    message: str = Field("Multi-platform audit started", description="Status message")

class AuditGroupLookupResponse(BaseModel):
    audit_group_id: str = Field(..., description="Shared multi-platform audit group identifier")
    project_id: Optional[int] = Field(None, description="Project ID when all rows share one project")
    url: Optional[str] = Field(None, description="Primary audited URL")
    platforms: List[PlatformAuditSlot] = Field(
        default_factory=list,
        description="One slot per platform in the group",
    )

class AnalyticsPresenceAuditResponse(BaseModel):
    audit_session_id: str = Field(..., description="Unique audit session identifier")
    status: str = Field(..., description="Audit status (started, completed, failed)")
    message: str = Field(..., description="Status message")
    audit_id: Optional[int] = Field(None, description="Database audit ID if completed")
    task_id: Optional[str] = Field(None, description="Celery task ID for status polling")
    supported_interaction_keys: Optional[List[str]] = Field(
        None,
        description="Interaction subtype keys supported for the requested audit platform",
    )

class AnalyticsPresenceAuditSummary(BaseModel):
    total_audits: int = Field(..., description="Total number of audits performed")
    successful_audits: int = Field(..., description="Number of successful audits")
    failed_audits: int = Field(..., description="Number of failed audits")
    average_health_score: float = Field(..., description="Average health score across all audits")
    most_common_issues: List[str] = Field(..., description="Most common issues found")
    recent_audits: List[AnalyticsPresenceAudit] = Field(..., description="Recent audit results")

# Quick Analytics Scan Schemas

