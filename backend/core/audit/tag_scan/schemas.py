"""Tag Scan discovery and fetch result schemas."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from core.audit.tag_scan.verification_contract import (
    TagScanCompletenessStatus,
    TagScanGateResult,
    TagScanLedgerSnapshot,
    TagScanValidationResult,
    TagScanValidationStatus,
)



ENUM_DISCOVERY_STATUS = "discovered | ambiguous | unsupported"
ENUM_COMPLETION_STATUS = "complete | partial | failed"

class DiscoveredArtifact(BaseModel):
    platform: str = Field(
        ...,
        description=(
            "adobe_launch | adobe_dtm | gtm | aep_standalone | aep_launch_hosted"
        ),
    )
    deployment_pattern: str = Field(
        ...,
        description="launch_hosted | standalone | gtm_container | hybrid | signal_only",
    )
    artifact_url: str = Field(..., description="Primary public artifact URL when known")
    source_page_url: str = Field(..., description="Page URL used for discovery")
    discovery_method: str = Field(
        ...,
        description="static_html | cdp_dom | cdp_network",
    )
    status: str = Field(
        default="discovered",
        description="discovered | signal_only | ambiguous",
    )
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DiscoveryResult(BaseModel):
    source_page_url: str
    discovery_method: str = Field(
        ...,
        description="static_html | static_html+cdp | cdp | none",
    )
    platforms_detected: List[str] = Field(default_factory=list)
    platforms_detected_display: List[str] = Field(
        default_factory=list,
        description="User-facing platform labels (e.g. AEP instead of adobe_launch when AEP-hosted)",
    )
    artifacts: List[DiscoveredArtifact] = Field(default_factory=list)
    signals: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    cdp_fallback_used: bool = False
    static_html_available: bool = False


class FetchedArtifact(BaseModel):
    url: str
    status: str = Field(
        ...,
        description="fetched | auth_required | inaccessible | missing | skipped",
    )
    http_status: Optional[int] = None
    content_type: str = ""
    sha256: str = ""
    bytes_length: int = 0
    fetched_at: str = ""
    error: Optional[str] = None
    platform: Optional[str] = None
    body: Optional[str] = Field(
        default=None,
        description="In-memory artifact body; excluded from persisted audit payloads",
    )


class FetchResult(BaseModel):
    artifacts: List[FetchedArtifact] = Field(default_factory=list)
    skipped_urls: List[str] = Field(default_factory=list)
    limits_applied: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)


class TagScanDiscoveryPayload(BaseModel):
    """Structured discovery + fetch output persisted by TagScanService."""

    discovery: DiscoveryResult
    fetch: FetchResult
    tag_scan_status: str = "discovery_complete"


# --- Launch / Adobe Tags parser models ---------------------------------------


class LaunchFinding(BaseModel):
    kind: str
    value: str
    confidence: str = "high"
    source_hint: str = ""
    notes: str = ""


class LaunchRuleComponent(BaseModel):
    component_type: str = Field(
        ...,
        description="event | condition | action",
    )
    module_path: str = ""
    extension: str = ""
    leaf: str = ""
    delegate_id: str = ""
    settings_summary: Dict[str, Any] = Field(default_factory=dict)
    data_element_refs: List[str] = Field(default_factory=list)
    is_custom_code: bool = False
    is_send_beacon: bool = False
    source_offset: int = -1
    confidence: str = "high"
    disposition: str = Field(
        default="discovered",
        description=ENUM_DISCOVERY_STATUS,
    )


class LaunchRuleDetail(BaseModel):
    rule_id: str
    name: str
    events: List[LaunchRuleComponent] = Field(default_factory=list)
    conditions: List[LaunchRuleComponent] = Field(default_factory=list)
    actions: List[LaunchRuleComponent] = Field(default_factory=list)
    confidence: str = "high"
    source_hint: str = "turbine.rules"
    disposition: str = "discovered"
    has_custom_code: bool = False


class LaunchDataElement(BaseModel):
    name: str
    module_path: str = ""
    extension: str = ""
    leaf: str = ""
    settings_summary: Dict[str, Any] = Field(default_factory=dict)
    is_custom_code: bool = False
    confidence: str = "high"
    source_hint: str = "turbine.dataElements"
    disposition: str = "discovered"


class LaunchPropertyMetadata(BaseModel):
    property_name: str = ""
    property_id: str = ""
    domains: List[str] = Field(default_factory=list)
    company_org_id: str = ""
    confidence: str = "low"
    source_hint: str = "turbine.property"


class LaunchParseResult(BaseModel):
    parser_version: str = "launch-1.0"
    artifact_url: str = ""
    parse_status: str = Field(
        default="complete",
        description=ENUM_COMPLETION_STATUS,
    )
    warnings: List[str] = Field(default_factory=list)
    build_metadata: Dict[str, str] = Field(default_factory=dict)
    org_ids: List[LaunchFinding] = Field(default_factory=list)
    extensions: List[LaunchFinding] = Field(default_factory=list)
    delegates: List[LaunchFinding] = Field(default_factory=list)
    rules: List[LaunchFinding] = Field(default_factory=list)
    data_elements: List[LaunchFinding] = Field(default_factory=list)
    rule_details: List[LaunchRuleDetail] = Field(default_factory=list)
    data_element_details: List[LaunchDataElement] = Field(default_factory=list)
    environment_names_in_build: List[LaunchFinding] = Field(default_factory=list)
    event_types: List[LaunchFinding] = Field(default_factory=list)
    report_suite_candidates: List[LaunchFinding] = Field(default_factory=list)
    custom_code_indicators: List[LaunchFinding] = Field(default_factory=list)
    property_metadata: Optional[LaunchPropertyMetadata] = None
    limitations: List[str] = Field(default_factory=list)
    counts: Dict[str, int] = Field(default_factory=dict)


# --- GTM container parser models ---------------------------------------------


class GtmFinding(BaseModel):
    kind: str
    value: str
    confidence: str = "high"
    source_hint: str = ""
    notes: str = ""


class GtmTagDetail(BaseModel):
    tag_id: str
    name: str = ""
    function: str = ""
    trigger_ids: List[str] = Field(default_factory=list)
    settings_summary: Dict[str, Any] = Field(default_factory=dict)
    event_name: str = ""
    is_page_view: bool = False
    is_ga4_event: bool = False
    has_custom_code: bool = False
    confidence: str = "high"
    source_hint: str = "resource.tags"
    disposition: str = Field(
        default="discovered",
        description=ENUM_DISCOVERY_STATUS,
    )


class GtmTriggerDetail(BaseModel):
    trigger_id: str
    name: str = ""
    trigger_type: str = ""
    predicate_ids: List[str] = Field(default_factory=list)
    settings_summary: Dict[str, Any] = Field(default_factory=dict)
    event_name: str = ""
    confidence: str = "high"
    source_hint: str = "resource.predicates"
    disposition: str = "discovered"


class GtmVariableDetail(BaseModel):
    variable_id: str
    name: str = ""
    function: str = ""
    settings_summary: Dict[str, Any] = Field(default_factory=dict)
    confidence: str = "high"
    source_hint: str = "resource.macros"
    disposition: str = "discovered"


class GtmParseResult(BaseModel):
    parser_version: str = "gtm-1.0"
    artifact_url: str = ""
    container_id: str = ""
    container_version: str = ""
    parse_status: str = Field(
        default="complete",
        description=ENUM_COMPLETION_STATUS,
    )
    warnings: List[str] = Field(default_factory=list)
    tags: List[GtmFinding] = Field(default_factory=list)
    triggers: List[GtmFinding] = Field(default_factory=list)
    variables: List[GtmFinding] = Field(default_factory=list)
    tag_details: List[GtmTagDetail] = Field(default_factory=list)
    trigger_details: List[GtmTriggerDetail] = Field(default_factory=list)
    variable_details: List[GtmVariableDetail] = Field(default_factory=list)
    rule_relationships: List[List[str]] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    counts: Dict[str, int] = Field(default_factory=dict)


# --- AEP Web SDK parser models ------------------------------------------------


class AepConfigSignal(BaseModel):
    signal_type: str
    value: str
    confidence: str = "high"
    source_hint: str = ""
    disposition: str = Field(
        default="discovered",
        description=ENUM_DISCOVERY_STATUS,
    )


class AepEventMarker(BaseModel):
    marker_id: str
    name: str = ""
    event_type: str = ""
    xdm_event_type: str = ""
    datalayer_event_name: str = ""
    source: str = Field(
        default="",
        description="launch_rule | alloy_script | page_signal | hybrid_merge",
    )
    rule_id: str = ""
    artifact_url: str = ""
    confidence: str = "high"
    disposition: str = Field(
        default="discovered",
        description=ENUM_DISCOVERY_STATUS,
    )
    has_custom_code: bool = False
    settings_summary: Dict[str, Any] = Field(default_factory=dict)


class AepParseResult(BaseModel):
    parser_version: str = "aep-1.0"
    deployment_pattern: str = Field(
        default="unknown",
        description="launch_hosted | standalone | hybrid | unknown",
    )
    artifact_urls: List[str] = Field(default_factory=list)
    parse_status: str = Field(
        default="complete",
        description=ENUM_COMPLETION_STATUS,
    )
    warnings: List[str] = Field(default_factory=list)
    datastream_id: str = ""
    org_id: str = ""
    edge_domain: str = ""
    alloy_version_hint: str = ""
    config_signals: List[AepConfigSignal] = Field(default_factory=list)
    event_markers: List[AepEventMarker] = Field(default_factory=list)
    launch_reused: bool = False
    limitations: List[str] = Field(default_factory=list)
    counts: Dict[str, int] = Field(default_factory=dict)


# --- XDR mapping models ------------------------------------------------------


class XdrMappingItem(BaseModel):
    item_id: str = ""
    interaction_type: str = ""
    tracking_event: str = ""
    classification: str = Field(
        ...,
        description="mapped | missing | ambiguous | unsupported | not_applicable",
    )
    confidence: str = "medium"
    reason_code: str = ""
    source_refs: List[Dict[str, Any]] = Field(default_factory=list)
    expected: Dict[str, Any] = Field(default_factory=dict)
    observed: Dict[str, Any] = Field(default_factory=dict)
    platform: str = "launch"
    xdr_item: str = ""
    matched_rule_id: Optional[str] = None
    matched_rule_name: Optional[str] = None


class XdrMappingResult(BaseModel):
    platform: str = "launch"
    items: List[XdrMappingItem] = Field(default_factory=list)
    counts: Dict[str, int] = Field(
        default_factory=dict,
        description="Classification totals keyed by classification value",
    )


# --- Full Tag Scan result payload --------------------------------------------


class TagScanResultPayload(TagScanDiscoveryPayload):
    """Discovery + fetch + parse + XDR mapping assessment payload."""

    parse: Dict[str, Any] = Field(
        default_factory=dict,
        description="Platform-keyed normalized parser output (e.g. adobe_launch)",
    )
    mapping: Optional[XdrMappingResult] = None
    coverage_summary: Dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Tag Scan coverage projection; see TagScanCoverageSummary and "
            "docs/v2/cdp-scan-contract.md"
        ),
    )
    completeness_status: TagScanCompletenessStatus = Field(
        default="pending",
        description=(
            "complete | partial | failed | pending | awaiting_blueprint — "
            "see docs/v2/cdp-scan-contract.md §3"
        ),
    )
    validation_status: TagScanValidationStatus = Field(
        default="pending",
        description=(
            "no_issues | issues_found | not_run | failed | pending — "
            "see docs/v2/cdp-scan-contract.md §4"
        ),
    )
    draft_blueprint: Optional[Dict[str, Any]] = Field(
        default=None,
        description=(
            "Optional Define Goals draft generated from observed container inventory "
            "when no XDR blueprint exists. Review before saving."
        ),
    )
    ledger: Optional[TagScanLedgerSnapshot] = Field(
        default=None,
        description="Coverage ledger snapshot (technical_details.tag_scan.ledger)",
    )
    completeness_gate: Optional[TagScanGateResult] = Field(
        default=None,
        description="Completeness gate evaluation (technical_details.tag_scan.completeness_gate)",
    )
    validation: Optional[TagScanValidationResult] = Field(
        default=None,
        description="Exact validation result (technical_details.tag_scan.validation)",
    )
