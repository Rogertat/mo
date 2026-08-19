from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

class DynamicImplementationRequest(BaseModel):
    """Dynamic implementation request supporting various data structures"""
    xdr_config: Dict[str, Any]
    credentials: Dict[str, Any]
    config_structure: Optional[str] = Field("auto", description="auto, nested, flat")
    credentials_structure: Optional[str] = Field("auto", description="auto, standard, custom")
    # Add report suite fields to accept user input
    report_suite_dev: Optional[str] = Field(None, description="Development report suite ID")
    report_suite_staging: Optional[str] = Field(None, description="Staging report suite ID")
    report_suite_prod: Optional[str] = Field(None, description="Production report suite ID")

class OAuthRequest(BaseModel):
    client_id: str
    client_secret: str
    scope: str

class GtmSchemaDetails(BaseModel):
    # Optional on the wire — App Integrations overlays secrets/container before validation.
    gtm_account_id: str = ""
    gtm_container_id: str = ""
    gtm_container_name: Optional[str] = None
    gtm_workspace_id: Optional[str] = None
    gtm_workspace_name: Optional[str] = None
    # Web container public ID (GTM-XXXXX) for server gtm_client allowedContainerIds mapping.
    gtm_web_container_public_id: Optional[str] = None
    # Server container tagging URL(s) in GTM (API field taggingServerUrls).
    gtm_server_tagging_url: Optional[str] = None
    gtm_server_client_name: Optional[str] = None
    gtm_server_client_region: Optional[str] = None
    gtm_deploy_type: Optional[str] = "client"
    gtm_client_id: str = ""
    gtm_client_secret: str = ""
    gtm_refresh_token: str = ""
    gtm_measurement_id: str = ""

class GtmConfigureRequest(BaseModel):
    project_id: int
    auto_tag_schema_details: GtmSchemaDetails
    auto_tag_project_details: Optional[Dict[str, Any]] = None

class GtmTriggerImplementationRequest(BaseModel):
    config_id: int
    project_id: int
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    deploy_all_goals: bool = False
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    scoped_project_data: Optional[Dict[str, Any]] = None
    original_audit_id: Optional[int] = None
    audit_session_id: Optional[str] = None
    heal_url: Optional[str] = None
    auto_verify: bool = False
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)
    # Phase 6.3 preview-then-apply: fingerprint from /gtm/heal-preview.
    preview_fingerprint: Optional[str] = None

class AdobeTriggerImplementationRequest(BaseModel):
    config_id: int
    project_id: int
    audit_type: str = "launch"
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    deploy_all_goals: bool = False
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    scoped_project_data: Optional[Dict[str, Any]] = None
    auto_verify: bool = True
    publish_environment: str = "staging"
    original_audit_id: Optional[int] = None
    audit_session_id: Optional[str] = None
    define_goals_contract_confirmed: bool = False
    heal_url: Optional[str] = None
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)

class AdobeHealImpactRequest(BaseModel):
    original_audit_id: int
    row_results: List[Dict[str, Any]] = Field(default_factory=list)

class AdobeHealVerificationRequest(BaseModel):
    config_id: int
    project_id: int
    implementation_id: str
    original_audit_id: Optional[int] = None
    verification_audit_id: Optional[int] = None
    before_health_score: Optional[int] = None
    after_health_score: Optional[int] = None
    score_delta: Optional[int] = None
    before_category_scores: Optional[Dict[str, int]] = None
    after_category_scores: Optional[Dict[str, int]] = None
    scenario_count: Optional[int] = None
    row_results: List[Dict[str, Any]] = Field(default_factory=list)

class AdobeHealValidationLogRequest(BaseModel):
    """Log Auto Heal prerequisite validation checks to application logs."""

    project_id: int
    original_audit_id: Optional[int] = None
    audit_session_id: Optional[str] = None
    heal_url: Optional[str] = None
    scenario_ids: List[str] = Field(default_factory=list)
    goals_loaded: Optional[bool] = None
    goals_configured: Optional[bool] = None
    goals_auto_selectable: Optional[bool] = None
    checks: List[Dict[str, Any]] = Field(default_factory=list)
    heal_scope: Optional[Dict[str, Any]] = None
    site_blocker_ids: List[str] = Field(default_factory=list)
    launch_blocker_ids: List[str] = Field(default_factory=list)

class AdobeHealRuntimeProofRequest(BaseModel):
    """Run post-heal browser proof for data layer + /b/ss/ beacon collection."""

    project_id: int
    project_data: Dict[str, Any] = Field(default_factory=dict)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    library_build_skipped: bool = False
    original_audit_id: Optional[int] = None
    row_keys: List[str] = Field(default_factory=list)
    heal_url: Optional[str] = None
    # When both are set, persist VERIFYING → terminal status like AEP/GTM UI proof.
    config_id: Optional[int] = None
    implementation_id: Optional[str] = None

class AdobeSendBeaconPreviewRequest(BaseModel):
    """Preview scoped heal rules and Send Beacon component chain without Adobe API calls."""

    project_data: Dict[str, Any] = Field(default_factory=dict)
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    deploy_all_goals: bool = False
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    scoped_project_data: Optional[Dict[str, Any]] = None

class GtmRollbackRequest(BaseModel):
    implementation_id: str
    config_id: int
    project_id: int
    event_names: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    row_keys: List[str] = Field(default_factory=list)
    include_base: bool = False
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)

class AdobeRollbackRequest(BaseModel):
    implementation_id: str
    config_id: int
    project_id: int
    scenario_ids: List[str] = Field(default_factory=list)
    include_base: bool = False
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)

class AepTriggerImplementationRequest(BaseModel):
    config_id: int
    project_id: int
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    publish_environment: str = "staging"
    original_audit_id: Optional[int] = None
    # The audited page this heal targets. Persisted as completion_details.heal_url and
    # read by the scheduled re-check's runtime proof — without it every re-check of an
    # AEP heal records "unverifiable: no target URL stored" (found live, WBS 5.1). The
    # Adobe Launch trigger has always carried this; AEP's omission silently dropped it.
    heal_url: Optional[str] = None
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)
    # Phase 4 preview-then-apply: fingerprint from /aep/heal-preview. When set, the trigger
    # verifies the recomputed plan matches (409 otherwise) and runs that exact plan.
    preview_fingerprint: Optional[str] = None
    auto_verify: bool = False


class AepHealPreviewRequest(BaseModel):
    """Read-only preview of an AEP Auto-Heal — same selection shape as the trigger,
    minus the approval fields (previews never consume approvals)."""

    config_id: int
    project_id: int
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    publish_environment: str = "staging"
    original_audit_id: Optional[int] = None

class AepHealRuntimeProofRequest(BaseModel):
    config_id: int
    project_id: int
    force_refresh: bool = True

class GtmHealRuntimeProofRequest(BaseModel):
    config_id: int
    project_id: int


class GtmHealPreviewRequest(BaseModel):
    """Read-only preview of a GTM Auto-Heal selection (fingerprint for drift checks)."""

    config_id: int
    project_id: int
    issue_types: List[str] = Field(default_factory=list)
    categories: List[str] = Field(default_factory=list)
    scenario_ids: List[str] = Field(default_factory=list)
    row_keys: List[str] = Field(default_factory=list)
    heal_rows: List[Dict[str, Any]] = Field(default_factory=list)
    scoped_project_data: Optional[Dict[str, Any]] = None
    original_audit_id: Optional[int] = None
    heal_url: Optional[str] = None


class AepRollbackRequest(BaseModel):
    implementation_id: str
    config_id: int
    project_id: int
    include_base: bool = False
    # Phase 4: roll back only these scenarios' rules (empty = whole deploy).
    scenario_ids: List[str] = Field(default_factory=list)
    deploy_request_id: Optional[int] = None  # approval being executed (consume-once)

class GtmOAuthStartRequest(BaseModel):
    client_id: str
    client_secret: str
    redirect_uri: str

class GtmOAuthExchangeRequest(BaseModel):
    state: str
    code: str
    redirect_uri: str

class GtmApiCredentialsBody(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str

class GtmListContainersRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    usage_context: Optional[str] = None

class GtmListWorkspacesRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    container_id: str

class GtmResolveContainerRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    container_id: Optional[str] = None
    container_name: Optional[str] = None
    deploy_type: Optional[str] = "client"
    tagging_server_url: Optional[str] = None

class GtmResolveWorkspaceRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    container_id: str
    workspace_id: Optional[str] = None
    workspace_name: Optional[str] = None

class GtmListClientsRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    container_id: str
    workspace_id: str

class PropertyCreateRequest(BaseModel):
    company_id: str
    property_name: str
    domains: List[str]
    access_token: str
    client_id: str
    organization_id: str

class ExtensionCreateRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str

class ReportSuites(BaseModel):
    development: str
    staging: str
    production: str

class AutotagProcess(BaseModel):
    property_id: str
    report_suites: ReportSuites
    analytics_extension_id: Optional[str]
    plugins_extension_id: Optional[str]
    datalayer_extension_id: Optional[str]

class ComprehensiveExtensionRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str
    autotag_id: Optional[int] = None

class ExtensionResult(BaseModel):
    extension_type: str
    extension_id: Optional[str] = None
    success: bool
    error_message: Optional[str] = None
    response_data: Optional[Dict] = None

class ComprehensiveExtensionResponse(BaseModel):
    property_id: str
    autotag_id: Optional[int] = None
    total_extensions: int
    successful_extensions: int
    failed_extensions: int
    results: List[ExtensionResult]
    session_data_stored: bool
    database_updated: bool

class BackgroundExtensionRequest(BaseModel):
    property_id: str
    access_token: str
    client_id: str
    organization_id: str
    company_id: str
    report_suite_dev: str
    report_suite_staging: str
    report_suite_prod: str
    autotag_id: Optional[int] = None

class BackgroundExtensionResponse(BaseModel):
    task_id: str
    message: str
    autotag_id: Optional[int] = None

class ExtensionProgressUpdate(BaseModel):
    task_id: str
    current_step: int
    total_steps: int
    current_extension: str
    status: str
    analytics_extension_id: Optional[str] = None
    plugins_extension_id: Optional[str] = None
    datalayer_extension_id: Optional[str] = None
    error_message: Optional[str] = None

