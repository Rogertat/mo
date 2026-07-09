from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks, Body
from sqlmodel import Session, select, desc, text
from typing import List, Optional, Dict, Any
from database import get_db, engine, DatabaseSessionManager
from models import AutotagDB, ProjectDB, AutotagConfigureDB, ProjectCompleteDetailsDB, UserDB
from jwt_auth import get_current_user
from schemas import AutotagCreate, AutotagUpdate, Autotag, AutotagCompletionResponse, AutotagScriptResponse
import httpx
import logging
from pydantic import BaseModel, Field
from datetime import datetime, timezone
import json
import asyncio
import time
import os
import re
import uuid
import urllib.parse

# Import from autotag_main for implementation
from autotag_main import (
    AdobeCredentials,
    AutotagService,
    ImplementationRequest,
    is_usable_launch_property_id,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from services.gtm_deploy_catalog import (
    build_gtm_event_definitions_from_heal_rows,
    build_gtm_event_definitions_from_project_data,
)
from services.adobe_launch_integrity import normalize_launch_publish_environment
from services.aep_config import (
    resolve_aep_cloud_binding,
    resolve_aep_schema_binding,
    resolve_sandbox_name,
)
from services.launch_auto_heal.core.deploy_plan import (
    build_adobe_deploy_plan,
    resolve_scoped_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from services.launch_auto_heal.core.runtime_proof import enrich_heal_rows_source_urls
from services.adobe_launch_rule_components import (
    build_rule_component_payloads,
    build_send_beacon_settings,
    interaction_rule_requires_send_beacon,
    rule_requires_send_beacon,
    summarize_heal_send_beacon_plan,
    validate_analytics_mapping_completeness,
    validate_data_element_dependencies,
    validate_rules_send_beacon_readiness,
)
from services.launch_auto_heal.core.scenario_registry import heal_selection_requires_tracking_rules
from services.launch_auto_heal.core.history import (
    append_adobe_heal_history,
    build_heal_manifest_from_completion,
    load_adobe_manifest_from_config,
    load_adobe_heal_history_entry,
    materialize_adobe_heal_manifest_from_completion,
    preserve_heal_histories_in_schema_update,
    register_adobe_heal_deploy_started,
    is_adobe_heal_rollback_eligible,
    ADOBE_HEAL_DEPLOY_STATUS_RUNNING,
    ADOBE_HEAL_DEPLOY_STATUS_FAILED,
    update_adobe_heal_verification,
)
from services.adobe_rollback_service import (
    AdobeRollbackDbSaveError,
    execute_adobe_rollback,
    find_adobe_config_by_implementation_id,
)
from core.exceptions import AppError, ExternalServiceError, ValidationError
from services.gtm_deploy_manifest import new_deploy_manifest, record_created, record_updated
from services.gtm_rollback_service import (
    GtmRollbackDbSaveError,
    append_gtm_heal_history,
    execute_gtm_rollback,
    finalize_deploy_workspace_after_publish,
    find_config_by_implementation_id,
)
from repositories.autotag_config_repository import close_read_session
from services.gtm_workspace_utils import (
    create_container_workspace,
    persist_workspace_on_config,
    resolve_or_create_deploy_workspace,
    workspace_api_base,
)
from services.activity_log_service import (
    actor_fields,
    log_activity,
    log_activity_for_actor,
    log_activity_fresh_session,
)

# Define dynamic implementation request model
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

# Simple data processor for dynamic structures
class SimpleDataProcessor:
    """Simplified data processor for dynamic structures"""
    
    @staticmethod
    def normalize_xdr_config(raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize XDR config from various structures"""
        # Check if root level has valid goals
        root_goals = raw_data.get('goals', [])
        has_root_goals = root_goals and len(root_goals) > 0
        
        # Check if details has valid goals
        details_goals = raw_data.get('details', {}).get('goals', []) if raw_data.get('details') else []
        has_details_goals = details_goals and len(details_goals) > 0
        
        # Prioritize root level goals if they exist and are not empty
        if has_root_goals:
            # Use root level config, but preserve any additional metadata from details
            config = raw_data.copy()
            if raw_data.get('details'):
                # Merge any additional fields from details that might be useful
                details_data = raw_data['details']
                for key, value in details_data.items():
                    if key not in config:  # Don't overwrite root level data
                        config[key] = value
            return config
        
        # If no root goals but details has goals, use details
        elif has_details_goals and 'details' in raw_data and isinstance(raw_data['details'], dict):
            config = raw_data['details']
            # Preserve top-level metadata
            config.update({
                'project_id': raw_data.get('project_id'),
                'created_date': raw_data.get('created_date'),
                'updated_date': raw_data.get('updated_date'),
                'project_title': raw_data.get('project_title', config.get('project_title')),
                'project_domain': raw_data.get('project_domain', config.get('project_domain')),
                'project_platform': raw_data.get('project_platform', config.get('project_platform'))
            })
            return config
        
        # Handle flat structure (direct config) or no goals found
        return raw_data
    
    @staticmethod
    def normalize_credentials(raw_data: Dict[str, Any]) -> AdobeCredentials:
        """Normalize credentials from saved schema or API credential payloads."""
        return resolve_adobe_credentials_from_storage(raw_data)
    
    @staticmethod
    def detect_structure_type(data: Dict[str, Any]) -> str:
        """Detect the structure type of the data"""
        if 'details' in data and isinstance(data['details'], dict):
            return 'nested'
        elif 'client_secret' in data and 'api_key' in data:
            return 'standard'
        else:
            return 'flat'

# Create a global instance of the data processor
data_processor = SimpleDataProcessor()

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/autotag", tags=["Autotag Configuration"])

# GTM OAuth constants/session storage
GTM_AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
GTM_TOKEN_URL = "https://oauth2.googleapis.com/token"
GTM_OAUTH_SCOPE = (
    "https://www.googleapis.com/auth/tagmanager.edit.containerversions "
    "https://www.googleapis.com/auth/tagmanager.edit.containers "
    "https://www.googleapis.com/auth/tagmanager.publish"
)
GTM_OAUTH_SESSION_TTL_SECONDS = 1800
gtm_oauth_sessions: Dict[str, Dict[str, Any]] = {}
# Server gtm_client template requires non-empty region (matches Postman: {{Visitor Region}}).
GTM_SERVER_CLIENT_REGION_DEFAULT = "{{Visitor Region}}"
GTM_WEB_PUBLIC_ID_RE = re.compile(r"^GTM-[A-Za-z0-9]+$")

# OAuth request model
class OAuthRequest(BaseModel):
    client_id: str
    client_secret: str
    scope: str


class GtmSchemaDetails(BaseModel):
    gtm_account_id: str
    gtm_container_id: str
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
    gtm_client_id: str
    gtm_client_secret: str
    gtm_refresh_token: str
    gtm_measurement_id: str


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
    auto_verify: bool = False
    publish_environment: str = "staging"
    original_audit_id: Optional[int] = None
    heal_url: Optional[str] = None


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
    include_base: bool = False


class AdobeRollbackRequest(BaseModel):
    implementation_id: str
    config_id: int
    project_id: int
    include_base: bool = False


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


class AepHealRuntimeProofRequest(BaseModel):
    config_id: int
    project_id: int


class AepRollbackRequest(BaseModel):
    implementation_id: str
    config_id: int
    project_id: int
    include_base: bool = False
    # Phase 4: roll back only these scenarios' rules (empty = whole deploy).
    scenario_ids: List[str] = Field(default_factory=list)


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


class GtmListClientsRequest(BaseModel):
    client_id: str
    client_secret: str
    refresh_token: str
    account_id: str
    container_id: str
    workspace_id: str


async def _gtm_access_token_from_refresh(
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> str:
    cid = (client_id or "").strip()
    secret = (client_secret or "").strip()
    rt = (refresh_token or "").strip()
    if not cid or not secret or not rt:
        raise HTTPException(
            status_code=400,
            detail="client_id, client_secret, and refresh_token are required for GTM API calls",
        )
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            GTM_TOKEN_URL,
            data={
                "client_id": cid,
                "client_secret": secret,
                "refresh_token": rt,
                "grant_type": "refresh_token",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if resp.status_code != 200 or not data.get("access_token"):
        err = data.get("error_description") or data.get("error") or resp.text
        raise HTTPException(
            status_code=401,
            detail=f"Failed to obtain GTM access token: {err}",
        )
    return str(data["access_token"])


# Property creation request model
class PropertyCreateRequest(BaseModel):
    company_id: str
    property_name: str
    domains: List[str]
    access_token: str
    client_id: str
    organization_id: str

# Extension creation request model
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

# New comprehensive extension creation request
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

# Extension response model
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

# Add these new models for background processing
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

# Global dictionary to store background task progress
background_tasks_progress: Dict[str, Dict] = {}

# Extension configuration dictionary
EXTENSION_CONFIGS = {
    "adobe_analytics": {
        "name": "Adobe Analytics Extension",
        "package_id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
        "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config"
    },
    "common_analytics_plugins": {
        "name": "Common Analytics Plugins Extension", 
        "package_id": "EP88bc9a95368c457498f7139d263446ba",
        "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config"
    },
    "adobe_client_data_layer": {
        "name": "Adobe Client Data Layer Extension",
        "package_id": "EP6e4c031a8b7640d7ac3fab013fa28b17", 
        "delegate_descriptor_id": "adobe-client-data-layer::extensionConfiguration::config"
    }
}

@router.post("/oauth", response_model=Dict)
async def adobe_oauth_proxy(oauth_data: OAuthRequest):
    """Proxy for Adobe IMS OAuth authentication to avoid CORS issues"""
    try:
        # Adobe IMS OAuth URL
        oauth_url = f"https://ims-na1.adobelogin.com/ims/token/v2?grant_type=client_credentials&client_id={oauth_data.client_id}&client_secret={oauth_data.client_secret}&scope={oauth_data.scope}"
        
        headers = {
            'Cookie': 'ftrset=890; relay=96afdeb5-422f-4d5b-8a4e-6a9d6c0fac90'
        }
        
        logger.info(f"Making OAuth request to Adobe IMS for client_id: {oauth_data.client_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(oauth_url, headers=headers)
            
            if response.status_code == 200:
                oauth_response = response.json()
                logger.info(" Adobe OAuth successful")
                return {
                    "access_token": oauth_response.get("access_token"),
                    "token_type": oauth_response.get("token_type", "Bearer"),
                    "expires_in": oauth_response.get("expires_in"),
                    "message": "OAuth authentication successful"
                }
            else:
                error_text = response.text
                logger.error(f"❌ Adobe OAuth failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe OAuth failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe OAuth request timed out")
        raise HTTPException(status_code=408, detail="OAuth request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe OAuth: {str(e)}")
        raise HTTPException(status_code=500, detail=f"OAuth error: {str(e)}")

@router.post("/property", response_model=Dict)
async def adobe_property_proxy(property_data: PropertyCreateRequest):
    """Proxy for Adobe property creation to avoid CORS issues"""
    try:
        # Adobe Reactor API URL
        property_url = f"https://reactor.adobe.io/companies/{property_data.company_id}/properties"
        
        headers = {
            'Accept': 'application/vnd.api+json;revision=1',
            'Content-Type': 'application/vnd.api+json',
            'Authorization': property_data.access_token,
            'X-Api-Key': property_data.client_id,
            'X-Gw-Ims-Org-Id': property_data.organization_id
        }
        
        # Clean domains before sending to Adobe API
        from autotag_main import AutotagService
        cleaned_domains = [AutotagService.clean_domain(domain) for domain in property_data.domains]
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_data.property_name,
                    "domains": cleaned_domains,
                    "platform": "web"
                },
                "type": "properties"
            }
        }
        
        logger.info(f"Creating property '{property_data.property_name}' for company {property_data.company_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(property_url, headers=headers, json=payload)
            
            if response.status_code in [200, 201]:
                property_response = response.json()
                property_id = property_response.get("data", {}).get("id")
                logger.info(f" Property created successfully: {property_id}")
                return property_response
            else:
                error_text = response.text
                logger.error(f"❌ Adobe property creation failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Property creation failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe property creation request timed out")
        raise HTTPException(status_code=408, detail="Property creation request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe property creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Property creation error: {str(e)}")

@router.post("/extension", response_model=Dict)
async def adobe_extension_proxy(extension_data: ExtensionCreateRequest, db: Session = Depends(get_db)):
    """Proxy for Adobe extension creation to avoid CORS issues"""
    try:
        # Adobe Reactor API URL for extensions
        extension_url = f"https://reactor.adobe.io/properties/{extension_data.property_id}/extensions"
        
        headers = {
            'Accept': 'application/vnd.api+json;revision=1',
            'Content-Type': 'application/vnd.api+json',
            'Authorization': extension_data.access_token,
            'X-Api-Key': extension_data.client_id,
            'X-Gw-Ims-Org-Id': extension_data.organization_id
        }
        
        # Create settings with report suites
        settings = {
            "libraryCode": {
                "type": "managed",
                "company": "xerago1",
                "accounts": {
                    "production": [extension_data.report_suite_prod],
                    "development": [extension_data.report_suite_dev],
                    "staging": [extension_data.report_suite_staging]
                },
                "useActivityMap": True,
                "scopeTrackerGlobally": False
            },
            "trackerProperties": {
                "currencyCode": "USD",
                "trackInlineStats": True,
                "trackDownloadLinks": True,
                "trackExternalLinks": True,
                "linkDownloadFileTypes": [
                    "doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", 
                    "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", 
                    "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"
                ]
            },
            "orgId": extension_data.organization_id.split('@')[0] if '@' in extension_data.organization_id else extension_data.organization_id
        }
        
        payload = {
            "data": {
                "type": "extensions",
                "attributes": {
                    "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
                    "revision": False,
                    "settings": json.dumps(settings)
                },
                "relationships": {
                    "extension_package": {
                        "data": {
                            "id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
                            "type": "extension_packages"
                        }
                    }
                }
            }
        }
        
        logger.info(f"Creating extension for property {extension_data.property_id}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(extension_url, headers=headers, json=payload)
            
            if response.status_code in [200, 201]:
                extension_response = response.json()
                extension_id = extension_response.get("data", {}).get("id")
                logger.info(f" Extension created successfully: {extension_id}")
                
                # Find and update the autotag configuration with this property ID
                db_saved = True
                if extension_id:
                    try:
                        # Find autotag config with this property ID
                        autotag_config = db.exec(
                            select(AutotagDB).where(
                                AutotagDB.property_id == extension_data.property_id,
                                AutotagDB.is_active == True
                            )
                        ).first()
                        
                        if autotag_config:
                            logger.info(f"Found autotag config for property {extension_data.property_id}: {autotag_config.id}")
                            logger.info(f"Storing extension ID {extension_id} in the database")
                            
                            autotag_config.analytics_extension_id = extension_id
                            db.add(autotag_config)
                            db.commit()
                            logger.info(" Successfully stored extension ID in database")
                    except Exception as db_error:
                        db.rollback()
                        db_saved = False
                        logger.error(
                            "Error updating autotag config with extension ID: %s",
                            db_error,
                            exc_info=True,
                        )
                
                return {
                    "success": True,
                    "extension_id": extension_id,
                    "property_id": extension_data.property_id,
                    "db_saved": db_saved,
                    "data": extension_response
                }
            else:
                error_text = response.text
                logger.error(f"❌ Adobe extension creation failed: {response.status_code} {error_text}")
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Extension creation failed: {error_text}"
                )
                
    except httpx.TimeoutException:
        logger.error("❌ Adobe extension creation request timed out")
        raise HTTPException(status_code=408, detail="Extension creation request timed out")
    except Exception as e:
        logger.error(f"❌ Error during Adobe extension creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Extension creation error: {str(e)}")

@router.post("/", response_model=Dict)
async def create_autotag_config(autotag_data: Dict, db: Session = Depends(get_db)):
    """Create a new autotag configuration for a project"""
    try:
        # Check if project exists
        project_id = autotag_data.get("project_id")
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Validate property ID
        property_id = autotag_data.get("property_id")
        if not property_id:
            raise HTTPException(status_code=400, detail="Property ID is required")
            
        logger.info(f"Creating autotag configuration with property ID: {property_id}")
        
        # Ensure name field always has a value
        if "name" not in autotag_data or autotag_data["name"] is None:
            autotag_data["name"] = f"Auto-Tag Configuration for Project {project_id}"
        
        # Log the incoming data
        logger.info(f"Creating autotag configuration with data: {autotag_data}")
        
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Check if autotag config already exists for this project
        existing_config = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == project_id,
                AutotagDB.is_active == True
            )
        ).first()
        
        if existing_config:
            # Update existing configuration
            logger.info(f"Updating existing autotag configuration for project {project_id}")
            
            try:
                # Update with new schema fields if they exist in the model
                if hasattr(existing_config, "name"):
                    existing_config.name = autotag_data.get("name", f"Auto-Tag Configuration for Project {project_id}")
                if hasattr(existing_config, "description"):
                    existing_config.description = autotag_data.get("description")
                if hasattr(existing_config, "property_id"):
                    existing_config.property_id = property_id
                if hasattr(existing_config, "company_id"):
                    existing_config.company_id = autotag_data.get("company_id")
                if hasattr(existing_config, "analytics_extension_id"):
                    existing_config.analytics_extension_id = autotag_data.get("analytics_extension_id")
                
                # Try to update old fields if they exist in the model
                if hasattr(existing_config, "ims"):
                    existing_config.ims = autotag_data.get("ims", "")
                if hasattr(existing_config, "client_id"):
                    existing_config.client_id = autotag_data.get("client_id", "")
                if hasattr(existing_config, "client_secret"):
                    existing_config.client_secret = autotag_data.get("client_secret", "")
                if hasattr(existing_config, "scopes"):
                    existing_config.scopes = autotag_data.get("scopes", "")
                if hasattr(existing_config, "report_suite_dev"):
                    existing_config.report_suite_dev = autotag_data.get("report_suite_dev", "")
                if hasattr(existing_config, "report_suite_staging"):
                    existing_config.report_suite_staging = autotag_data.get("report_suite_staging", "")
                if hasattr(existing_config, "report_suite_prod"):
                    existing_config.report_suite_prod = autotag_data.get("report_suite_prod", "")
                
                # Update timestamps
                if hasattr(existing_config, "updated_at"):
                    existing_config.updated_at = datetime.now(timezone.utc)
                elif hasattr(existing_config, "updated_date"):
                    existing_config.updated_date = datetime.now(timezone.utc)
                
                db.add(existing_config)
                db.commit()
                db.refresh(existing_config)
                
                logger.info(f" Updated autotag configuration with property ID: {property_id}")
                
                # Create a response with all available fields
                response_data = {
                    "id": existing_config.id,
                    "project_id": existing_config.project_id,
                    "property_id": existing_config.property_id,  # Ensure property_id is in response
                    "message": "Autotag configuration updated successfully"
                }
                
                # Add fields that exist
                for field in ["company_id", "analytics_extension_id", "name", "description", 
                             "ims", "client_id", "report_suite_dev", "report_suite_staging", "report_suite_prod"]:
                    if hasattr(existing_config, field):
                        response_data[field] = getattr(existing_config, field)
                
                return response_data
            except Exception as update_error:
                logger.error(f"Error updating autotag config: {str(update_error)}")
                db.rollback()
                raise HTTPException(status_code=500, detail=f"Error updating autotag configuration: {str(update_error)}")
        else:
            # Create new configuration
            logger.info(f"Creating new autotag configuration for project {project_id}")
            
            try:
                # Create new autotag configuration
                new_config = AutotagDB(
                    project_id=project_id,
                    property_id=property_id,
                    name=autotag_data.get("name", f"Auto-Tag Configuration for Project {project_id}"),
                    description=autotag_data.get("description"),
                    company_id=autotag_data.get("company_id"),
                    ims=autotag_data.get("ims"),
                    client_id=autotag_data.get("client_id"),
                    client_secret=autotag_data.get("client_secret"),
                    scopes=autotag_data.get("scopes"),
                    report_suite_dev=autotag_data.get("report_suite_dev"),
                    report_suite_staging=autotag_data.get("report_suite_staging"),
                    report_suite_prod=autotag_data.get("report_suite_prod"),
                    is_active=True
                )
                
                db.add(new_config)
                db.commit()
                db.refresh(new_config)
                
                logger.info(f" Created new autotag configuration with property ID: {property_id}")
                
                # Create response with all the data
                response_data = {
                    "id": new_config.id,
                    "project_id": project_id,
                    "property_id": property_id,  # Ensure property_id is in response
                    "message": "Autotag configuration created successfully"
                }
                
                # Add all other fields from the config
                for field in ["company_id", "analytics_extension_id", "name", "description", 
                            "ims", "client_id", "report_suite_dev", "report_suite_staging", "report_suite_prod"]:
                    if hasattr(new_config, field):
                        response_data[field] = getattr(new_config, field)
                
                return response_data
                
            except Exception as create_error:
                logger.error(f"Error creating autotag config: {str(create_error)}")
                db.rollback()
                raise HTTPException(status_code=500, detail=f"Error creating autotag configuration: {str(create_error)}")
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in create_autotag_config: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating autotag configuration: {str(e)}")

@router.post("/create-with-property", response_model=Autotag)
def create_autotag_with_property_update(
    autotag_data: AutotagCreate,
    db: Session = Depends(get_db)
):
    """Create autotag configuration and ensure property_id is properly saved"""
    try:
        logger.info("Creating autotag configuration with property update")
        logger.info(f"Project ID: {autotag_data.project_id}")
        logger.info(f"Property ID: {autotag_data.property_id}")
        logger.info(f"Company ID: {autotag_data.company_id}")
        
        # Check if project exists
        if autotag_data.project_id:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                logger.error(f"Project {autotag_data.project_id} not found")
                raise HTTPException(status_code=404, detail="Project not found")
            logger.info(f"Project found: {project.project_name or 'Unnamed Project'}")
        
        # Check if autotag config already exists for this project
        existing_autotag = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == autotag_data.project_id,
                AutotagDB.is_active == True
            )
        ).first()
        
        if existing_autotag:
            logger.info(f"Updating existing autotag configuration: {existing_autotag.id}")
            # Update existing configuration with new property_id
            for field, value in autotag_data.dict(exclude_unset=True).items():
                setattr(existing_autotag, field, value)
            existing_autotag.updated_at = datetime.now(timezone.utc)
            
            db.add(existing_autotag)
            db.commit()
            db.refresh(existing_autotag)
            
            logger.info(f" Autotag configuration updated with ID: {existing_autotag.id}")
            logger.info(f" Property ID updated: {existing_autotag.property_id}")
            
            return existing_autotag
        else:
            logger.info("Creating new autotag configuration")
            # Create new autotag configuration
            db_autotag = AutotagDB(**autotag_data.dict())
            db.add(db_autotag)
            db.commit()
            db.refresh(db_autotag)
            
            logger.info(f" New autotag configuration created with ID: {db_autotag.id}")
            logger.info(f" Property ID saved: {db_autotag.property_id}")
            
            return db_autotag
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Error creating/updating autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating/updating autotag configuration: {str(e)}")

@router.get("/", response_model=List[Autotag])
def get_autotag_configs(
    project_id: Optional[int] = Query(None, description="Filter by project ID"),
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Number of records to return"),
    db: Session = Depends(get_db)
):
    """Get autotag configurations with optional filtering"""
    try:
        statement = select(AutotagDB)
        
        # Apply filters
        if project_id is not None:
            statement = statement.where(AutotagDB.project_id == project_id)
        if is_active is not None:
            statement = statement.where(AutotagDB.is_active == is_active)
        
        # Apply pagination and ordering
        statement = statement.order_by(desc(AutotagDB.created_at)).offset(skip).limit(limit)
        
        autotag_configs = db.exec(statement).all()
        return autotag_configs
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configurations: {str(e)}")


@router.get("/active-implementations", response_model=List[Dict[str, Any]])
def get_active_implementations(db: Session = Depends(get_db)):
    """Configs with an in-flight deploy (GTM or Adobe). Used to resume the process page after navigation."""
    try:
        statement = (
            select(AutotagConfigureDB)
            .where(AutotagConfigureDB.auto_tag_status == "implementing")
            .order_by(desc(AutotagConfigureDB.updated_at))
        )
        rows = db.exec(statement).all()
        seen_projects: set[int] = set()
        out: List[Dict[str, Any]] = []
        for config in rows:
            if not config.implementation_id or config.project_id in seen_projects:
                continue
            seen_projects.add(config.project_id)
            out.append(
                {
                    "project_id": config.project_id,
                    "implementation_id": config.implementation_id,
                    "config_id": config.id,
                }
            )
        return out
    except Exception as e:
        logger.error(f"Error listing active implementations: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error listing active implementations: {str(e)}",
        ) from e


@router.get("/{autotag_id}", response_model=Autotag)
def get_autotag_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get a specific autotag configuration by ID"""
    autotag = db.get(AutotagDB, autotag_id)
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")
    return autotag

@router.put("/{autotag_id}", response_model=Autotag)
def update_autotag_config(
    autotag_id: int,
    autotag_data: AutotagUpdate,
    db: Session = Depends(get_db)
):
    """Update an existing autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Check if project exists if project_id is being updated
        if autotag_data.project_id is not None:
            project = db.get(ProjectDB, autotag_data.project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
        
        # Update fields
        update_data = autotag_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(autotag, field, value)
        
        # Update the updated_at
        from datetime import datetime
        autotag.updated_at = datetime.now(timezone.utc)
        
        db.add(autotag)
        db.commit()
        db.refresh(autotag)
        
        return autotag
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating autotag configuration: {str(e)}")

@router.delete("/{autotag_id}")
def delete_autotag_config(autotag_id: int, db: Session = Depends(get_db)):
    """Delete an autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        db.delete(autotag)
        db.commit()
        
        return {"message": "Autotag configuration deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error deleting autotag configuration: {str(e)}")

@router.get("/project/{project_id}", response_model=List[Autotag])
def get_autotag_configs_by_project(
    project_id: int,
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    db: Session = Depends(get_db)
):
    """Get all autotag configurations for a specific project"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        
        statement = select(AutotagDB).where(AutotagDB.project_id == project_id)
        
        if is_active is not None:
            statement = statement.where(AutotagDB.is_active == is_active)
        
        statement = statement.order_by(desc(AutotagDB.created_at))
        
        autotag_configs = db.exec(statement).all()
        return autotag_configs 
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configurations for project: {str(e)}")

@router.patch("/{autotag_id}/status")
def update_autotag_status(
    autotag_id: int,
    is_active: bool,
    db: Session = Depends(get_db)
):
    """Update the active status of an autotag configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        autotag.is_active = is_active
        
        # Update the updated_at
        from datetime import datetime
        autotag.updated_at = datetime.now(timezone.utc)
        
        db.add(autotag)
        db.commit()
        db.refresh(autotag)
        
        return {
            "message": f"Autotag configuration {'activated' if is_active else 'deactivated'} successfully",
            "autotag_id": autotag_id,
            "is_active": is_active
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error updating autotag status: {str(e)}")

@router.get("/stats/summary", response_model=Dict)
def get_autotag_stats(db: Session = Depends(get_db)):
    """Get summary statistics for autotag configurations"""
    try:
        total_statement = select(AutotagDB)
        active_statement = select(AutotagDB).where(AutotagDB.is_active == True)
        inactive_statement = select(AutotagDB).where(AutotagDB.is_active == False)
        
        total_count = len(db.exec(total_statement).all())
        active_count = len(db.exec(active_statement).all())
        inactive_count = len(db.exec(inactive_statement).all())
        
        # Get project counts
        project_statement = select(AutotagDB.project_id).distinct()
        unique_projects = len(db.exec(project_statement).all())
        
        return {
            "total_configurations": total_count,
            "active_configurations": active_count,
            "inactive_configurations": inactive_count,
            "projects_with_autotag": unique_projects,
            "stats": {
                "active_percentage": round((active_count / total_count * 100) if total_count > 0 else 0, 2),
                "inactive_percentage": round((inactive_count / total_count * 100) if total_count > 0 else 0, 2)
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag statistics: {str(e)}")

@router.get("/{autotag_id}/adobe-config", response_model=Dict)
def get_autotag_adobe_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get Adobe-specific configuration for an autotag setup"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Return Adobe-specific configuration that can be used with Adobe AEP APIs
        adobe_config = {
            "ims": autotag.ims,
            "client_id": autotag.client_id,
            "scopes": autotag.scopes.split(",") if autotag.scopes else [],
            "company_id": autotag.company_id,
            "property_id": autotag.property_id,
            "report_suites": {
                "development": autotag.report_suite_dev,
                "staging": autotag.report_suite_staging,
                "production": autotag.report_suite_prod
            },
            "is_active": autotag.is_active,
            "project_id": autotag.project_id
        }
        
        return {
            "autotag_id": autotag_id,
            "adobe_configuration": adobe_config,
            "ready_for_adobe_integration": autotag.is_active and all([
                autotag.ims,
                autotag.client_id,
                autotag.client_secret,
                autotag.company_id,
                autotag.property_id
            ])
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving Adobe configuration: {str(e)}")

@router.get("/{autotag_id}/process", response_model=Dict)
def get_autotag_process_status(
    autotag_id: int,
    db: Session = Depends(get_db)
):
    """Get the current status of the auto-tag process for a specific configuration"""
    try:
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # In a real implementation, you would check the actual status from a job queue or database
        # For now, we'll return a mock status
        import random
        
        # Safe: random.randint is used only for mock/demo progress simulation, not for security or production logic.
        progress = random.randint(0, 100) # NOSONAR
        
        # Determine which steps are completed based on the progress
        steps_completed = {
            "property_created": progress >= 25,
            "extension_created": progress >= 50,
            "data_element_created": progress >= 75,
            "rules_created": progress >= 100
        }
        
        # Mock extension ID - in a real implementation, this would be retrieved from the database
        # For this example, we'll generate a mock extension ID when the extension is created
        extension_id = None
        if steps_completed["extension_created"]:
            # Use the actual extension_id from the database if available
            if autotag.analytics_extension_id:
                extension_id = autotag.analytics_extension_id
            else:
                extension_id = f"EX{autotag.property_id.replace('PR', '')}" if autotag.property_id else None
        
        # Generate some mock logs
        logs = [
            {"timestamp": "10:54:47", "level": "INFO", "message": f"Initializing Auto-Tag for project {autotag.project_id}..."},
            {"timestamp": "10:54:48", "level": "DEBUG", "message": "Analyzing website structure..."},
            {"timestamp": "10:54:50", "level": "SUCCESS", "message": "Identified 5 key elements for tagging."},
            {"timestamp": "10:54:51", "level": "INFO", "message": "Generating tag configuration based on XDR goals."}
        ]
        
        if steps_completed["property_created"]:
            logs.append({"timestamp": "10:55:02", "level": "SUCCESS", "message": f"Created property {autotag.property_id}"})
        
        if steps_completed["extension_created"]:
            logs.append({"timestamp": "10:55:15", "level": "SUCCESS", "message": f"Created extensions for property {autotag.property_id} with ID {extension_id}"})
        
        if steps_completed["data_element_created"]:
            logs.append({"timestamp": "10:55:30", "level": "SUCCESS", "message": "Created data elements for tracking"})
        
        if steps_completed["rules_created"]:
            logs.append({"timestamp": "10:55:45", "level": "SUCCESS", "message": "Created rules for event tracking"})
            logs.append({"timestamp": "10:56:00", "level": "INFO", "message": "Auto-Tag process completed successfully"})
        
        return {
            "autotag_id": autotag_id,
            "project_id": autotag.project_id,
            "status": "completed" if progress == 100 else "in_progress",
            "progress": progress,
            "steps": steps_completed,
            "logs": logs,
            "property_id": autotag.property_id,
            "company_id": autotag.company_id,
            "extension_id": extension_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag process status: {str(e)}")

@router.post("/{autotag_id}/process")
async def start_autotag_process(
    autotag_id: int,
    process_data: AutotagProcess,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    # Get the autotag configuration
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    # Store the process data in the database
    autotag.property_id = process_data.property_id
    autotag.report_suites = json.dumps({
        "development": process_data.report_suites.development,
        "staging": process_data.report_suites.staging,
        "production": process_data.report_suites.production
    })
    autotag.status = "running"
    autotag.progress = 0
    autotag.updated_at = datetime.now(timezone.utc)
    
    try:
        db.commit()
        return {"status": "started", "message": "Autotag process started successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.patch("/autotag/{autotag_id}")
async def update_extension_ids(
    autotag_id: int,
    extension_data: AutotagProcess,
    db: Session = Depends(get_db)
):
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    # Update extension IDs
    if extension_data.analytics_extension_id:
        autotag.analytics_extension_id = extension_data.analytics_extension_id
    if extension_data.plugins_extension_id:
        autotag.plugins_extension_id = extension_data.plugins_extension_id
    if extension_data.datalayer_extension_id:
        autotag.datalayer_extension_id = extension_data.datalayer_extension_id

    autotag.updated_at = datetime.now(timezone.utc)
    
    try:
        db.commit()
        return {"status": "updated", "message": "Extension IDs updated successfully"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/autotag/{autotag_id}/status")
async def get_process_status(autotag_id: int, db: Session = Depends(get_db)):
    autotag = db.query(AutotagDB).filter(AutotagDB.id == autotag_id).first()
    if not autotag:
        raise HTTPException(status_code=404, detail="Autotag configuration not found")

    return {
        "status": autotag.status,
        "progress": autotag.progress,
        "steps": {
            "property_created": autotag.property_id is not None,
            "extension_created": all([
                autotag.analytics_extension_id,
                autotag.plugins_extension_id,
                autotag.datalayer_extension_id
            ]),
            "data_element_created": autotag.data_elements_created,
            "rules_created": autotag.rules_created
        },
        "extension_ids": {
            "analytics": autotag.analytics_extension_id,
            "plugins": autotag.plugins_extension_id,
            "datalayer": autotag.datalayer_extension_id
        },
        "logs": json.loads(autotag.logs) if autotag.logs else []
    }

@router.get("/verify/{project_id}", response_model=Dict)
def verify_autotag_config(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Verify autotag configuration for a project and clean up duplicates"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get all autotag configurations for this project
        autotag_configs = db.exec(
            select(AutotagDB).where(
                AutotagDB.project_id == project_id
            )
        ).all()
        
        # Get all configure entries for this project
        configure_entries = db.exec(
            select(AutotagConfigureDB).where(
                AutotagConfigureDB.project_id == project_id
            )
        ).all()
        
        # Initialize response data
        response_data = {
            "success": True,
            "message": [],
            "property_ids": [],
            "active_config_id": None,
            "cleaned_up": False
        }
        
        # Clean up old configurations
        if autotag_configs:
            logger.info(f"Found {len(autotag_configs)} autotag configurations for project {project_id}")
            
            # Keep the most recent one active and deactivate others
            sorted_configs = sorted(autotag_configs, key=lambda x: x.created_at if hasattr(x, 'created_at') else x.created_date, reverse=True)
            
            for i, config in enumerate(sorted_configs):
                if i == 0:
                    # Keep the most recent one active
                    if not config.is_active:
                        config.is_active = True
                        config.updated_at = datetime.now(timezone.utc)
                        db.add(config)
                    response_data["active_config_id"] = config.id
                    if config.property_id:
                        response_data["property_ids"].append(config.property_id)
                else:
                    # Deactivate and clean up older configurations
                    config.is_active = False
                    config.status = "archived"
                    config.updated_at = datetime.now(timezone.utc)
                    if config.property_id:
                        response_data["property_ids"].append(config.property_id)
                    db.add(config)
            
            response_data["message"].append(f"Found and cleaned up {len(autotag_configs) - 1} old configurations")
            response_data["cleaned_up"] = True
        
        # Clean up configure entries
        if configure_entries:
            logger.info(f"Found {len(configure_entries)} configure entries for project {project_id}")
            
            # Keep only the most recent configure entry
            sorted_entries = sorted(configure_entries, key=lambda x: x.created_at, reverse=True)
            
            for i, entry in enumerate(sorted_entries):
                if i == 0:
                    # Update status of most recent entry if needed
                    if entry.auto_tag_status not in ["completed", "failed"]:
                        entry.auto_tag_status = "configured"
                        entry.updated_at = datetime.now(timezone.utc)
                        db.add(entry)
                else:
                    # Archive old entries
                    entry.auto_tag_status = "archived"
                    entry.updated_at = datetime.now(timezone.utc)
                    db.add(entry)
            
            response_data["message"].append(f"Found and archived {len(configure_entries) - 1} old configure entries")
        
        # Clean up in-memory implementation data
        cleaned_impls = []
        # NOTE: In-memory implementations have been replaced with database-based state management
        # No cleanup needed as all state is now persisted in the database
        
        if cleaned_impls:
            response_data["message"].append(f"Cleaned up {len(cleaned_impls)} old implementation(s)")
        
        # Commit all changes
        db.commit()
        
        # Format final message
        response_data["message"] = " | ".join(response_data["message"]) if response_data["message"] else "No cleanup needed"
        
        return response_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying project: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying project: {str(e)}")

@router.get("/table-info", response_model=Dict)
def get_autotag_table_info(db: Session = Depends(get_db)):
    """Get information about the autotag table structure"""
    try:
        # Use raw SQL to get table information
        result = db.execute("DESCRIBE autotag")
        columns = result.fetchall()
        
        # Format column information
        column_info = []
        for column in columns:
            column_info.append({
                "name": column[0],
                "type": column[1],
                "null": column[2],
                "key": column[3],
                "default": column[4],
                "extra": column[5]
            })
        
        return {
            "success": True,
            "table": "autotag",
            "columns": column_info
        }
    except Exception as e:
        logger.error(f"Error getting autotag table info: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting table info: {str(e)}")

@router.get("/by-project/{project_id}", response_model=Dict)
def get_autotag_by_project(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Get autotag configuration for a specific project"""
    try:
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get autotag configurations for this project using AutotagConfigureDB
        autotag_configs = db.exec(
            select(AutotagConfigureDB).where(
                AutotagConfigureDB.project_id == project_id
            ).order_by(desc(AutotagConfigureDB.created_at))
        ).all()
        
        if not autotag_configs:
            return {
                "project_id": project_id,
                "configurations": [],
                "total_configurations": 0,
            }
        
        # Convert configurations to dictionaries
        configurations = []
        for config in autotag_configs:
            config_dict = {
                "id": config.id,
                "project_id": config.project_id,
                "auto_tag_status": config.auto_tag_status,
                "implementation_id": config.implementation_id,
                "created_at": config.created_at.isoformat() if config.created_at else None,
                "updated_at": config.updated_at.isoformat() if config.updated_at else None
            }
            
            # Parse JSON fields if they exist
            if config.auto_tag_schema_details:
                try:
                    config_dict["auto_tag_schema_details"] = json.loads(config.auto_tag_schema_details)
                except json.JSONDecodeError:
                    config_dict["auto_tag_schema_details"] = {}
            
            if config.auto_tag_project_details:
                try:
                    config_dict["auto_tag_project_details"] = json.loads(config.auto_tag_project_details)
                except json.JSONDecodeError:
                    config_dict["auto_tag_project_details"] = {}
            
            configurations.append(config_dict)
        
        return {
            "project_id": project_id,
            "configurations": configurations,
            "total_configurations": len(configurations)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error retrieving autotag configuration: {str(e)}")

@router.post("/extensions/create-all", response_model=ComprehensiveExtensionResponse)
async def create_all_extensions_comprehensive(
    extension_data: ComprehensiveExtensionRequest, 
    db: Session = Depends(get_db)
):
    """
    Create all three Adobe Launch extensions (Analytics, Plugins, Data Layer) 
    with comprehensive logging and database storage
    """
    logger.info("=" * 80)
    logger.info("🚀 STARTING COMPREHENSIVE EXTENSION CREATION PROCESS")
    logger.info("=" * 80)
    logger.info(f"Property ID: {extension_data.property_id}")
    logger.info(f"Company ID: {extension_data.company_id}")
    logger.info(f"Organization ID: {extension_data.organization_id}")
    logger.info(f"Client ID: {extension_data.client_id}")
    logger.info(f"Autotag ID: {extension_data.autotag_id}")
    
    results: List[ExtensionResult] = []
    successful_extensions = 0
    
    # Prepare report suites
    report_suites = {
        "production": extension_data.report_suite_prod,
        "development": extension_data.report_suite_dev,
        "staging": extension_data.report_suite_staging
    }
    
    logger.info(f"📊 Report Suites: {report_suites}")
    
    # Extension creation tasks
    extension_tasks = [
        ("adobe_analytics", report_suites),
        ("common_analytics_plugins", None),
        ("adobe_client_data_layer", None)
    ]
    
    # Create extensions sequentially with detailed logging
    for i, (extension_type, suites) in enumerate(extension_tasks, 1):
        logger.info(f"\n🔧 STEP {i}/3: Creating {extension_type}")
        logger.info("-" * 60)
        
        try:
            result = await create_single_extension(
                extension_data.property_id,
                extension_type,
                extension_data.access_token,
                extension_data.client_id,
                extension_data.organization_id,
                suites
            )
            
            if result["success"]:
                successful_extensions += 1
                logger.info(f" SUCCESS: {extension_type}")
                logger.info(f"🆔 Extension ID: {result['extension_id']}")
                
                results.append(ExtensionResult(
                    extension_type=extension_type,
                    extension_id=result["extension_id"],
                    success=True,
                    response_data=result.get("response_data")
                ))
            else:
                logger.error(f"❌ FAILED: {extension_type}")
                logger.error(f"💥 Error: {result.get('error_message')}")
                
                results.append(ExtensionResult(
                    extension_type=extension_type,
                    success=False,
                    error_message=result.get("error_message")
                ))
                
        except Exception as e:
            logger.error(f"💥 EXCEPTION during {extension_type}: {str(e)}")
            results.append(ExtensionResult(
                extension_type=extension_type,
                success=False,
                error_message=str(e)
            ))
    
    # Update database if autotag_id provided
    database_updated = False
    if extension_data.autotag_id:
        try:
            autotag = db.get(AutotagDB, extension_data.autotag_id)
            if autotag:
                # Update extension IDs
                for result in results:
                    if result.success and result.extension_id:
                        if result.extension_type == "adobe_analytics":
                            autotag.analytics_extension_id = result.extension_id
                        elif result.extension_type == "common_analytics_plugins":
                            autotag.plugins_extension_id = result.extension_id
                        elif result.extension_type == "adobe_client_data_layer":
                            autotag.datalayer_extension_id = result.extension_id
                
                autotag.updated_at = datetime.now(timezone.utc)
                db.commit()
                database_updated = True
                logger.info(f"💾 Database updated for autotag ID: {extension_data.autotag_id}")
            else:
                logger.warning(f"⚠️ Autotag not found with ID: {extension_data.autotag_id}")
        except Exception as e:
            logger.error(f"❌ Database update failed: {str(e)}")
    
    # Prepare response
    response = ComprehensiveExtensionResponse(
        property_id=extension_data.property_id,
        autotag_id=extension_data.autotag_id,
        total_extensions=3,
        successful_extensions=successful_extensions,
        failed_extensions=3 - successful_extensions,
        results=results,
        session_data_stored=True,  # Session storage handled by frontend
        database_updated=database_updated
    )
    
    logger.info("\n" + "=" * 80)
    logger.info("🏁 COMPREHENSIVE EXTENSION CREATION COMPLETED")
    logger.info("=" * 80)
    logger.info("📊 SUMMARY:")
    logger.info(f"  - Total Extensions: {response.total_extensions}")
    logger.info(f"  - Successful: {response.successful_extensions}")
    logger.info(f"  - Failed: {response.failed_extensions}")
    logger.info(f"  - Database Updated: {response.database_updated}")
    logger.info("=" * 80)
    
    return response

# Cleanup background tasks (run every hour)
@router.on_event("startup")
async def cleanup_old_tasks():
    """Clean up old background tasks to prevent memory leaks"""
    def cleanup():
        current_time = datetime.now()
        tasks_to_remove = []
        
        for task_id, data in background_tasks_progress.items():
            if "start_time" in data:
                start_time = datetime.fromisoformat(data["start_time"])
                if (current_time - start_time).total_seconds() > 3600:  # 1 hour
                    tasks_to_remove.append(task_id)
        
        for task_id in tasks_to_remove:
            del background_tasks_progress[task_id]
            logger.info(f"🧹 Cleaned up old task: {task_id}")
    
    # Schedule cleanup every hour
    import threading
    def schedule_cleanup():
        cleanup()
        threading.Timer(3600, schedule_cleanup).start()
    
    schedule_cleanup()

async def create_single_extension(
    property_id: str,
    extension_type: str,
    access_token: str,
    client_id: str,
    organization_id: str,
    report_suites: Optional[dict] = None
) -> dict:
    """Create a single Adobe Launch extension"""
    
    config = EXTENSION_CONFIGS.get(extension_type)
    if not config:
        raise ValueError(f"Unknown extension type: {extension_type}")
    
    logger.info(f"🔧 Creating {config['name']} extension...")
    
    # Prepare settings based on extension type
    if extension_type == "adobe_analytics" and report_suites:
        settings = {
            "libraryCode": {
                "type": "managed",
                "accounts": {
                    "production": [report_suites.get("production", "")],
                    "development": [report_suites.get("development", "")], 
                    "staging": [report_suites.get("staging", "")]
                },
                "useActivityMap": True,
                "scopeTrackerGlobally": False
            },
            "trackerProperties": {
                "currencyCode": "USD",
                "trackInlineStats": True,
                "trackDownloadLinks": True,
                "trackExternalLinks": True,
                "linkDownloadFileTypes": [
                    "doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf", 
                    "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css", 
                    "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v"
                ]
            },
            "orgId": organization_id.split('@')[0] if '@' in organization_id else organization_id
        }
    elif extension_type == "common_analytics_plugins":
        settings = {
            "ns": {
                "id": "ns",
                "obj": "window", 
                "desc": "The Numbers Suite is a series of plugins that allow for...",
                "name": "Numbers Suite",
                "display": True,
                "doclink": "//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/numberssuite.html",
                "version": "1.0",
                "depricated": True
            },
            "pt": {
                "id": "pt",
                "obj": "tracker",
                "desc": "Executes a function on a list of Adobe Analytics variables.",
                "name": "pt", 
                "display": True,
                "doclink": "//docs.adobe.com/content/help/en/analytics/implementation/vars/plugins/pt-plugin.html",
                "version": "3.0",
                "depricated": False
            }
        }
    elif extension_type == "adobe_client_data_layer":
        settings = {
            "dataLayerName": "adobeDataLayer",
            "injectLibrary": True
        }
    else:
        settings = {}

    # Prepare request payload
    payload = {
        "data": {
            "type": "extensions",
            "attributes": {
                "delegate_descriptor_id": config["delegate_descriptor_id"],
                "settings": json.dumps(settings)
            },
            "relationships": {
                "extension_package": {
                    "data": {
                        "id": config["package_id"],
                        "type": "extension_packages"
                    }
                }
            }
        }
    }

    headers = {
        'Accept': 'application/vnd.api+json;revision=1',
        'Content-Type': 'application/vnd.api+json',
        'Authorization': access_token,
        'X-Api-Key': client_id,
        'X-Gw-Ims-Org-Id': organization_id
    }

    url = f"https://reactor.adobe.io/properties/{property_id}/extensions"
    
    logger.info(f"📡 Making API call to: {url}")
    logger.info(f"🎛️ Extension Type: {extension_type}")
    logger.info(f"📦 Package ID: {config['package_id']}")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        
        logger.info(f"📊 Response Status: {response.status_code}")
        
        if response.status_code == 201:
            response_data = response.json()
            extension_id = response_data["data"]["id"]
            logger.info(f" SUCCESS: {extension_type}")
            logger.info(f"🆔 Extension ID: {extension_id}")
            return {
                "success": True,
                "extension_id": extension_id,
                "response_data": response_data
            }
        else:
            error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {"error": response.text}
            logger.error(f"❌ FAILED: {extension_type}")
            logger.error(f"💥 Error: {error_data}")
            return {
                "success": False,
                "error_message": str(error_data),
                "status_code": response.status_code
            }

@router.post("/dynamic-implementations", response_model=Dict[str, Any])
async def trigger_dynamic_autotag_implementation(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    request: DynamicImplementationRequest = Body(..., 
        examples={
            "default": {
                "summary": "Dynamic implementation request",
                "value": {
                    "xdr_config": {
                        "project_title": "Test Project",
                        "project_domain": "example.com",
                        "project_platform": "web",
                        "goals": []
                    },
                    "credentials": {
                        "client_secret": "your_client_secret",
                        "api_key": "your_api_key",
                        "ims_org": "your_org_id",
                        "technical_account_id": "your_account_id",
                        "company_id": "your_company_id"
                    },
                    "config_structure": "auto",
                    "credentials_structure": "auto",
                    "report_suite_dev": "dev_suite",
                    "report_suite_staging": "staging_suite",
                    "report_suite_prod": "prod_suite"
                }
            }
        }
    )
):
    """
    Triggers a dynamic autotag implementation based on provided XDR config and credentials.
    This is the primary entry point for new, on-the-fly implementations.
    """
    try:
        logger.info("🚀 Received request for dynamic autotag implementation")

        # Normalize the incoming data using the data processor
        xdr_config = data_processor.normalize_xdr_config(request.xdr_config)
        credentials = data_processor.normalize_credentials(request.credentials)

        logger.info(f"Normalized XDR config for project: {xdr_config.get('project_title')}")
        
        # Create a new configuration record in the database
        db_config = AutotagConfigureDB(
            name=xdr_config.get("project_title", f"Dynamic Config {int(time.time())}"),
            project_id=xdr_config.get("project_id"),
            xdr_config=json.dumps(xdr_config),
            adobe_credentials=json.dumps(credentials.dict()),
            status="pending",
        )
        db.add(db_config)
        db.commit()
        db.refresh(db_config)
        
        implementation_id = f"dynamic_impl_{db_config.id}_{uuid.uuid4().hex[:8]}"

        # Update the database config with the implementation_id
        db_config.implementation_id = implementation_id
        db.commit()
        db.refresh(db_config)

        # Prepare standard request for implementation service
        standard_request = ImplementationRequest(
            xdr_config=xdr_config, 
            credentials=credentials,
            report_suite_dev=request.report_suite_dev,
            report_suite_staging=request.report_suite_staging,
            report_suite_prod=request.report_suite_prod
        )

        # Start implementation in background using the database-aware function
        # Note: Don't pass the db session to background task, it will create its own
        background_tasks.add_task(
            execute_autotag_implementation_with_db_update,
            implementation_id=implementation_id,
            implementation_request=standard_request,
            config_id=db_config.id
        )

        return {"message": "Dynamic autotag implementation triggered successfully", "implementation_id": implementation_id, "config_id": db_config.id}

    except HTTPException as http_exc:
        raise http_exc
    except Exception as e:
        logger.error(f"Error triggering dynamic autotag implementation: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to trigger implementation: {str(e)}")

@router.post("/extensions/create-background", response_model=BackgroundExtensionResponse)
async def create_extensions_background(
    extension_data: BackgroundExtensionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Start background extension creation process"""
    
    # Generate unique task ID
    task_id = f"ext_{int(time.time())}_{extension_data.property_id[:8]}"
    
    logger.info("🚀 Starting background extension creation")
    logger.info(f"📋 Task ID: {task_id}")
    logger.info(f"🏠 Property ID: {extension_data.property_id}")
    
    # Add background task
    background_tasks.add_task(
        process_extensions_background,
        task_id,
        extension_data,
        db
    )
    
    return BackgroundExtensionResponse(
        task_id=task_id,
        message="Extension creation started in background",
        autotag_id=extension_data.autotag_id
    )

@router.get("/extensions/progress/{task_id}", response_model=ExtensionProgressUpdate)
async def get_extension_progress(task_id: str):
    """Get the progress of a background extension creation task"""
    if task_id not in background_tasks_progress:
        raise HTTPException(status_code=404, detail="Task not found")
    
    progress_data = background_tasks_progress[task_id]
    return ExtensionProgressUpdate(**progress_data)

@router.post("/migrate/add-columns", response_model=Dict)
async def run_autotag_migration(db: Session = Depends(get_db)):
    """Run the autotag table migration to add missing columns"""
    try:
        logger.info("Starting autotag table migration...")
        
        # Import required modules
        from sqlalchemy import text
        import json
        
        migration_results = []
        
        # Check and add missing columns
        columns_to_add = [
            {
                "name": "name",
                "sql": "ALTER TABLE autotag ADD COLUMN name VARCHAR(255) NOT NULL DEFAULT 'Auto-Tag Configuration'",
                "check": "SHOW COLUMNS FROM autotag LIKE 'name'"
            },
            {
                "name": "description", 
                "sql": "ALTER TABLE autotag ADD COLUMN description TEXT",
                "check": "SHOW COLUMNS FROM autotag LIKE 'description'"
            },
            {
                "name": "created_at",
                "sql": "ALTER TABLE autotag ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP",
                "check": "SHOW COLUMNS FROM autotag LIKE 'created_at'"
            },
            {
                "name": "updated_at",
                "sql": "ALTER TABLE autotag ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP",
                "check": "SHOW COLUMNS FROM autotag LIKE 'updated_at'"
            },
            {
                "name": "extension_id",
                "sql": "ALTER TABLE autotag ADD COLUMN extension_id VARCHAR(255)",
                "check": "SHOW COLUMNS FROM autotag LIKE 'extension_id'"
            }
        ]
        
        for column in columns_to_add:
            try:
                # Check if column exists
                result = db.execute(text(column["check"]))
                exists = result.fetchone() is not None
                
                if not exists:
                    logger.info(f"Adding column '{column['name']}' to autotag table")
                    db.execute(text(column["sql"]))
                    migration_results.append({
                        "column": column["name"],
                        "action": "added",
                        "success": True
                    })
                else:
                    logger.info(f"Column '{column['name']}' already exists")
                    migration_results.append({
                        "column": column["name"],
                        "action": "skipped (already exists)",
                        "success": True
                    })
            except Exception as e:
                logger.error(f"Error adding column '{column['name']}': {str(e)}")
                migration_results.append({
                    "column": column["name"],
                    "action": "failed",
                    "success": False,
                    "error": str(e)
                })
        
        # Update existing records with default names if name column was added
        try:
            name_added = any(r["column"] == "name" and r["action"] == "added" for r in migration_results)
            if name_added:
                logger.info("Updating existing records with default names")
                update_result = db.execute(text("""
                    UPDATE autotag 
                    SET name = CONCAT('Auto-Tag Configuration for Project ', project_id) 
                    WHERE name = 'Auto-Tag Configuration'
                """))
                migration_results.append({
                    "column": "name_updates",
                    "action": f"updated {update_result.rowcount} existing records",
                    "success": True
                })
        except Exception as e:
            logger.error(f"Error updating existing record names: {str(e)}")
            migration_results.append({
                "column": "name_updates",
                "action": "failed",
                "success": False,
                "error": str(e)
            })
        
        # Migrate data from old columns to new columns
        try:
            # Check if old columns exist and copy data
            old_created_result = db.execute(text("SHOW COLUMNS FROM autotag LIKE 'created_date'"))
            if old_created_result.fetchone():
                logger.info("Migrating data from created_date to created_at")
                db.execute(text("UPDATE autotag SET created_at = created_date WHERE created_at IS NULL"))
                migration_results.append({
                    "column": "created_date_migration",
                    "action": "data migrated to created_at",
                    "success": True
                })
            
            old_updated_result = db.execute(text("SHOW COLUMNS FROM autotag LIKE 'updated_date'"))
            if old_updated_result.fetchone():
                logger.info("Migrating data from updated_date to updated_at")
                db.execute(text("UPDATE autotag SET updated_at = updated_date WHERE updated_at IS NULL"))
                migration_results.append({
                    "column": "updated_date_migration", 
                    "action": "data migrated to updated_at",
                    "success": True
                })
        except Exception as e:
            logger.error(f"Error migrating timestamp data: {str(e)}")
            migration_results.append({
                "column": "timestamp_migration",
                "action": "failed",
                "success": False,
                "error": str(e)
            })
        
        # Commit all changes
        db.commit()
        
        successful_operations = sum(1 for r in migration_results if r["success"])
        total_operations = len(migration_results)
        
        logger.info(f"Migration completed: {successful_operations}/{total_operations} operations successful")
        
        return {
            "message": "Autotag table migration completed",
            "success": successful_operations == total_operations,
            "operations_completed": successful_operations,
            "total_operations": total_operations,
            "details": migration_results,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        db.rollback()
        logger.error(f"Migration failed: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Migration failed: {str(e)}"
        )

@router.post("/update-config", response_model=Dict[str, Any])
async def update_config_file_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "credentials": {
                "client_secret": "your_client_secret_here",
                # "api_key": "your_api_key_here",
                "ims_org": "your_ims_org_here",
                "technical_account_id": "your_technical_account_id_here",
                "ims": "ims-na1.adobelogin.com",
                "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
                "company_id": "your_company_id_here"
            },
            "xdr_config": {
                "goals": [],
                "project_title": "Project",
                "project_details": None,
                "project_domain": "example.com",
                "project_platform": "web"
            }
        }
    )
):
    """Update config_example.py file with new credentials and XDR configuration"""
    try:
        credentials = request.get("credentials", {})
        xdr_config = request.get("xdr_config", {})
        
        # Validate required fields
        if not credentials:
            raise HTTPException(status_code=400, detail="Credentials data is required")
        
        if not xdr_config:
            raise HTTPException(status_code=400, detail="XDR config data is required")
        
        # Read the current config file
        config_file_path = os.path.join(os.path.dirname(__file__), "..", "config_example.py")
        
        if not os.path.exists(config_file_path):
            raise HTTPException(status_code=404, detail="config_example.py file not found")
        
        # Create backup of the original file
        backup_path = config_file_path + ".backup"
        try:
            with open(config_file_path, 'r', encoding='utf-8') as original:
                with open(backup_path, 'w', encoding='utf-8') as backup:
                    backup.write(original.read())
        except Exception as e:
            logger.warning(f"Could not create backup file: {str(e)}")
        
        with open(config_file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        
        # Update SAMPLE_CREDENTIALS
        credentials_str = json.dumps(credentials, indent=4)
        credentials_pattern = r'SAMPLE_CREDENTIALS\s*=\s*\{[^}]*\}'
        credentials_replacement = f'SAMPLE_CREDENTIALS = {credentials_str}'
        
        if re.search(credentials_pattern, content, re.DOTALL):
            content = re.sub(credentials_pattern, credentials_replacement, content, flags=re.DOTALL)
        else:
            # If pattern not found, add it before the last line
            lines = content.split('\n')
            lines.insert(-1, f'\nSAMPLE_CREDENTIALS = {credentials_str}')
            content = '\n'.join(lines)
        
        # Update SAMPLE_XDR_CONFIG
        xdr_config_str = json.dumps(xdr_config, indent=4)
        xdr_config_pattern = r'SAMPLE_XDR_CONFIG\s*=\s*\{[^}]*\}'
        xdr_config_replacement = f'SAMPLE_XDR_CONFIG = {xdr_config_str}'
        
        if re.search(xdr_config_pattern, content, re.DOTALL):
            content = re.sub(xdr_config_pattern, xdr_config_replacement, content, flags=re.DOTALL)
        else:
            # If pattern not found, add it before SAMPLE_CREDENTIALS
            lines = content.split('\n')
            # Find the line with SAMPLE_CREDENTIALS and insert before it
            cred_index = -1
            for i, line in enumerate(lines):
                if 'SAMPLE_CREDENTIALS' in line:
                    cred_index = i
                    break
            
            if cred_index >= 0:
                lines.insert(cred_index, f'SAMPLE_XDR_CONFIG = {xdr_config_str}')
            else:
                # If SAMPLE_CREDENTIALS not found, add at the end
                lines.append(f'\nSAMPLE_XDR_CONFIG = {xdr_config_str}')
            
            content = '\n'.join(lines)
        
        # Write the updated content back to the file
        with open(config_file_path, 'w', encoding='utf-8') as file:
            file.write(content)
        
        # Verify the file was written correctly
        try:
            with open(config_file_path, 'r', encoding='utf-8') as file:
                verification_content = file.read()
                if 'SAMPLE_CREDENTIALS' not in verification_content or 'SAMPLE_XDR_CONFIG' not in verification_content:
                    raise Exception("File verification failed - required constants not found")
        except Exception as e:
            # Restore from backup if verification fails
            if os.path.exists(backup_path):
                with open(backup_path, 'r', encoding='utf-8') as backup:
                    with open(config_file_path, 'w', encoding='utf-8') as original:
                        original.write(backup.read())
            raise HTTPException(status_code=500, detail=f"File verification failed: {str(e)}")
        
        return {
            "success": True,
            "message": "Configuration file updated successfully",
            "credentials_updated": True,
            "xdr_config_updated": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "file_path": config_file_path,
            "backup_created": os.path.exists(backup_path),
            "goals_count": len(xdr_config.get("goals", [])),
            "project_title": xdr_config.get("project_title", "Unknown")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating config file: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Error updating config file: {str(e)}"
        )

@router.post("/update-config-direct", response_model=Dict[str, Any])
async def update_config_file_direct(
    request: Dict[str, Any] = Body(..., 
        example={
            "credentials": {
                "client_secret": "your_client_secret_here",
                # "api_key": "your_api_key_here",
                "ims_org": "your_ims_org_here",
                "technical_account_id": "your_technical_account_id_here",
                "ims": "ims-na1.adobelogin.com",
                "scopes": "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles",
                "company_id": "your_company_id_here"
            },
            "xdr_config": {
                "goals": [],
                "project_title": "Project",
                "project_details": None,
                "project_domain": "example.com",
                "project_platform": "web"
            }
        }
    )
):
    """Direct file writing approach for updating config_example.py"""
    try:
        credentials = request.get("credentials", {})
        xdr_config = request.get("xdr_config", {})
        
        # Validate required fields
        if not credentials:
            raise HTTPException(status_code=400, detail="Credentials data is required")
        
        if not xdr_config:
            raise HTTPException(status_code=400, detail="XDR config data is required")
        
        # Create the config file content
        config_content = f"""# Configuration example for testing the FastAPI service
# Generated on: {datetime.now(timezone.utc).isoformat()}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(xdr_config, indent=4)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(credentials, indent=4)}
"""
        
        # Get the path to the config file
        config_file_path = os.path.join(os.path.dirname(__file__), "..", "config_example.py")
        
        # Write the file
        with open(config_file_path, 'w', encoding='utf-8') as file:
            file.write(config_content)
        
        logger.info(f" Config file updated directly: {config_file_path}")
        
        return {
            "success": True,
            "message": "Config file updated successfully via direct file writing",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "file_path": config_file_path,
            "goals_count": len(xdr_config.get("goals", [])),
            "project_title": xdr_config.get("project_title", "Unknown")
        }
        
    except Exception as e:
        logger.error(f"Error with direct file writing: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Error updating config file: {str(e)}"
        )

@router.get("/debug-goals/{project_id}", response_model=Dict[str, Any])
async def debug_goals_endpoint(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Debug endpoint to get goals data for a project"""
    try:
        # Get project details
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get complete project details if available
        from models import ProjectCompleteDetailsDB
        complete_details = db.exec(
            select(ProjectCompleteDetailsDB)
            .where(ProjectCompleteDetailsDB.project_id == project_id)
        ).first()
        
        result = {
            "project_id": project_id,
            "project_title": project.title,
            "project_domain": project.domain,
            "project_platform": project.platform,
            "has_complete_details": complete_details is not None
        }
        
        if complete_details:
            result["goals"] = complete_details.goals
            result["goals_count"] = len(complete_details.goals) if complete_details.goals else 0
        else:
            result["goals"] = []
            result["goals_count"] = 0
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error debugging goals: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error debugging goals: {str(e)}")

@router.get("/property/{property_id}", response_model=Dict[str, Any])
async def get_property_details(
    property_id: str,
    db: Session = Depends(get_db)
):
    """Get property details by ID"""
    try:
        # This would typically call Adobe's API to get property details
        # For now, return a mock response
        return {
            "property_id": property_id,
            "name": f"Property {property_id}",
            "platform": "web",
            "domains": ["example.com"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "active"
        }
        
    except Exception as e:
        logger.error(f"Error getting property details: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting property details: {str(e)}")

@router.post("/oauth", response_model=Dict[str, Any])
async def oauth_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "client_id": "your_client_id",
            "client_secret": "your_client_secret",
            "scope": "AdobeID,openid,read_organizations"
        }
    )
):
    """OAuth endpoint for Adobe authentication"""
    try:
        client_id = request.get("client_id")
        client_secret = request.get("client_secret")
        scope = request.get("scope")
        
        if not all([client_id, client_secret, scope]):
            raise HTTPException(status_code=400, detail="Missing required OAuth parameters")
        
        # This would typically call Adobe's OAuth endpoint
        # For now, return a mock response
        return {
            "access_token": "mock_access_token",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": scope,
            "client_id": client_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in OAuth: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error in OAuth: {str(e)}")

@router.post("/create-with-property", response_model=Dict[str, Any])
async def create_with_property_endpoint(
    request: Dict[str, Any] = Body(..., 
        example={
            "project_id": 1,
            "property_name": "Test Property",
            "company_id": "CO123456789",
            "domains": ["example.com"],
            "platform": "web"
        }
    ),
    db: Session = Depends(get_db)
):
    """Create autotag configuration with property creation"""
    try:
        project_id = request.get("project_id")
        property_name = request.get("property_name")
        company_id = request.get("company_id")
        
        if not all([project_id, property_name, company_id]):
            raise HTTPException(status_code=400, detail="Missing required parameters")
        
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Create autotag configuration
        autotag_config = AutotagDB(
            project_id=project_id,
            name=property_name,
            company_id=company_id,
            property_id=f"PR{project_id}",  # Mock property ID
            status="pending"
        )
        
        db.add(autotag_config)
        db.commit()
        db.refresh(autotag_config)
        
        return {
            "id": autotag_config.id,
            "project_id": autotag_config.project_id,
            "property_id": autotag_config.property_id,
            "company_id": autotag_config.company_id,
            "name": autotag_config.name,
            "status": autotag_config.status,
            "message": "Autotag configuration created successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating autotag with property: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error creating autotag with property: {str(e)}")

@router.get("/verify/{project_id}", response_model=Dict[str, Any])
async def verify_project_endpoint(
    project_id: int,
    db: Session = Depends(get_db)
):
    """Verify project configuration and readiness for autotag"""
    try:
        # Get project details
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")
        
        # Get autotag configurations
        autotag_configs = db.exec(
            select(AutotagConfigureDB)
            .where(AutotagConfigureDB.project_id == project_id)
        ).all()
        
        # Get complete project details
        from models import ProjectCompleteDetailsDB
        complete_details = db.exec(
            select(ProjectCompleteDetailsDB)
            .where(ProjectCompleteDetailsDB.project_id == project_id)
        ).first()
        
        verification_result = {
            "project_id": project_id,
            "project_title": project.title,
            "project_domain": project.domain,
            "project_platform": project.platform,
            "has_complete_details": complete_details is not None,
            "autotag_configs_count": len(autotag_configs),
            "ready_for_implementation": False,
            "issues": []
        }
        
        # Check if project is ready for autotag implementation
        if not complete_details:
            verification_result["issues"].append("No complete project details found")
        else:
            verification_result["ready_for_implementation"] = True
        
        if not autotag_configs:
            verification_result["issues"].append("No autotag configurations found")
        
        return verification_result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying project: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error verifying project: {str(e)}")

async def execute_autotag_implementation_with_db_update(
    implementation_id: str,
    implementation_request: ImplementationRequest,
    config_id: int,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    project_id: Optional[int] = None,
):
    """Execute auto-tag implementation and update database with results."""
    heal_context = implementation_request.heal_context or {}
    original_audit_id = heal_context.get("original_audit_id")
    launch_property_id = str(implementation_request.existing_property_id or "").strip()
    try:
        from autotag_main import execute_implementation

        await execute_implementation(implementation_id, implementation_request, config_id)

        if heal_context:
            with DatabaseSessionManager() as db:
                config = db.get(AutotagConfigureDB, config_id)
                if config and not load_adobe_manifest_from_config(config, implementation_id):
                    materialized = materialize_adobe_heal_manifest_from_completion(
                        config, implementation_id
                    )
                    if materialized:
                        append_adobe_heal_history(
                            config,
                            implementation_id,
                            materialized,
                            actor_email=actor_email,
                            actor_user_id=actor_user_id,
                        )
                        db.add(config)
                    else:
                        raw_completion = config.completion_details
                        if isinstance(raw_completion, dict):
                            completion = raw_completion
                        elif isinstance(raw_completion, str):
                            try:
                                completion = json.loads(raw_completion)
                            except json.JSONDecodeError:
                                completion = {}
                        else:
                            completion = {}
                        if completion:
                            heal_manifest = build_heal_manifest_from_completion(
                                heal_context=heal_context,
                                completion_details=completion,
                                property_id=str(completion.get("property_id") or "").strip() or None,
                                healed_by_email=actor_email,
                                healed_by_user_id=actor_user_id,
                            )
                            append_adobe_heal_history(
                                config,
                                implementation_id,
                                heal_manifest,
                                actor_email=actor_email,
                                actor_user_id=actor_user_id,
                            )
                            db.add(config)

        logger.info(f" Implementation {implementation_id} completed successfully for config {config_id}")
        with DatabaseSessionManager() as db:
            log_activity_for_actor(
                db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="ADOBE_HEAL_COMPLETE" if heal_context else "ADOBE_DEPLOY_COMPLETE",
                description=(
                    f"Completed Adobe Launch Auto-Heal for project {project_id or config_id}"
                    if heal_context
                    else f"Completed Adobe deploy for project {project_id or config_id}"
                ),
                details={
                    "project_id": project_id,
                    "config_id": config_id,
                    "implementation_id": implementation_id,
                    "platform": "adobe_launch" if heal_context else "adobe",
                },
            )

        if original_audit_id:
            from services.audit_workflow_timing import complete_auto_heal_stage

            complete_auto_heal_stage(
                int(original_audit_id),
                success=True,
                implementation_id=implementation_id,
            )

        if heal_context.get("auto_verify"):
            try:
                from services.launch_auto_heal.core.runtime_proof import run_post_heal_auto_verify

                scoped_project_data = heal_context.get("scoped_project_data")
                if not isinstance(scoped_project_data, dict):
                    scoped_project_data = (
                        implementation_request.xdr_config
                        if isinstance(implementation_request.xdr_config, dict)
                        else {}
                    )
                verify_context = {
                    **heal_context,
                    "project_id": project_id,
                }
                library_build_skipped = False
                with DatabaseSessionManager() as db:
                    config = db.get(AutotagConfigureDB, config_id)
                    completion_details = getattr(config, "completion_details", None) if config else None
                    if isinstance(completion_details, str):
                        try:
                            completion_details = json.loads(completion_details)
                        except json.JSONDecodeError:
                            completion_details = {}
                    if isinstance(completion_details, dict):
                        library_build = completion_details.get("library_build") or {}
                        if isinstance(library_build, dict):
                            library_build_skipped = bool(library_build.get("skipped"))
                proof_result = await run_post_heal_auto_verify(
                    scoped_project_data,
                    verify_context,
                    library_build_skipped=library_build_skipped,
                )
                logger.info(
                    "Auto-verify after heal %s: skipped=%s rows=%s",
                    implementation_id,
                    proof_result.get("skipped"),
                    len(proof_result.get("row_results") or {}),
                )
            except Exception as verify_error:
                logger.warning(
                    "Auto-verify after heal %s failed: %s",
                    implementation_id,
                    verify_error,
                    exc_info=True,
                )

    except Exception as e:
        if original_audit_id:
            try:
                from services.audit_workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=False,
                    implementation_id=implementation_id,
                )
            except Exception as timing_error:
                logger.warning(
                    "Failed to record Auto-Heal timing failure for audit_id=%s: %s",
                    original_audit_id,
                    timing_error,
                )
        with DatabaseSessionManager() as db:
            log_activity_for_actor(
                db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="ADOBE_DEPLOY_FAILED",
                description=f"Adobe deploy failed for project {project_id or config_id}",
                details={
                    "project_id": project_id,
                    "config_id": config_id,
                    "implementation_id": implementation_id,
                    "platform": "adobe",
                    "error": str(e),
                },
            )
        logger.error(
            "Adobe deploy failed for config %s: %s",
            config_id,
            e,
            exc_info=True,
        )
    finally:
        if launch_property_id:
            from services.adobe_launch_deploy_lock import release_launch_property_deploy_lock

            release_launch_property_deploy_lock(launch_property_id, implementation_id)

@router.post("/configure", response_model=Dict[str, Any])
async def save_autotag_configuration(
    request: Dict[str, Any] = Body(..., 
        examples={
            "default": {
                "summary": "Autotag configuration request",
                "value": {
                    "project_id": 1,
                    "auto_tag_schema_details": {
                        "client_id": "your_client_id",
                        "client_secret": "your_client_secret",
                        "scope": "AdobeID,openid,read_organizations",
                        "organization_id": "your_org_id",
                        "company_id": "your_company_id",
                        "report_suite_dev": "dev_suite",
                        "report_suite_staging": "staging_suite",
                        "report_suite_prod": "prod_suite",
                        "property_name": "Test Property",
                        "access_token": "your_access_token"
                    },
                    "auto_tag_project_details": {
                        "project_title": "Test Project",
                        "project_domain": "example.com",
                        "project_platform": "web",
                        "goals": []
                    }
                }
            }
        }
    ),
    db: Session = Depends(get_db)
):
    """Save autotag configuration to database"""
    try:
        project_id = request.get("project_id")
        auto_tag_schema_details = request.get("auto_tag_schema_details", {})
        auto_tag_project_details = request.get("auto_tag_project_details", {})
        
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Check if project exists
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")

        aep_provisioning: Optional[Dict[str, Any]] = None

        existing_config = db.exec(
            select(AutotagConfigureDB)
            .where(AutotagConfigureDB.project_id == project_id)
            .order_by(desc(AutotagConfigureDB.created_at))
        ).first()
        if existing_config:
            try:
                existing_schema_details = json.loads(existing_config.auto_tag_schema_details or "{}")
            except json.JSONDecodeError:
                existing_schema_details = {}
            from services.aep_config import merge_aep_connect_persisted_fields

            auto_tag_schema_details = merge_aep_connect_persisted_fields(
                existing_schema_details,
                auto_tag_schema_details,
            )

        property_mode = str(auto_tag_schema_details.get("property_mode") or "").strip().lower()
        if property_mode == "existing":
            property_id = resolve_configured_launch_property_id(auto_tag_schema_details)
            if not is_usable_launch_property_id(property_id):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Select an existing Adobe Launch property before saving. "
                        "Auto Heal deploys to a connected Reactor property id (PR…), not a property name."
                    ),
                )
            launch_credentials = resolve_adobe_credentials_from_storage(auto_tag_schema_details)
            await AutotagService().verify_launch_deploy_access(
                launch_credentials,
                property_id=property_id,
            )
            is_aep_websdk_connect = bool(
                str(auto_tag_schema_details.get("x_sandbox_name") or "").strip()
                or str(auto_tag_schema_details.get("datastream_id") or "").strip()
            )
            if is_aep_websdk_connect:
                from autotag_main import _detect_aep_modules_from_goals
                from services.aep_client import resolve_aep_client
                from services.aep_cloud_setup import ensure_aep_web_event_schema_for_connect

                autotag_service = AutotagService()
                try:
                    access_token = await autotag_service.authenticate(launch_credentials)
                    sandbox_name = resolve_sandbox_name(auto_tag_schema_details)
                    project_title = str(
                        (auto_tag_project_details or {}).get("project_title")
                        or (auto_tag_project_details or {}).get("project_name")
                        or getattr(project, "title", None)
                        or getattr(project, "name", None)
                        or f"Project {project_id}"
                    ).strip()
                    selected_modules = _detect_aep_modules_from_goals(
                        auto_tag_project_details if isinstance(auto_tag_project_details, dict) else {}
                    )
                    aep_client = await resolve_aep_client(
                        launch_credentials,
                        sandbox_name,
                        service=autotag_service,
                        access_token=access_token,
                    )
                    schema_result = await ensure_aep_web_event_schema_for_connect(
                        aep_client=aep_client,
                        autotag_service=autotag_service,
                        access_token=access_token,
                        launch_credentials=launch_credentials,
                        property_id=property_id,
                        project_title=project_title,
                        selected_modules=selected_modules,
                        existing_binding=resolve_aep_cloud_binding(auto_tag_schema_details),
                    )
                except HTTPException:
                    raise
                except Exception as exc:
                    logger.error("AEP schema provisioning on save failed: %s", exc, exc_info=True)
                    raise HTTPException(
                        status_code=502,
                        detail=(
                            "Could not create the Web Events XDM schema in AEP during save. "
                            f"{exc}"
                        ),
                    ) from exc
                auto_tag_schema_details["aep_schema_id"] = schema_result["schema_id"]
                auto_tag_schema_details["aep_schema_version"] = schema_result.get("schema_version") or "1.0"
                auto_tag_schema_details["aep_schema_title"] = schema_result.get("schema_title") or ""
                if not schema_result.get("dataset_id"):
                    raise HTTPException(
                        status_code=502,
                        detail=(
                            "Save Configuration created or reused the schema but could not resolve "
                            "the Web Event dataset id. Check AEP Catalog access and retry save."
                        ),
                    )
                auto_tag_schema_details["aep_dataset_id"] = schema_result["dataset_id"]
                if schema_result.get("dataset_name"):
                    auto_tag_schema_details["aep_dataset_name"] = schema_result["dataset_name"]
                if schema_result.get("tenant_id"):
                    auto_tag_schema_details["aep_tenant"] = schema_result["tenant_id"]
                auto_tag_schema_details["x_sandbox_name"] = sandbox_name
                datastream_id = str(auto_tag_schema_details.get("datastream_id") or "").strip()
                if (
                    datastream_id
                    and schema_result.get("dataset_id")
                    and schema_result.get("schema_id")
                ):
                    from services.aep_cloud_setup import ensure_property_datastream_aep_binding

                    try:
                        bind_result = await ensure_property_datastream_aep_binding(
                            aep_client=aep_client,
                            datastream_id=datastream_id,
                            dataset_id=str(schema_result["dataset_id"]),
                            schema_id=str(schema_result["schema_id"]),
                            strict_live=True,
                        )
                    except HTTPException:
                        raise
                    except Exception as exc:
                        logger.error(
                            "AEP datastream binding on save failed: %s", exc, exc_info=True
                        )
                        raise HTTPException(
                            status_code=502,
                            detail=(
                                "Could not bind the property datastream to the Web Event dataset "
                                f"during save. {exc}"
                            ),
                        ) from exc
                else:
                    bind_result = None
                aep_provisioning = {
                    "schema_id": schema_result.get("schema_id"),
                    "schema_version": schema_result.get("schema_version"),
                    "dataset_id": schema_result.get("dataset_id"),
                    "dataset_name": schema_result.get("dataset_name"),
                    "datastream_id": datastream_id or None,
                    "datastream_binding": bind_result,
                    "created": bool(schema_result.get("created")),
                    "source": schema_result.get("source"),
                }
        elif property_mode == "new":
            auto_tag_schema_details["property_id"] = ""
            auto_tag_schema_details["selected_existing_property"] = ""

        if existing_config:
            try:
                existing_schema = json.loads(existing_config.auto_tag_schema_details or "{}")
            except json.JSONDecodeError:
                existing_schema = {}
            auto_tag_schema_details = preserve_heal_histories_in_schema_update(
                existing_schema,
                auto_tag_schema_details,
            )
            existing_config.auto_tag_schema_details = json.dumps(auto_tag_schema_details)
            existing_config.auto_tag_project_details = json.dumps(auto_tag_project_details)
            existing_config.auto_tag_status = "configured"
            existing_config.updated_at = datetime.now(timezone.utc)
            db.add(existing_config)
            db.commit()
            db.refresh(existing_config)
            autotag_config = existing_config
        else:
            autotag_config = AutotagConfigureDB(
                project_id=project_id,
                auto_tag_schema_details=json.dumps(auto_tag_schema_details),
                auto_tag_project_details=json.dumps(auto_tag_project_details),
                auto_tag_status="configured",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db.add(autotag_config)
            db.commit()
            db.refresh(autotag_config)
        
        logger.info(f" Autotag configuration saved for project {project_id} with ID {autotag_config.id}")
        
        return {
            "id": autotag_config.id,
            "project_id": autotag_config.project_id,
            "status": autotag_config.auto_tag_status,
            "message": "Configuration saved successfully",
            "created_at": autotag_config.created_at.isoformat(),
            "updated_at": autotag_config.updated_at.isoformat(),
            "aep_provisioning": aep_provisioning,
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error saving autotag configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error saving autotag configuration: {str(e)}")


def _cleanup_expired_gtm_oauth_sessions() -> None:
    now = datetime.now(timezone.utc)
    expired_states = []
    for state, payload in gtm_oauth_sessions.items():
        created_at = payload.get("created_at")
        if not created_at or (now - created_at).total_seconds() > GTM_OAUTH_SESSION_TTL_SECONDS:
            expired_states.append(state)
    for state in expired_states:
        gtm_oauth_sessions.pop(state, None)


@router.post("/gtm/oauth/start", response_model=Dict[str, Any])
async def gtm_oauth_start(request: GtmOAuthStartRequest):
    """Create Google OAuth consent URL for GTM and store short-lived session state."""
    try:
        client_id = (request.client_id or "").strip()
        client_secret = (request.client_secret or "").strip()
        redirect_uri = (request.redirect_uri or "").strip()

        if not client_id or not client_secret:
            raise HTTPException(status_code=400, detail="GTM client ID and client secret are required")
        if not redirect_uri:
            raise HTTPException(status_code=400, detail="Redirect URI is required")

        _cleanup_expired_gtm_oauth_sessions()

        state = str(uuid.uuid4())
        gtm_oauth_sessions[state] = {
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "created_at": datetime.now(timezone.utc),
        }

        auth_params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": GTM_OAUTH_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        auth_url = f"{GTM_AUTH_URL}?{urllib.parse.urlencode(auth_params)}"

        return {
            "auth_url": auth_url,
            "state": state,
            "expires_in_seconds": GTM_OAUTH_SESSION_TTL_SECONDS,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"GTM OAuth start failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"GTM OAuth start failed: {str(e)}")


@router.post("/gtm/oauth/exchange", response_model=Dict[str, Any])
async def gtm_oauth_exchange(request: GtmOAuthExchangeRequest):
    """Exchange Google OAuth code for refresh token using previously stored state."""
    try:
        _cleanup_expired_gtm_oauth_sessions()
        session = gtm_oauth_sessions.pop((request.state or "").strip(), None)
        if not session:
            raise HTTPException(status_code=400, detail="OAuth session is missing or expired. Please authenticate again.")

        if session.get("redirect_uri") != (request.redirect_uri or "").strip():
            raise HTTPException(status_code=400, detail="Redirect URI mismatch for OAuth exchange.")

        payload = {
            "client_id": session["client_id"],
            "client_secret": session["client_secret"],
            "code": (request.code or "").strip(),
            "redirect_uri": session["redirect_uri"],
            "grant_type": "authorization_code",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            token_resp = await client.post(
                GTM_TOKEN_URL,
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            token_data = token_resp.json() if token_resp.headers.get("content-type", "").startswith("application/json") else {}

        if token_resp.status_code != 200:
            error_detail = token_data.get("error_description") or token_data.get("error") or token_resp.text
            raise HTTPException(status_code=400, detail=f"Failed to complete Google OAuth consent: {error_detail}")

        refresh_token = token_data.get("refresh_token")
        access_token = token_data.get("access_token")
        if not refresh_token:
            raise HTTPException(
                status_code=400,
                detail="Google did not return a refresh token. Re-consent with the same account and ensure consent is accepted.",
            )

        return {
            "refresh_token": refresh_token,
            "access_token": access_token,
            "token_type": token_data.get("token_type", "Bearer"),
            "expires_in": token_data.get("expires_in"),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"GTM OAuth exchange failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"GTM OAuth exchange failed: {str(e)}")


@router.post("/gtm/list-accounts", response_model=Dict[str, Any])
async def gtm_list_accounts(body: GtmApiCredentialsBody):
    """List Tag Manager accounts (same API as Postman OAuth → tagmanager.googleapis.com)."""
    try:
        access_token = await _gtm_access_token_from_refresh(
            body.client_id,
            body.client_secret,
            body.refresh_token,
        )
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                "https://tagmanager.googleapis.com/tagmanager/v2/accounts",
                headers={"Authorization": f"Bearer {access_token}"},
            )
        payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        if resp.status_code != 200:
            err = payload.get("error", {}).get("message") if isinstance(payload.get("error"), dict) else payload.get("error")
            raise HTTPException(
                status_code=resp.status_code if 400 <= resp.status_code < 600 else 502,
                detail=err or resp.text or "Failed to list GTM accounts",
            )
        raw_list = payload.get("account", []) or []
        accounts = []
        for a in raw_list:
            aid = str(a.get("accountId", "") or "").strip()
            if not aid:
                continue
            accounts.append(
                {
                    "account_id": aid,
                    "name": (a.get("name") or "").strip() or aid,
                }
            )
        return {"accounts": accounts}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"gtm_list_accounts failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list GTM accounts: {str(e)}")


@router.post("/gtm/list-containers", response_model=Dict[str, Any])
async def gtm_list_containers(body: GtmListContainersRequest):
    """List containers for a GTM account."""
    try:
        account_id = (body.account_id or "").strip()
        if not account_id:
            raise HTTPException(status_code=400, detail="account_id is required")
        access_token = await _gtm_access_token_from_refresh(
            body.client_id,
            body.client_secret,
            body.refresh_token,
        )
        url = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers"
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                url,
                headers={"Authorization": f"Bearer {access_token}"},
            )
        payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        if resp.status_code != 200:
            err = payload.get("error", {}).get("message") if isinstance(payload.get("error"), dict) else payload.get("error")
            raise HTTPException(
                status_code=resp.status_code if 400 <= resp.status_code < 600 else 502,
                detail=err or resp.text or "Failed to list GTM containers",
            )
        raw_list = payload.get("container", []) or []
        usage_filter = (body.usage_context or "").strip().lower()
        containers = []
        for c in raw_list:
            cid = str(c.get("containerId", "") or "").strip()
            if not cid:
                continue
            if usage_filter:
                ctx_raw = c.get("usageContext") or []
                ctx_norm = [str(x).strip().lower() for x in ctx_raw if x is not None]
                if usage_filter not in ctx_norm:
                    continue
            public_id = (c.get("publicId") or "").strip()
            cname = (c.get("name") or "").strip() or cid
            label = f"{cname}"
            if public_id:
                label = f"{cname} ({public_id})"
            containers.append(
                {
                    "container_id": cid,
                    "name": cname,
                    "public_id": public_id or None,
                    "label": label,
                }
            )
        return {"containers": containers}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"gtm_list_containers failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list GTM containers: {str(e)}")


@router.post("/gtm/list-clients", response_model=Dict[str, Any])
async def gtm_list_clients(body: GtmListClientsRequest):
    """List GTM clients in a given account/container/workspace."""
    try:
        access_token = await _gtm_access_token_from_refresh(
            body.client_id,
            body.client_secret,
            body.refresh_token,
        )
        url = (
            "https://tagmanager.googleapis.com/tagmanager/v2/"
            f"accounts/{body.account_id}/containers/{body.container_id}/workspaces/{body.workspace_id}/clients"
        )
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {access_token}"})
        if resp.status_code != 200:
            detail = ""
            try:
                detail = resp.json().get("error", {}).get("message", "")
            except Exception:
                detail = resp.text
            raise HTTPException(
                status_code=resp.status_code,
                detail=f"Failed to list GTM clients: {detail or resp.text}",
            )
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        clients = []
        for item in (data.get("client") or []):
            cid = str(item.get("clientId", "")).strip()
            name = str(item.get("name", "")).strip()
            if not cid or not name:
                continue
            clients.append({"client_id": cid, "name": name})
        return {"clients": clients}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"gtm_list_clients failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to list GTM clients: {str(e)}")


@router.post("/gtm/configure", response_model=Dict[str, Any])
async def save_gtm_configuration(
    request: GtmConfigureRequest,
    db: Session = Depends(get_db)
):
    """Save GTM-only configuration and run a lightweight connectivity probe."""
    try:
        # Validate project existence
        project = db.get(ProjectDB, request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {request.project_id} not found")

        schema = request.auto_tag_schema_details
        deploy_type = (schema.gtm_deploy_type or "client").strip().lower()
        if deploy_type not in ("client", "server"):
            raise HTTPException(status_code=400, detail="gtm_deploy_type must be either 'client' or 'server'")

        # Validate measurement ID format (G-XXXXX style)
        measurement_id = (schema.gtm_measurement_id or "").strip()
        if not re.match(r"^G-[A-Za-z0-9]+$", measurement_id):
            raise HTTPException(
                status_code=400,
                detail="Measurement ID is required and must be in G-XXXXX format"
            )

        tagging_url: Optional[str] = None
        if deploy_type == "server":
            try:
                _require_gtm_web_public_id(schema.gtm_web_container_public_id or "")
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve)) from ve
            try:
                tagging_url = _parse_tagging_server_url_optional(schema.gtm_server_tagging_url)
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve)) from ve

        # Step 1: Validate OAuth credentials and refresh token by requesting access token.
        credentials_valid = False
        credential_validation_detail = "Credential validation not executed"
        access_token: Optional[str] = None
        try:
            token_payload = {
                "client_id": schema.gtm_client_id,
                "client_secret": schema.gtm_client_secret,
                "refresh_token": schema.gtm_refresh_token,
                "grant_type": "refresh_token",
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                token_response = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data=token_payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                token_data = token_response.json() if token_response.headers.get("content-type", "").startswith("application/json") else {}

                if token_response.status_code == 200 and token_data.get("access_token"):
                    credentials_valid = True
                    access_token = token_data.get("access_token")
                    credential_validation_detail = "OAuth credentials and refresh token are valid"
                elif token_response.status_code == 401 or token_data.get("error") == "invalid_client":
                    credentials_valid = False
                    credential_validation_detail = "Invalid GTM client credentials"
                elif token_data.get("error") == "invalid_grant":
                    credentials_valid = False
                    credential_validation_detail = "Invalid GTM refresh token"
                else:
                    credentials_valid = False
                    credential_validation_detail = f"Credential validation failed: {token_data.get('error', token_response.text)}"
        except Exception as cred_error:
            credentials_valid = False
            credential_validation_detail = f"Credential validation failed: {str(cred_error)}"

        if not credentials_valid:
            raise HTTPException(status_code=401, detail=credential_validation_detail)

        requested_container_id = (schema.gtm_container_id or "").strip()
        requested_container_name = (schema.gtm_container_name or "").strip()

        # Step 2: Get access token for GTM-authenticated operations.
        probe_status: Optional[int] = None
        reachable = False
        authenticated = False
        probe_message = "Probe not executed"

        access_token: Optional[str] = None
        try:
            token_payload = {
                "client_id": schema.gtm_client_id,
                "client_secret": schema.gtm_client_secret,
                "refresh_token": schema.gtm_refresh_token,
                "grant_type": "refresh_token",
            }
            async with httpx.AsyncClient(timeout=20.0) as client:
                token_resp = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data=token_payload,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                token_data = token_resp.json() if token_resp.headers.get("content-type", "").startswith("application/json") else {}
                if token_resp.status_code != 200 or not token_data.get("access_token"):
                    raise RuntimeError(f"Access token generation failed: {token_data.get('error', token_resp.text)}")
                access_token = str(token_data.get("access_token"))
        except Exception as token_error:
            raise HTTPException(status_code=401, detail=f"Failed to generate GTM access token: {str(token_error)}")

        # Step 3: Resolve container (existing id / existing name / create by name), then run connectivity probe.
        resolved_workspace_id: Optional[str] = None
        resolved_container_id: Optional[str] = None
        workspace_limit_message: Optional[str] = None
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                # Resolve container by id or name. If no ID and name is provided, create if missing.
                containers_url = (
                    f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{schema.gtm_account_id}/containers"
                )
                containers_resp = await client.get(
                    containers_url,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                if containers_resp.status_code != 200:
                    raise RuntimeError(
                        f"Failed to fetch containers: {containers_resp.status_code} {containers_resp.text}"
                    )
                containers_payload = containers_resp.json()
                containers = containers_payload.get("container", []) or []
                container_just_created = False

                if requested_container_id:
                    existing_by_id = next(
                        (
                            c
                            for c in containers
                            if str(c.get("containerId", "")).strip() == requested_container_id
                        ),
                        None,
                    )
                    if not existing_by_id:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Provided container ID '{requested_container_id}' not found in selected account.",
                        )
                    resolved_container_id = requested_container_id
                elif requested_container_name:
                    existing_by_name = next(
                        (
                            c
                            for c in containers
                            if str(c.get("name", "")).strip().lower() == requested_container_name.lower()
                        ),
                        None,
                    )
                    if existing_by_name and existing_by_name.get("containerId"):
                        resolved_container_id = str(existing_by_name.get("containerId", "")).strip()
                    else:
                        container_create_payload = {
                            "name": requested_container_name,
                            "usageContext": ["server"] if deploy_type == "server" else ["web"],
                        }
                        if deploy_type == "server" and tagging_url:
                            container_create_payload["taggingServerUrls"] = [tagging_url]
                        create_container_resp = await client.post(
                            containers_url,
                            headers={
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json",
                            },
                            json=container_create_payload,
                        )
                        if create_container_resp.status_code not in (200, 201):
                            raise RuntimeError(
                                f"Container creation failed: {create_container_resp.status_code} {create_container_resp.text}"
                            )
                        resolved_container_id = str(
                            create_container_resp.json().get("containerId", "")
                        ).strip()
                        if not resolved_container_id:
                            raise RuntimeError("Container created but containerId missing in response")
                        container_just_created = True
                else:
                    raise HTTPException(
                        status_code=400,
                        detail="Either container ID or container name is required for GTM configuration",
                    )

                if deploy_type == "server" and tagging_url and not container_just_created:
                    await _async_put_container_tagging_server_urls(
                        client,
                        access_token,
                        schema.gtm_account_id,
                        resolved_container_id,
                        [tagging_url],
                    )

                probe_url = (
                    f"https://tagmanager.googleapis.com/tagmanager/v2/"
                    f"accounts/{schema.gtm_account_id}/containers/{resolved_container_id}"
                )
                probe_response = await client.get(
                    probe_url,
                    headers={"Authorization": f"Bearer {access_token}"}
                )
                probe_status = probe_response.status_code
                # If we got any HTTP response, network connectivity is confirmed
                reachable = True
                authenticated = probe_status == 200
                if probe_status == 200:
                    probe_message = "Connected to GTM API successfully"
                elif probe_status in (401, 403):
                    probe_message = "GTM API reachable, but account/container access is unauthorized"
                else:
                    probe_message = f"GTM API reachable with status {probe_status}"
                # Workspace resolution:
                # 1) If workspace_id provided -> verify and use it
                # 2) Else use workspace_name (reuse existing or create new up to limit 3)
                requested_workspace_id = (schema.gtm_workspace_id or "").strip()
                workspace_name = (schema.gtm_workspace_name or "").strip()

                ws_url = (
                    f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{schema.gtm_account_id}"
                    f"/containers/{resolved_container_id}/workspaces"
                )
                ws_resp = await client.get(ws_url, headers={"Authorization": f"Bearer {access_token}"})
                if ws_resp.status_code != 200:
                    raise RuntimeError(f"Failed to fetch workspaces: {ws_resp.status_code} {ws_resp.text}")

                workspaces = ws_resp.json().get("workspace", []) or []
                if requested_workspace_id:
                    existing_by_id = next(
                        (w for w in workspaces if str(w.get("workspaceId", "")).strip() == requested_workspace_id),
                        None
                    )
                    if not existing_by_id:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Provided workspace ID '{requested_workspace_id}' not found in the selected container."
                        )
                    resolved_workspace_id = requested_workspace_id
                else:
                    if not workspace_name:
                        raise HTTPException(
                            status_code=400,
                            detail="Either workspace ID or workspace name is required for GTM configuration"
                        )
                    existing = next((w for w in workspaces if str(w.get("name", "")).strip().lower() == workspace_name.lower()), None)
                    if existing and existing.get("workspaceId"):
                        resolved_workspace_id = str(existing.get("workspaceId"))
                    else:
                        if len(workspaces) >= 3:
                            workspace_limit_message = (
                                "Workspace limit exceeded (maximum 3). "
                                "Please delete any workspace from GTM and try again."
                            )
                            raise HTTPException(status_code=400, detail=workspace_limit_message)

                        create_payload = {"name": workspace_name, "description": "Created by Auto Analytics GTM deploy"}
                        create_resp = await client.post(
                            ws_url,
                            headers={
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json",
                            },
                            json=create_payload,
                        )
                        if create_resp.status_code not in (200, 201):
                            raise RuntimeError(f"Workspace creation failed: {create_resp.status_code} {create_resp.text}")
                        resolved_workspace_id = str(create_resp.json().get("workspaceId", ""))
                        if not resolved_workspace_id:
                            raise RuntimeError("Workspace created but workspaceId missing in response")

                # Server deploy: list clients; create or PUT server gtm_client with allowed web container public ID.
                if deploy_type == "server":
                    web_pub = _require_gtm_web_public_id(schema.gtm_web_container_public_id or "")
                    project_key_probe = _build_project_key(schema.model_dump(), request.project_id, project)
                    server_client_name = _auto_server_gtm_client_name(project_key_probe)
                    region_val = (
                        (schema.gtm_server_client_region or "").strip()
                        or GTM_SERVER_CLIENT_REGION_DEFAULT
                    )
                    logger.info(
                        "GTM configure probe: server client name=%s allowed_web_public_id=%s",
                        server_client_name,
                        web_pub,
                    )
                    clients_url = (
                        f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{schema.gtm_account_id}"
                        f"/containers/{resolved_container_id}/workspaces/{resolved_workspace_id}/clients"
                    )
                    clients_resp = await client.get(
                        clients_url,
                        headers={"Authorization": f"Bearer {access_token}"},
                    )
                    if clients_resp.status_code != 200:
                        raise RuntimeError(
                            f"Failed to fetch GTM clients: {clients_resp.status_code} {clients_resp.text}"
                        )
                    existing_clients = clients_resp.json().get("client", []) or []
                    existing_client = next(
                        (
                            c
                            for c in existing_clients
                            if str(c.get("name", "")).strip().lower() == server_client_name.lower()
                        ),
                        None,
                    )
                    param_list = _server_gtm_client_parameters(web_pub, region_val)
                    if not existing_client:
                        client_payload = {
                            "name": server_client_name,
                            "type": "gtm_client",
                            "parameter": param_list,
                        }
                        create_client_resp = await client.post(
                            clients_url,
                            headers={
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json",
                            },
                            json=client_payload,
                        )
                        if create_client_resp.status_code not in (200, 201):
                            raise RuntimeError(
                                f"Server GTM client creation failed: {create_client_resp.status_code} {create_client_resp.text}"
                            )
                        logger.info("GTM configure probe: created server GTM client name=%s", server_client_name)
                    else:
                        cid_existing = str(existing_client.get("clientId", "")).strip()
                        if not cid_existing:
                            raise RuntimeError("Existing server GTM client missing clientId in API response")
                        put_payload: Dict[str, Any] = {
                            "name": server_client_name,
                            "type": "gtm_client",
                            "parameter": param_list,
                        }
                        fp = existing_client.get("fingerprint")
                        if fp is not None and str(fp).strip():
                            put_payload["fingerprint"] = str(fp)
                        put_resp = await client.put(
                            f"{clients_url}/{cid_existing}",
                            headers={
                                "Authorization": f"Bearer {access_token}",
                                "Content-Type": "application/json",
                            },
                            json=put_payload,
                        )
                        if put_resp.status_code not in (200, 201):
                            raise RuntimeError(
                                f"Server GTM client update failed: {put_resp.status_code} {put_resp.text}"
                            )
                        logger.info(
                            "GTM configure probe: updated server GTM client name=%s allowed_web=%s",
                            server_client_name,
                            web_pub,
                        )

        except HTTPException:
            raise
        except Exception as probe_error:
            reachable = False
            authenticated = False
            probe_message = f"GTM API probe failed: {str(probe_error)}"

        # Persist resolved workspace id so deploy implementation always uses created/reused workspace.
        schema_dict = request.auto_tag_schema_details.model_dump()
        schema_dict["gtm_deploy_type"] = deploy_type
        if resolved_container_id:
            schema_dict["gtm_container_id"] = resolved_container_id
        if resolved_workspace_id:
            schema_dict["gtm_workspace_id"] = resolved_workspace_id

        # Persist GTM configuration for this project
        autotag_config = AutotagConfigureDB(
            project_id=request.project_id,
            auto_tag_schema_details=json.dumps(schema_dict),
            auto_tag_project_details=json.dumps(request.auto_tag_project_details or {}),
            auto_tag_status="configured",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        db.add(autotag_config)
        db.commit()
        db.refresh(autotag_config)

        return {
            "id": autotag_config.id,
            "project_id": autotag_config.project_id,
            "status": autotag_config.auto_tag_status,
            "message": "GTM configuration saved successfully",
            "deploy_type": deploy_type,
            "connectivity": {
                "credentials_valid": credentials_valid,
                "credentials_details": credential_validation_detail,
                "reachable": reachable,
                "authenticated": authenticated,
                "http_status": probe_status,
                "details": probe_message,
                "container_id": resolved_container_id,
                "workspace_id": resolved_workspace_id,
            },
            "created_at": autotag_config.created_at.isoformat(),
            "updated_at": autotag_config.updated_at.isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error saving GTM configuration: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error saving GTM configuration: {str(e)}")


_GTM_SCHEMA_KEYS = (
    "gtm_deploy_type",
    "gtm_account_id",
    "gtm_container_id",
    "gtm_container_name",
    "gtm_workspace_id",
    "gtm_workspace_name",
    "gtm_client_id",
    "gtm_client_secret",
    "gtm_refresh_token",
    "gtm_measurement_id",
    "gtm_web_container_public_id",
    "gtm_server_tagging_url",
)


def _schema_has_gtm_connection(schema: Dict[str, Any]) -> bool:
    return bool(
        str(schema.get("gtm_client_id") or "").strip()
        or str(schema.get("gtm_refresh_token") or "").strip()
        or str(schema.get("gtm_measurement_id") or "").strip()
        or str(schema.get("gtm_container_id") or "").strip()
        or str(schema.get("gtm_container_name") or "").strip()
    )


def _clear_gtm_from_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    cleared = dict(schema)
    for key in _GTM_SCHEMA_KEYS:
        cleared.pop(key, None)
    cleared["gtm_disconnected"] = True
    cleared["gtm_disconnected_at"] = datetime.now(timezone.utc).isoformat()
    return cleared


@router.delete("/gtm/disconnect/{project_id}", response_model=Dict[str, Any])
def disconnect_gtm_configuration(project_id: int, db: Session = Depends(get_db)):
    """Disconnect GTM for a project by clearing saved credentials (keeps config rows for FK integrity)."""
    try:
        project = db.get(ProjectDB, project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")

        configs = db.exec(
            select(AutotagConfigureDB).where(AutotagConfigureDB.project_id == project_id)
        ).all()

        disconnected = 0
        for config in configs:
            schema: Dict[str, Any] = {}
            if config.auto_tag_schema_details:
                try:
                    parsed = json.loads(config.auto_tag_schema_details)
                    if isinstance(parsed, dict):
                        schema = parsed
                except json.JSONDecodeError:
                    schema = {}

            if not _schema_has_gtm_connection(schema):
                continue

            config.auto_tag_schema_details = json.dumps(_clear_gtm_from_schema(schema))
            config.auto_tag_status = "disconnected"
            config.updated_at = datetime.now(timezone.utc)
            db.add(config)
            disconnected += 1

        if disconnected == 0:
            raise HTTPException(
                status_code=404,
                detail=f"No GTM configuration found for project {project_id}",
            )

        db.commit()
        logger.info(
            "GTM disconnected for project %s (%s config(s) cleared)",
            project_id,
            disconnected,
        )
        return {
            "project_id": project_id,
            "message": "GTM disconnected successfully",
            "disconnected_configurations": disconnected,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error("Error disconnecting GTM for project %s: %s", project_id, str(e))
        raise HTTPException(status_code=500, detail=f"Error disconnecting GTM: {str(e)}")


def _gtm_step(step_id: str, name: str, description: str, status: str = "pending", result: Optional[Dict[str, Any]] = None, error: Optional[str] = None) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "id": step_id,
        "name": name,
        "description": description,
        "status": status,
        "started_at": now_iso if status in ["running", "completed", "error"] else None,
        "completed_at": now_iso if status in ["completed", "error"] else None,
        "result": result or {},
        "error": error,
    }


def _gtm_log(level: str, message: str) -> Dict[str, str]:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "message": message
    }


def _save_gtm_progress(
    db: Session,
    config: AutotagConfigureDB,
    *,
    status: str,
    current_step: int,
    total_steps: int,
    steps: List[Dict[str, Any]],
    logs: List[Dict[str, Any]],
    results: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> None:
    payload = {
        "implementation_id": str(config.implementation_id or ""),
        "status": status,
        "current_step": current_step,
        "total_steps": total_steps,
        "steps": steps,
        "results": results or {},
        "error": error,
        "implementation_finalized": status == "completed",
    }
    config.auto_tag_status = "failed" if status == "error" else ("completed" if status == "completed" else "implementing")
    config.implementation_results = json.dumps(payload)
    config.implementation_logs = json.dumps(logs)
    config.updated_at = datetime.now(timezone.utc)
    db.add(config)
    db.commit()
    db.refresh(config)


def _token_from_refresh(client_id: str, client_secret: str, refresh_token: str) -> str:
    token_payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://oauth2.googleapis.com/token",
            data=token_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        if resp.status_code != 200 or not data.get("access_token"):
            raise RuntimeError(f"Failed to get access token: {data.get('error', resp.text)}")
        return str(data["access_token"])


def _gtm_request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, str]] = None,
    max_retries: int = 5,
    base_backoff_seconds: float = 2.0,
    min_pacing_seconds: float = 2.1,
) -> httpx.Response:
    """Make GTM API request with rate-limit retry and pacing."""
    last_response: Optional[httpx.Response] = None

    for attempt in range(max_retries + 1):
        response = client.request(
            method,
            url,
            headers=headers,
            json=json_body,
            params=params,
        )
        last_response = response

        if response.status_code != 429:
            time.sleep(min_pacing_seconds)
            return response

        if attempt < max_retries:
            sleep_seconds = base_backoff_seconds * (2 ** attempt)
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    sleep_seconds = max(sleep_seconds, float(retry_after))
                except ValueError:
                    pass
            time.sleep(sleep_seconds)
            continue

        time.sleep(min_pacing_seconds)
        return response

    if last_response is None:
        raise RuntimeError("No GTM response received")
    return last_response


def _gtm_normalize_container_version_rel_path(raw_path: str) -> Optional[str]:
    p = (raw_path or "").strip()
    if not p:
        return None
    pfx = "https://tagmanager.googleapis.com/tagmanager/v2/"
    if p.startswith(pfx):
        p = p[len(pfx) :].lstrip("/")
    rel = p.rstrip("/")
    if "/versions/" not in rel:
        return None
    return rel


def _gtm_publish_rel_candidates(
    container_version: Dict[str, Any],
    fallback_account_id: str,
    fallback_container_id: str,
    version_id_display: str,
) -> List[str]:
    """
    Ordered publish path candidates (accounts/.../versions/...). New containers may need
    IDs from containerVersion rather than saved config; fingerprint-only 404s are handled separately.
    """
    seen: set = set()
    out: List[str] = []

    def add(rel: str) -> None:
        r = rel.strip().rstrip("/")
        if r and r not in seen:
            seen.add(r)
            out.append(r)

    pr = _gtm_normalize_container_version_rel_path(str(container_version.get("path") or ""))
    if pr:
        add(pr)

    acc_cv = str(container_version.get("accountId") or "").strip()
    ctr_cv = str(container_version.get("containerId") or "").strip()
    vid_cv = str(container_version.get("containerVersionId") or "").strip()
    if acc_cv and ctr_cv and vid_cv:
        add(f"accounts/{acc_cv}/containers/{ctr_cv}/versions/{vid_cv}")

    fa = str(fallback_account_id or "").strip()
    fc = str(fallback_container_id or "").strip()
    vid_fb = str(version_id_display or "").strip()
    if fa and fc and vid_fb:
        add(f"accounts/{fa}/containers/{fc}/versions/{vid_fb}")

    if not out:
        raise RuntimeError(
            "GTM create_version response missing path and containerVersionId; cannot build publish URL"
        )
    return out


def _gtm_request_publish_container_version(
    client: httpx.Client,
    headers: Dict[str, str],
    container_version: Dict[str, Any],
    fallback_account_id: str,
    fallback_container_id: str,
    version_id_display: str,
    rels: Optional[List[str]] = None,
) -> httpx.Response:
    """
    POST :publish with fallbacks: try each rel path; without fingerprint first (avoids 404 on
    some new containers), then with fingerprint if present.
    """
    rel_list = rels or _gtm_publish_rel_candidates(
        container_version, fallback_account_id, fallback_container_id, version_id_display
    )
    fp_raw = container_version.get("fingerprint")
    fp_val = str(fp_raw).strip() if fp_raw is not None and str(fp_raw).strip() else ""
    fp_params: Optional[Dict[str, str]] = {"fingerprint": fp_val} if fp_val else None

    last_resp: Optional[httpx.Response] = None
    for rel in rel_list:
        url = f"https://tagmanager.googleapis.com/tagmanager/v2/{rel}:publish"
        for params in (None, fp_params) if fp_params else (None,):
            label = "no_fingerprint" if params is None else "with_fingerprint"
            logger.info("GTM publish attempt path=%s mode=%s", rel, label)
            last_resp = _gtm_request_with_retry(
                client, "POST", url, headers=headers, params=params
            )
            if last_resp.status_code in (200, 201):
                return last_resp
    if last_resp is None:
        raise RuntimeError("GTM publish produced no response")
    return last_resp


def _sanitize_key(value: str) -> str:
    sanitized = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    return sanitized or "na"


def _sanitize_dlv_path(value: str) -> str:
    """
    Allow dot notation in DLV display names, sanitize other chars.

    IMPORTANT: Preserve original casing because data layer keys are case-sensitive
    and we want GTM variable names to match the documented paths (e.g. form.applicationStatus).
    """
    sanitized = re.sub(r"[^A-Za-z0-9.]+", "_", (value or "").strip())
    sanitized = re.sub(r"_+", "_", sanitized).strip("_")
    sanitized = re.sub(r"\.+", ".", sanitized).strip(".")
    return sanitized or "na"


def _gtm_trigger_event_name(value: str) -> str:
    """
    GTM Custom Event trigger matching is case-sensitive.
    Preserve the canonical dataLayer casing (ex: formLoad) when creating triggers.
    """
    raw = str(value or "").strip()
    lower = raw.lower()
    # Canonical mappings used by our dataLayer/event documents.
    mapping = {
        "formload": "formLoad",
        "formstart": "formStart",
        "formcomplete": "formComplete",
        "formstepscomplete": "formStepsComplete",
        "formcompletiontime": "formCompletionTime",
        "validationerrors": "validationErrors",
        # Note: dataLayer doc uses lower 'c' in 'campaign' for this event name.
        "internalcampaignclick": "internalcampaignClick",
        "searcheswithresult": "searchesWithResult",
        "searcheswithoutresult": "searchesWithoutResult",
        "searchresultclick": "searchResultClick",
        # "abandonment" is already canonical in lower-case.
    }
    return mapping.get(lower, raw)


def _build_project_key(schema: Dict[str, Any], config_id: int, project: Optional[ProjectDB] = None) -> str:
    # Preferred naming: project-based key for readability
    # Example target: embedur_ai_web
    if project:
        raw_name = (
            str(project.project_name or "").strip()
            or str(project.title or "").strip()
            or str(project.project_domain_url or "").strip()
        )
        platform = str(project.project_platform or "").strip()

        name_key = _sanitize_key(raw_name)
        platform_key = _sanitize_key(platform)

        if name_key and platform_key and name_key != "na" and platform_key != "na":
            return f"{name_key}_{platform_key}"
        if name_key and name_key != "na":
            return name_key

    # Fallback to previous deterministic key if project info isn't available
    account = _sanitize_key(str(schema.get("gtm_account_id", "")))
    container = _sanitize_key(str(schema.get("gtm_container_id", "")))
    return f"{account}_{container}_cfg{config_id}"


def _auto_server_gtm_client_name(project_key: str) -> str:
    # Suffix gtm so {{Client Name}} matches the server custom trigger (contains gtm).
    return f"AA|CLI|{project_key}|gtm"


def _require_gtm_web_public_id(raw: str) -> str:
    v = (raw or "").strip()
    if not v or not GTM_WEB_PUBLIC_ID_RE.match(v):
        raise ValueError("Client-side container public ID must match GTM-XXXXX")
    return v


def _server_gtm_client_parameters(web_public_id: str, region_val: str) -> List[Dict[str, Any]]:
    return [
        {"type": "boolean", "key": "activateResponseCompression", "value": "true"},
        {"type": "boolean", "key": "activateGeoResolution", "value": "true"},
        {"type": "boolean", "key": "activateDependencyServing", "value": "true"},
        {
            "type": "list",
            "key": "allowedContainerIds",
            "list": [
                {
                    "type": "map",
                    "map": [
                        {"type": "template", "key": "containerId", "value": web_public_id},
                    ],
                }
            ],
        },
        {"type": "template", "key": "region", "value": region_val},
    ]


def _client_googtag_base_parameters(measurement_id: str) -> List[Dict[str, Any]]:
    # Web GTM googtag per Postman "Create Base Tag (Google Tag) for GA4"; tagId + send_page_view only for client-only deploy.
    return [
        {"type": "template", "key": "tagId", "value": measurement_id},
        {
            "type": "list",
            "key": "configSettingsTable",
            "list": [
                {
                    "type": "map",
                    "map": [
                        {"type": "template", "key": "parameter", "value": "send_page_view"},
                        {"type": "template", "key": "parameterValue", "value": "true"},
                    ],
                },
            ],
        },
    ]


def _parse_tagging_server_url_optional(raw: Optional[str]) -> Optional[str]:
    s = (raw or "").strip()
    if not s:
        return None
    p = urllib.parse.urlparse(s)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError(
            "Server tagging URL must be http(s) with a host, e.g. https://sgtm.example.com"
        )
    return s


def _build_container_put_tagging_server_urls_body(container_get: Dict[str, Any], urls: List[str]) -> Dict[str, Any]:
    put_body: Dict[str, Any] = {
        "name": container_get.get("name") or "Container",
        "usageContext": container_get.get("usageContext") or ["server"],
        "taggingServerUrls": urls,
    }
    fp = container_get.get("fingerprint")
    if fp is not None:
        put_body["fingerprint"] = fp
    return put_body


def _sync_put_container_tagging_server_urls(
    http_client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    urls: List[str],
) -> None:
    if not urls:
        return
    path = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
    gr = http_client.get(path, headers=headers)
    if gr.status_code != 200:
        raise RuntimeError(f"Failed to load GTM container for taggingServerUrls: {gr.status_code} {gr.text}")
    data = gr.json() if gr.headers.get("content-type", "").startswith("application/json") else {}
    put_body = _build_container_put_tagging_server_urls_body(data, urls)
    pr = http_client.put(path, headers=headers, json=put_body)
    if pr.status_code not in (200, 201):
        raise RuntimeError(f"Failed to set taggingServerUrls on container: {pr.status_code} {pr.text}")
    logger.info("GTM taggingServerUrls applied container_id=%s urls=%s", container_id, urls)


async def _async_put_container_tagging_server_urls(
    http_client: httpx.AsyncClient,
    access_token: str,
    account_id: str,
    container_id: str,
    urls: List[str],
) -> None:
    if not urls:
        return
    path = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
    h = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    gr = await http_client.get(path, headers=h)
    if gr.status_code != 200:
        raise RuntimeError(f"Failed to load GTM container for taggingServerUrls: {gr.status_code} {gr.text}")
    data = gr.json() if gr.headers.get("content-type", "").startswith("application/json") else {}
    put_body = _build_container_put_tagging_server_urls_body(data, urls)
    pr = await http_client.put(path, headers=h, json=put_body)
    if pr.status_code not in (200, 201):
        raise RuntimeError(f"Failed to set taggingServerUrls on container: {pr.status_code} {pr.text}")
    logger.info("GTM configure: taggingServerUrls applied container_id=%s urls=%s", container_id, urls)


def _execute_gtm_implementation_with_db_update(
    implementation_id: str,
    config_id: int,
    heal_context: Optional[Dict[str, Any]] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    project_id: Optional[int] = None,
) -> None:
    db = Session(engine)
    logs: List[Dict[str, Any]] = []
    total_steps = 8
    steps = [
        _gtm_step("validate_auth", "Validate Authentication", "Validate OAuth refresh-token flow"),
        _gtm_step("verify_workspace", "Verify Workspace", "Validate GTM account/container/workspace access"),
        _gtm_step("create_variable", "Create Data Layer Variables", "Create required data layer variables in GTM"),
        _gtm_step("create_trigger", "Create Triggers", "Create custom event triggers in GTM"),
        _gtm_step(
            "create_base_googtag",
            "Create Base Google Tag",
            "Create Google Tag (googtag) for GA4 with All Pages trigger",
        ),
        _gtm_step("create_tag", "Create GA4 Tags", "Create GA4 event tags in GTM"),
        _gtm_step("create_version", "Create Version", "Create GTM container version"),
        _gtm_step("publish_version", "Publish Version", "Publish GTM container version"),
    ]

    try:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return

        schema = json.loads(config.auto_tag_schema_details or "{}")
        project = db.get(ProjectDB, config.project_id) if config.project_id else None
        account_id = str(schema.get("gtm_account_id", "")).strip()
        container_id = str(schema.get("gtm_container_id", "")).strip()
        workspace_id = str(schema.get("gtm_workspace_id", "")).strip()
        client_id = str(schema.get("gtm_client_id", "")).strip()
        client_secret = str(schema.get("gtm_client_secret", "")).strip()
        refresh_token = str(schema.get("gtm_refresh_token", "")).strip()
        measurement_id = str(schema.get("gtm_measurement_id", "")).strip()
        deploy_type = str(schema.get("gtm_deploy_type", "client")).strip().lower()
        if deploy_type not in ("client", "server"):
            deploy_type = "client"
        deploy_type_label = "Server Side GTM Deploy" if deploy_type == "server" else "Client Side GTM Deploy"
        if deploy_type == "server":
            total_steps = 9
            steps = [
                _gtm_step("validate_auth", "Validate Authentication", "Validate OAuth refresh-token flow"),
                _gtm_step("verify_workspace", "Verify Workspace", "Validate GTM account/container/workspace access"),
                _gtm_step(
                    "configure_server_container",
                    "Server Container",
                    "Verify server GTM container and apply tagging server URL (taggingServerUrls)",
                ),
                _gtm_step("ensure_server_client", "Verify/Create Server Client", "Fetch server client list and create GTM client when missing"),
                _gtm_step(
                    "create_builtin_variable",
                    "Create Built-in Variables",
                    "Enable Client Name and Visitor Region built-in variables",
                ),
                _gtm_step("create_custom_trigger", "Create Custom Trigger", "Create Server GTM custom trigger"),
                _gtm_step("create_server_ga4_tag", "Create GA4 Tags", "Create Server GTM GA4 tag (sgtmgaaw)"),
                _gtm_step("create_version", "Create Version", "Create GTM container version"),
                _gtm_step("publish_version", "Publish Version", "Publish GTM container version"),
            ]
        project_key = _build_project_key(schema, config_id, project)

        if not workspace_id:
            workspace_id = "1"

        logs.append(_gtm_log("INFO", f"Starting {deploy_type_label} implementation"))
        _save_gtm_progress(db, config, status="running", current_step=0, total_steps=total_steps, steps=steps, logs=logs)

        # Step 1: auth
        steps[0] = _gtm_step("validate_auth", "Validate Authentication", "Validate OAuth refresh-token flow", "running")
        _save_gtm_progress(db, config, status="running", current_step=1, total_steps=total_steps, steps=steps, logs=logs)
        access_token = _token_from_refresh(client_id, client_secret, refresh_token)
        logs.append(_gtm_log("SUCCESS", "OAuth token generated successfully"))
        steps[0] = _gtm_step("validate_auth", "Validate Authentication", "Validate OAuth refresh-token flow", "completed")
        _save_gtm_progress(db, config, status="running", current_step=1, total_steps=total_steps, steps=steps, logs=logs)

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        base = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}/workspaces/{workspace_id}"

        with httpx.Client(timeout=30.0) as client:
            # Server GTM: single trigger + single GA4 tag; no Define Goals catalog.
            event_definitions: List[Dict[str, Any]] = []
            if deploy_type != "server":
                complete_details = (
                    db.exec(
                        select(ProjectCompleteDetailsDB).where(
                            ProjectCompleteDetailsDB.project_id == config.project_id,
                            ProjectCompleteDetailsDB.is_active == True,
                        )
                    ).first()
                    if config.project_id
                    else None
                )
                project_data = (
                    complete_details.project_data
                    if complete_details and isinstance(complete_details.project_data, dict)
                    else {}
                )
                scoped_override = heal_context.get("scoped_project_data") if isinstance(heal_context, dict) else None
                if isinstance(scoped_override, dict):
                    effective_project_data = resolve_scoped_project_data_for_heal(
                        scoped_override,
                        heal_context or {},
                    )
                else:
                    effective_project_data = resolve_scoped_project_data_for_heal(
                        project_data,
                        heal_context or {},
                    )
                event_definitions = build_gtm_event_definitions_from_project_data(effective_project_data)
                if not event_definitions:
                    event_definitions = build_gtm_event_definitions_from_heal_rows(
                        list((heal_context or {}).get("heal_rows") or [])
                    )
                if not event_definitions:
                    raise RuntimeError(
                        "No deployable GTM events found from Define Goals. "
                        "Please complete Define Goals and ensure events have datalayer_event_name and dimensions have data_layer_path."
                    )

            heal_ctx = heal_context or {}
            deploy_manifest = new_deploy_manifest(
                issue_types=heal_ctx.get("issue_types"),
                categories=heal_ctx.get("categories"),
                deploy_all_goals=bool(heal_ctx.get("deploy_all_goals")),
                row_keys=heal_ctx.get("row_keys"),
                healed_by_email=actor_email,
                healed_by_user_id=actor_user_id,
                event_names=[
                    str(e.get("event_name", "")).strip()
                    for e in event_definitions
                    if str(e.get("event_name", "")).strip()
                ],
            )

            # Step 2: workspace verification (auto-resolve or create when prior workspace was published/deleted)
            steps[1] = _gtm_step("verify_workspace", "Verify Workspace", "Validate GTM account/container/workspace access", "running")
            _save_gtm_progress(db, config, status="running", current_step=2, total_steps=total_steps, steps=steps, logs=logs)
            original_workspace_id = workspace_id
            workspace_name = str(schema.get("gtm_workspace_name") or "").strip()
            workspace_id, created_workspace = resolve_or_create_deploy_workspace(
                client,
                headers,
                account_id,
                container_id,
                preferred_workspace_id=workspace_id,
                preferred_workspace_name=workspace_name or None,
            )
            base = workspace_api_base(account_id, container_id, workspace_id)
            ws_resp = _gtm_request_with_retry(
                client,
                "GET",
                base,
                headers=headers,
            )
            if ws_resp.status_code != 200:
                workspace_id = create_container_workspace(
                    client,
                    headers,
                    account_id,
                    container_id,
                    name=workspace_name or None,
                )
                created_workspace = True
                base = workspace_api_base(account_id, container_id, workspace_id)
                ws_resp = _gtm_request_with_retry(
                    client,
                    "GET",
                    base,
                    headers=headers,
                )
                if ws_resp.status_code != 200:
                    raise RuntimeError(
                        f"Workspace verification failed: {ws_resp.status_code} {ws_resp.text}"
                    )
            if workspace_id != original_workspace_id or created_workspace:
                persist_workspace_on_config(config, workspace_id)
                schema["gtm_workspace_id"] = workspace_id
                deploy_manifest["workspace_id_used"] = workspace_id
                db.add(config)
                db.commit()
                if created_workspace:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"Previous GTM workspace unavailable; created new workspace {workspace_id}",
                        )
                    )
                else:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"Previous GTM workspace unavailable; using workspace {workspace_id}",
                        )
                    )
            logs.append(_gtm_log("SUCCESS", "Workspace verified successfully"))
            steps[1] = _gtm_step("verify_workspace", "Verify Workspace", "Validate GTM account/container/workspace access", "completed")
            _save_gtm_progress(db, config, status="running", current_step=2, total_steps=total_steps, steps=steps, logs=logs)

            if deploy_type == "server":
                # Step 3: server container (verify + taggingServerUrls)
                steps[2] = _gtm_step(
                    "configure_server_container",
                    "Server Container",
                    "Verify server GTM container and apply tagging server URL (taggingServerUrls)",
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)
                container_resource_url = (
                    f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{account_id}/containers/{container_id}"
                )
                cverify = _gtm_request_with_retry(client, "GET", container_resource_url, headers=headers)
                if cverify.status_code != 200:
                    raise RuntimeError(
                        f"Server GTM container verification failed: {cverify.status_code} {cverify.text}"
                    )
                logs.append(
                    _gtm_log(
                        "SUCCESS",
                        f"Server GTM container verified (containerId={container_id})",
                    )
                )
                try:
                    tagging_impl = _parse_tagging_server_url_optional(str(schema.get("gtm_server_tagging_url") or ""))
                except ValueError as ve:
                    raise RuntimeError(str(ve)) from ve
                tagging_urls_updated = False
                if tagging_impl:
                    _sync_put_container_tagging_server_urls(
                        client, headers, account_id, container_id, [tagging_impl]
                    )
                    tagging_urls_updated = True
                    logs.append(
                        _gtm_log("SUCCESS", f"taggingServerUrls set on server container: {tagging_impl}")
                    )
                else:
                    logs.append(_gtm_log("INFO", "No server tagging URL in config; taggingServerUrls unchanged"))
                steps[2] = _gtm_step(
                    "configure_server_container",
                    "Server Container",
                    "Verify server GTM container and apply tagging server URL (taggingServerUrls)",
                    "completed",
                    result={
                        "container_id": container_id,
                        "tagging_server_url": tagging_impl,
                        "tagging_server_urls_updated": tagging_urls_updated,
                    },
                )
                _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

                try:
                    web_pub_impl = _require_gtm_web_public_id(str(schema.get("gtm_web_container_public_id", "") or ""))
                except ValueError as ve:
                    raise RuntimeError(str(ve)) from ve
                server_client_name = _auto_server_gtm_client_name(project_key)
                region_val = (
                    str(schema.get("gtm_server_client_region", "") or "").strip()
                    or GTM_SERVER_CLIENT_REGION_DEFAULT
                )
                param_list_impl = _server_gtm_client_parameters(web_pub_impl, region_val)
                logger.info(
                    "GTM server implement: ensure server client name=%s allowed_web_public_id=%s",
                    server_client_name,
                    web_pub_impl,
                )

                # Step 4: list/create server GTM client
                steps[3] = _gtm_step(
                    "ensure_server_client",
                    "Verify/Create Server Client",
                    "Fetch server client list and create GTM client when missing",
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)
                clients_resp = _gtm_request_with_retry(client, "GET", f"{base}/clients", headers=headers)
                if clients_resp.status_code != 200:
                    raise RuntimeError(f"Failed to list server clients: {clients_resp.status_code} {clients_resp.text}")
                existing_clients = clients_resp.json().get("client", []) or []
                existing_client = next(
                    (
                        c
                        for c in existing_clients
                        if str(c.get("name", "")).strip().lower() == server_client_name.lower()
                    ),
                    None,
                )
                server_client_created = False
                server_client_updated = False
                server_client_id = str(existing_client.get("clientId", "")).strip() if existing_client else ""
                if not existing_client:
                    create_client_payload = {
                        "name": server_client_name,
                        "type": "gtm_client",
                        "parameter": param_list_impl,
                    }
                    create_client_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/clients",
                        headers=headers,
                        json_body=create_client_payload,
                    )
                    if create_client_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Failed to create server GTM client: {create_client_resp.status_code} {create_client_resp.text}"
                        )
                    server_client_id = str(create_client_resp.json().get("clientId", "")).strip()
                    server_client_created = True
                else:
                    if not server_client_id:
                        raise RuntimeError("Existing server GTM client missing clientId in API response")
                    put_payload_impl: Dict[str, Any] = {
                        "name": server_client_name,
                        "type": "gtm_client",
                        "parameter": param_list_impl,
                    }
                    fp_impl = existing_client.get("fingerprint")
                    if fp_impl is not None and str(fp_impl).strip():
                        put_payload_impl["fingerprint"] = str(fp_impl)
                    put_client_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/clients/{server_client_id}",
                        headers=headers,
                        json_body=put_payload_impl,
                    )
                    if put_client_resp.status_code not in [200, 201]:
                        raise RuntimeError(
                            f"Failed to update server GTM client: {put_client_resp.status_code} {put_client_resp.text}"
                        )
                    server_client_updated = True
                logs.append(
                    _gtm_log(
                        "SUCCESS",
                        f"Server client ready: {server_client_name} (created={server_client_created}, updated={server_client_updated}, web_public_id={web_pub_impl})",
                    )
                )
                steps[3] = _gtm_step(
                    "ensure_server_client",
                    "Verify/Create Server Client",
                    "Fetch server client list and create GTM client when missing",
                    "completed",
                    result={
                        "client_name": server_client_name,
                        "client_id": server_client_id,
                        "created": server_client_created,
                        "updated": server_client_updated,
                        "web_container_public_id": web_pub_impl,
                        "existing_count": len(existing_clients),
                    },
                )
                _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)

                # Read existing triggers/tags once for upsert (single custom trigger + single GA4 tag).
                existing_triggers_by_name: Dict[str, Dict[str, Any]] = {}
                trigs_list_resp = _gtm_request_with_retry(client, "GET", f"{base}/triggers", headers=headers)
                if trigs_list_resp.status_code == 200:
                    for item in trigs_list_resp.json().get("trigger", []) or []:
                        name = str(item.get("name", "")).strip()
                        if name:
                            existing_triggers_by_name[name] = item

                existing_tags_by_name: Dict[str, Dict[str, Any]] = {}
                tags_list_resp = _gtm_request_with_retry(client, "GET", f"{base}/tags", headers=headers)
                if tags_list_resp.status_code == 200:
                    for item in tags_list_resp.json().get("tag", []) or []:
                        name = str(item.get("name", "")).strip()
                        if name:
                            existing_tags_by_name[name] = item

                created_triggers = 0
                updated_triggers = 0

                # Step 5: enable built-ins used by server client (Client Name trigger + Visitor Region in client region field).
                steps[4] = _gtm_step(
                    "create_builtin_variable",
                    "Create Built-in Variables",
                    "Enable Client Name and Visitor Region built-in variables",
                    "running",
                )
                _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)
                built_in_payload = {"type": "clientName", "name": "Client Name"}
                built_in_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/built_in_variables",
                    headers=headers,
                    json_body=built_in_payload,
                )
                built_in_created = built_in_resp.status_code in [200, 201]
                if not built_in_created:
                    built_in_error_text = (built_in_resp.text or "").lower()
                    if "already" not in built_in_error_text:
                        raise RuntimeError(
                            f"Built-in variable creation failed: {built_in_resp.status_code} {built_in_resp.text}"
                        )
                logs.append(_gtm_log("SUCCESS", "Built-in variable 'Client Name' is ready"))
                # Region field on the server client uses {{Visitor Region}}; enable that built-in or publish validation may fail.
                built_in_region_payload = {"type": "visitorRegion", "name": "Visitor Region"}
                built_in_region_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/built_in_variables",
                    headers=headers,
                    json_body=built_in_region_payload,
                )
                built_in_region_ok = built_in_region_resp.status_code in [200, 201]
                if not built_in_region_ok:
                    region_err = (built_in_region_resp.text or "").lower()
                    if "already" not in region_err:
                        raise RuntimeError(
                            f"Built-in variable Visitor Region failed: {built_in_region_resp.status_code} {built_in_region_resp.text}"
                        )
                logs.append(_gtm_log("SUCCESS", "Built-in variable 'Visitor Region' is ready"))
                steps[4] = _gtm_step(
                    "create_builtin_variable",
                    "Create Built-in Variables",
                    "Enable Client Name and Visitor Region built-in variables",
                    "completed",
                    result={"created": built_in_created, "visitor_region": built_in_region_ok},
                )
                _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)

                # Step 6: create custom trigger (single)
                steps[5] = _gtm_step("create_custom_trigger", "Create Custom Trigger", "Create Server GTM custom trigger", "running")
                _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)
                custom_trigger_name = f"AA|TRG|{project_key}|server_custom"
                custom_trigger_payload = {
                    "name": custom_trigger_name,
                    "type": "always",
                    "filter": [
                        {
                            "type": "contains",
                            "parameter": [
                                {"type": "template", "key": "arg0", "value": "{{Client Name}}"},
                                {"type": "template", "key": "arg1", "value": "gtm"},
                            ],
                        }
                    ],
                }
                existing_custom = existing_triggers_by_name.get(custom_trigger_name)
                if existing_custom and existing_custom.get("triggerId"):
                    custom_trigger_id = str(existing_custom.get("triggerId"))
                    custom_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/triggers/{custom_trigger_id}",
                        headers=headers,
                        json_body=custom_trigger_payload,
                    )
                    if custom_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Custom trigger update failed: {custom_resp.status_code} {custom_resp.text}")
                    updated_triggers += 1
                    custom_trigger_created = False
                    record_updated(
                        deploy_manifest,
                        "triggers",
                        custom_trigger_id,
                        custom_trigger_name,
                        event_name="server_custom",
                    )
                else:
                    custom_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/triggers",
                        headers=headers,
                        json_body=custom_trigger_payload,
                    )
                    if custom_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Custom trigger creation failed: {custom_resp.status_code} {custom_resp.text}")
                    custom_trigger_id = str(custom_resp.json().get("triggerId", ""))
                    created_triggers += 1
                    custom_trigger_created = True
                    record_created(
                        deploy_manifest,
                        "triggers",
                        custom_trigger_id,
                        custom_trigger_name,
                        event_name="server_custom",
                    )
                logs.append(_gtm_log("SUCCESS", "Server custom trigger is ready"))
                steps[5] = _gtm_step(
                    "create_custom_trigger",
                    "Create Custom Trigger",
                    "Create Server GTM custom trigger",
                    "completed",
                    result={"trigger_id": custom_trigger_id, "created": custom_trigger_created},
                )
                _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)

                # Step 7: single GA4 tag (sgtmgaaw) on custom trigger only
                steps[6] = _gtm_step("create_server_ga4_tag", "Create GA4 Tags", "Create Server GTM GA4 tag (sgtmgaaw)", "running")
                _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)
                created_tags = 0
                updated_tags = 0
                single_ga4_tag_name = f"AA|TAG|{project_key}|server_GA4"
                tag_payload = {
                    "name": single_ga4_tag_name,
                    "type": "sgtmgaaw",
                    "parameter": [
                        {"type": "boolean", "key": "redactVisitorIp", "value": "false"},
                        {"type": "template", "key": "epToIncludeDropdown", "value": "all"},
                        {"type": "template", "key": "upToIncludeDropdown", "value": "all"},
                        {"type": "template", "key": "measurementId", "value": measurement_id},
                    ],
                    "firingTriggerId": [custom_trigger_id] if custom_trigger_id else [],
                    "tagFiringOption": "oncePerEvent",
                }
                existing_tag = existing_tags_by_name.get(single_ga4_tag_name)
                if existing_tag and existing_tag.get("tagId"):
                    tag_id = str(existing_tag.get("tagId"))
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{tag_id}",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Server GA4 tag update failed: {tag_resp.status_code} {tag_resp.text}")
                    updated_tags += 1
                    record_updated(
                        deploy_manifest,
                        "tags",
                        tag_id,
                        single_ga4_tag_name,
                        event_name="server_ga4",
                    )
                else:
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "POST",
                        f"{base}/tags",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Server GA4 tag creation failed: {tag_resp.status_code} {tag_resp.text}")
                    new_server_tag_id = str(tag_resp.json().get("tagId", "")).strip()
                    record_created(
                        deploy_manifest,
                        "tags",
                        new_server_tag_id,
                        single_ga4_tag_name,
                        event_name="server_ga4",
                    )
                    created_tags += 1
                logs.append(_gtm_log("SUCCESS", f"Server GA4 tag synced: created {created_tags}, updated {updated_tags}"))
                steps[6] = _gtm_step(
                    "create_server_ga4_tag",
                    "Create GA4 Tags",
                    "Create Server GTM GA4 tag (sgtmgaaw)",
                    "completed",
                    result={"tags_created": created_tags, "tags_updated": updated_tags, "tag_name": single_ga4_tag_name},
                )
                _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)

                # Step 8: create container version
                steps[7] = _gtm_step("create_version", "Create Version", "Create GTM container version", "running")
                _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
                version_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}:create_version",
                    headers=headers,
                    json_body={"name": f"Auto Analytics Server GTM Deploy {int(time.time())}"},
                )
                if version_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Version creation failed: {version_resp.status_code} {version_resp.text}")
                version_data = version_resp.json() if version_resp.headers.get("content-type", "").startswith("application/json") else {}
                if isinstance(version_data, dict) and version_data.get("compilerError") is True:
                    logs.append(
                        _gtm_log(
                            "WARNING",
                            "GTM create_version set compilerError=true; continuing to publish. If publish fails, open the container in Tag Manager and fix any workspace issues.",
                        )
                    )
                container_version = version_data.get("containerVersion", {}) if isinstance(version_data, dict) else {}
                if not isinstance(container_version, dict):
                    container_version = {}
                new_ws = (
                    str(version_data.get("newWorkspacePath") or "").strip()
                    if isinstance(version_data, dict)
                    else ""
                )
                if new_ws:
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"GTM created a new default workspace after versioning: {new_ws}. Update workspace ID in config before the next deploy if needed.",
                        )
                    )
                version_id = str(container_version.get("containerVersionId", "")).strip()
                if not version_id:
                    version_path = str(container_version.get("path", "")).strip()
                    if version_path:
                        version_id = version_path.split("/")[-1]
                if not version_id:
                    raise RuntimeError("Version creation succeeded but version id not found in response")
                publish_paths = _gtm_publish_rel_candidates(
                    container_version, account_id, container_id, version_id
                )
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM publish candidate paths: {publish_paths}",
                    )
                )
                logs.append(_gtm_log("SUCCESS", f"Container version created: {version_id}"))
                steps[7] = _gtm_step(
                    "create_version",
                    "Create Version",
                    "Create GTM container version",
                    "completed",
                    result={"version_id": version_id, "publish_paths": publish_paths},
                )
                _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)

                # Step 9: publish version (fallback paths + try without fingerprint before with)
                steps[8] = _gtm_step("publish_version", "Publish Version", "Publish GTM container version", "running")
                _save_gtm_progress(db, config, status="running", current_step=9, total_steps=total_steps, steps=steps, logs=logs)
                publish_resp = _gtm_request_publish_container_version(
                    client,
                    headers,
                    container_version,
                    account_id,
                    container_id,
                    version_id,
                    rels=publish_paths,
                )
                if publish_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Publish failed: {publish_resp.status_code} {publish_resp.text}")
                logs.append(_gtm_log("SUCCESS", f"Published container version: {version_id}"))
                steps[8] = _gtm_step(
                    "publish_version",
                    "Publish Version",
                    "Publish GTM container version",
                    "completed",
                    result={"published_version_id": version_id},
                )
                _save_gtm_progress(db, config, status="running", current_step=9, total_steps=total_steps, steps=steps, logs=logs)
                finalize_deploy_workspace_after_publish(
                    config,
                    workspace_id_used=workspace_id,
                    version_data=version_data if isinstance(version_data, dict) else {},
                    deploy_manifest=deploy_manifest,
                )
                if deploy_manifest.get("post_publish_workspace_id"):
                    logs.append(
                        _gtm_log(
                            "INFO",
                            f"GTM active workspace saved as {deploy_manifest['post_publish_workspace_id']}",
                        )
                    )

                results = {
                    "deploy_type": deploy_type,
                    "deploy_type_label": deploy_type_label,
                    "property_name": "GTM Server Container",
                    "property_id": container_id,
                    "extensions_count": 0,
                    "data_elements_count": 0,
                    "rules_count": created_triggers,
                    "environments_count": 1,
                    "head_tag_scripts": {},
                    "tags_count": created_tags,
                    "tags_updated": updated_tags,
                    "triggers_updated": updated_triggers,
                    "variables_updated": 0,
                    "events_covered": 0,
                    "published_version_id": version_id,
                    "server_client_name": server_client_name,
                    "deploy_manifest": deploy_manifest,
                }
                logs.append(_gtm_log("SUCCESS", "Server Side GTM deploy implementation completed successfully"))
                append_gtm_heal_history(
                    config,
                    implementation_id,
                    deploy_manifest,
                    actor_email=actor_email,
                    actor_user_id=actor_user_id,
                )
                _save_gtm_progress(
                    db,
                    config,
                    status="completed",
                    current_step=total_steps,
                    total_steps=total_steps,
                    steps=steps,
                    logs=logs,
                    results=results,
                )
                return

            # Step 3: create all required variables
            steps[2] = _gtm_step("create_variable", "Create Data Layer Variables", "Create required data layer variables in GTM", "running")
            _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

            # path -> variable name
            variable_map: Dict[str, str] = {}
            variable_id_map: Dict[str, str] = {}
            unique_paths = sorted(
                {
                    path
                    for event_def in event_definitions
                    for path in event_def["parameters"].values()
                }
            )

            # Existing variables by name (for deterministic upsert)
            existing_variables_by_name: Dict[str, Dict[str, Any]] = {}
            vars_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/variables",
                headers=headers,
            )
            if vars_list_resp.status_code == 200:
                for item in vars_list_resp.json().get("variable", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_variables_by_name[name] = item

            created_variables = 0
            updated_variables = 0
            for path in unique_paths:
                var_name = f"AA|DLV|{project_key}|{_sanitize_dlv_path(path)}"
                if deploy_type == "server":
                    variable_payload = {
                        "name": var_name,
                        "type": "ed",
                        "parameter": [
                            {"type": "boolean", "key": "setDefaultValue", "value": "false"},
                            {"type": "template", "key": "keyPath", "value": path},
                        ],
                    }
                else:
                    variable_payload = {
                        "name": var_name,
                        "type": "v",
                        "parameter": [
                            {"type": "integer", "key": "dataLayerVersion", "value": "2"},
                            {"type": "boolean", "key": "setDefaultValue", "value": "false"},
                            {"type": "template", "key": "name", "value": path},
                        ],
                    }

                existing_var = existing_variables_by_name.get(var_name)
                if existing_var and existing_var.get("variableId"):
                    variable_id = str(existing_var.get("variableId"))
                    var_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/variables/{variable_id}",
                        headers=headers,
                        json_body=variable_payload,
                    )
                    if var_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Variable update failed for {path}: {var_resp.status_code} {var_resp.text}")
                    updated_variables += 1
                    variable_map[path] = var_name
                    variable_id_map[path] = variable_id
                    record_updated(
                        deploy_manifest,
                        "variables",
                        variable_id,
                        var_name,
                    )
                    logs.append(_gtm_log("INFO", f"Variable updated for path '{path}'"))
                    continue

                var_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/variables",
                    headers=headers,
                    json_body=variable_payload,
                )
                if var_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Variable creation failed for {path}: {var_resp.status_code} {var_resp.text}")
                new_variable_id = str(var_resp.json().get("variableId", ""))
                variable_map[path] = var_name
                variable_id_map[path] = new_variable_id
                record_created(
                    deploy_manifest,
                    "variables",
                    new_variable_id,
                    var_name,
                    datalayer_path=path,
                )
                created_variables += 1
                logs.append(_gtm_log("INFO", f"Variable created for path '{path}'"))

            logs.append(_gtm_log("SUCCESS", f"Variables synced: created {created_variables}, updated {updated_variables}"))
            steps[2] = _gtm_step(
                "create_variable",
                "Create Data Layer Variables",
                "Create required data layer variables in GTM",
                "completed",
                result={"variables_created": created_variables, "variables_updated": updated_variables},
            )
            _save_gtm_progress(db, config, status="running", current_step=3, total_steps=total_steps, steps=steps, logs=logs)

            # Step 4: create triggers for all events
            steps[3] = _gtm_step("create_trigger", "Create Triggers", "Create custom event triggers in GTM", "running")
            _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)
            trigger_map: Dict[str, str] = {}

            # Existing triggers by name (for deterministic upsert)
            existing_triggers_by_name: Dict[str, Dict[str, Any]] = {}
            trigs_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/triggers",
                headers=headers,
            )
            if trigs_list_resp.status_code == 200:
                for item in trigs_list_resp.json().get("trigger", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_triggers_by_name[name] = item

            created_triggers = 0
            updated_triggers = 0
            for event_def in event_definitions:
                event_name = str(event_def["event_name"])
                trigger_event_name = _gtm_trigger_event_name(event_name)
                trigger_name = f"AA|TRG|{project_key}|{_sanitize_key(event_name)}"
                trigger_payload = {
                    "name": trigger_name,
                    "type": "customEvent",
                    "customEventFilter": [
                        {
                            "type": "equals",
                            "parameter": [
                                {"type": "template", "key": "arg0", "value": "{{_event}}"},
                                {"type": "template", "key": "arg1", "value": trigger_event_name},
                            ],
                        }
                    ],
                }

                existing_trigger = existing_triggers_by_name.get(trigger_name)
                if existing_trigger and existing_trigger.get("triggerId"):
                    trigger_id = str(existing_trigger.get("triggerId"))
                    trig_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/triggers/{trigger_id}",
                        headers=headers,
                        json_body=trigger_payload,
                    )
                    if trig_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Trigger update failed for {event_name}: {trig_resp.status_code} {trig_resp.text}")
                    updated_triggers += 1
                    trigger_map[event_name] = trigger_id
                    record_updated(
                        deploy_manifest,
                        "triggers",
                        trigger_id,
                        trigger_name,
                        event_name=event_name,
                    )
                    logs.append(_gtm_log("INFO", f"Trigger updated for event '{event_name}'"))
                    continue

                trig_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/triggers",
                    headers=headers,
                    json_body=trigger_payload,
                )
                if trig_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Trigger creation failed for {event_name}: {trig_resp.status_code} {trig_resp.text}")
                trigger_id = str(trig_resp.json().get("triggerId", ""))
                trigger_map[event_name] = trigger_id
                record_created(
                    deploy_manifest,
                    "triggers",
                    trigger_id,
                    trigger_name,
                    event_name=event_name,
                )
                created_triggers += 1
                logs.append(_gtm_log("INFO", f"Trigger created for event '{event_name}'"))

            pageview_trigger_name = f"AA|TRG|{project_key}|all_pages"
            pageview_payload = {"name": pageview_trigger_name, "type": "pageview"}
            pv_existing = existing_triggers_by_name.get(pageview_trigger_name)
            pageview_trigger_id = ""
            if pv_existing and pv_existing.get("triggerId"):
                pageview_trigger_id = str(pv_existing.get("triggerId"))
                pv_resp = _gtm_request_with_retry(
                    client,
                    "PUT",
                    f"{base}/triggers/{pageview_trigger_id}",
                    headers=headers,
                    json_body=pageview_payload,
                )
                if pv_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"All Pages trigger update failed: {pv_resp.status_code} {pv_resp.text}"
                    )
                updated_triggers += 1
                record_updated(
                    deploy_manifest,
                    "triggers",
                    pageview_trigger_id,
                    pageview_trigger_name,
                    event_name="all_pages",
                )
                logs.append(_gtm_log("INFO", "All Pages trigger updated for Google Tag (googtag) base"))
            else:
                pv_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/triggers",
                    headers=headers,
                    json_body=pageview_payload,
                )
                if pv_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"All Pages trigger creation failed: {pv_resp.status_code} {pv_resp.text}"
                    )
                pageview_trigger_id = str(pv_resp.json().get("triggerId", "")).strip()
                if not pageview_trigger_id:
                    raise RuntimeError("All Pages trigger created but triggerId missing in GTM response")
                record_created(
                    deploy_manifest,
                    "triggers",
                    pageview_trigger_id,
                    pageview_trigger_name,
                    event_name="all_pages",
                )
                created_triggers += 1
                existing_triggers_by_name[pageview_trigger_name] = {
                    "name": pageview_trigger_name,
                    "triggerId": pageview_trigger_id,
                }
                logs.append(_gtm_log("INFO", "All Pages trigger created for Google Tag (googtag) base"))

            logs.append(_gtm_log("SUCCESS", f"Triggers synced: created {created_triggers}, updated {updated_triggers}"))
            steps[3] = _gtm_step(
                "create_trigger",
                "Create Triggers",
                "Create custom event triggers in GTM",
                "completed",
                result={"triggers_created": created_triggers, "triggers_updated": updated_triggers},
            )
            _save_gtm_progress(db, config, status="running", current_step=4, total_steps=total_steps, steps=steps, logs=logs)

            # Step 5: Google Tag (googtag) base on All Pages — same shape as Postman "Create Base Tag (Google Tag) for GA4 in Client GTM".
            steps[4] = _gtm_step(
                "create_base_googtag",
                "Create Base Google Tag",
                "Create Google Tag (googtag) for GA4 with All Pages trigger",
                "running",
            )
            _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)
            if not re.match(r"^G-[A-Za-z0-9]+$", measurement_id):
                raise RuntimeError(
                    "Measurement ID is required and must be G-XXXXX format for client GTM Google Tag base"
                )

            existing_tags_by_name: Dict[str, Dict[str, Any]] = {}
            tags_list_resp = _gtm_request_with_retry(
                client,
                "GET",
                f"{base}/tags",
                headers=headers,
            )
            if tags_list_resp.status_code == 200:
                for item in tags_list_resp.json().get("tag", []) or []:
                    name = str(item.get("name", "")).strip()
                    if name:
                        existing_tags_by_name[name] = item

            base_tag_name = f"AA|TAG|{project_key}|google_tag_ga4"
            googtag_payload: Dict[str, Any] = {
                "name": base_tag_name,
                "type": "googtag",
                "parameter": _client_googtag_base_parameters(measurement_id),
                "firingTriggerId": [pageview_trigger_id],
            }
            created_tags = 0
            updated_tags = 0
            existing_base = existing_tags_by_name.get(base_tag_name)
            if existing_base and existing_base.get("tagId"):
                base_tag_id = str(existing_base.get("tagId"))
                base_resp = _gtm_request_with_retry(
                    client,
                    "PUT",
                    f"{base}/tags/{base_tag_id}",
                    headers=headers,
                    json_body=googtag_payload,
                )
                if base_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"Google Tag base update failed: {base_resp.status_code} {base_resp.text}"
                    )
                updated_tags += 1
                record_updated(
                    deploy_manifest,
                    "tags",
                    base_tag_id,
                    base_tag_name,
                    is_base=True,
                )
                logs.append(_gtm_log("INFO", f"Google Tag (googtag) base updated: {base_tag_name}"))
            else:
                base_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/tags",
                    headers=headers,
                    json_body=googtag_payload,
                )
                if base_resp.status_code not in [200, 201]:
                    raise RuntimeError(
                        f"Google Tag base creation failed: {base_resp.status_code} {base_resp.text}"
                    )
                new_base_id = str(base_resp.json().get("tagId", "")).strip()
                if not new_base_id:
                    raise RuntimeError("Google Tag base created but tagId missing in GTM response")
                record_created(
                    deploy_manifest,
                    "tags",
                    new_base_id,
                    base_tag_name,
                    is_base=True,
                )
                created_tags += 1
                existing_tags_by_name[base_tag_name] = {"name": base_tag_name, "tagId": new_base_id}
                logs.append(_gtm_log("INFO", f"Google Tag (googtag) base created: {base_tag_name}"))

            logs.append(_gtm_log("SUCCESS", "Google Tag (googtag) base synced for GA4"))
            steps[4] = _gtm_step(
                "create_base_googtag",
                "Create Base Google Tag",
                "Create Google Tag (googtag) for GA4 with All Pages trigger",
                "completed",
                result={"base_googtag_name": base_tag_name, "all_pages_trigger_id": pageview_trigger_id},
            )
            _save_gtm_progress(db, config, status="running", current_step=5, total_steps=total_steps, steps=steps, logs=logs)

            # Step 6: create GA4 event tags (gaawe) for all events
            steps[5] = _gtm_step("create_tag", "Create GA4 Tags", "Create GA4 event tags in GTM", "running")
            _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)
            for event_def in event_definitions:
                event_name = str(event_def["event_name"])
                tag_event_name = _gtm_trigger_event_name(event_name)
                params: Dict[str, str] = event_def["parameters"]
                event_settings_list = []
                for param_name, dl_path in params.items():
                    variable_name = variable_map.get(dl_path)
                    if not variable_name:
                        continue
                    event_settings_list.append(
                        {
                            "type": "map",
                            "map": [
                                {"type": "template", "key": "parameter", "value": param_name},
                                {"type": "template", "key": "parameterValue", "value": f"{{{{{variable_name}}}}}"},
                            ],
                        }
                    )

                tag_name = f"AA|TAG|{project_key}|{_sanitize_key(event_name)}|GA4"
                if deploy_type == "server":
                    tag_payload = {
                        "name": tag_name,
                        "type": "sgtmgaaw",
                        "parameter": [
                            {"type": "boolean", "key": "redactVisitorIp", "value": "false"},
                            {"type": "template", "key": "epToIncludeDropdown", "value": "all"},
                            {"type": "template", "key": "upToIncludeDropdown", "value": "all"},
                            {"type": "template", "key": "measurementId", "value": measurement_id},
                        ],
                        "firingTriggerId": [trigger_map.get(event_name)] if trigger_map.get(event_name) else [],
                        "tagFiringOption": "oncePerEvent",
                    }
                else:
                    tag_payload = {
                        "name": tag_name,
                        "type": "gaawe",
                        "parameter": [
                            {"type": "boolean", "key": "sendEcommerceData", "value": "false"},
                            {"type": "list", "key": "eventSettingsTable", "list": event_settings_list},
                            {"type": "template", "key": "eventName", "value": tag_event_name},
                            {"type": "template", "key": "measurementIdOverride", "value": measurement_id},
                        ],
                        "firingTriggerId": [trigger_map.get(event_name)] if trigger_map.get(event_name) else [],
                        "tagFiringOption": "oncePerEvent",
                    }

                existing_tag = existing_tags_by_name.get(tag_name)
                if existing_tag and existing_tag.get("tagId"):
                    tag_id = str(existing_tag.get("tagId"))
                    tag_resp = _gtm_request_with_retry(
                        client,
                        "PUT",
                        f"{base}/tags/{tag_id}",
                        headers=headers,
                        json_body=tag_payload,
                    )
                    if tag_resp.status_code not in [200, 201]:
                        raise RuntimeError(f"Tag update failed for {event_name}: {tag_resp.status_code} {tag_resp.text}")
                    updated_tags += 1
                    record_updated(
                        deploy_manifest,
                        "tags",
                        tag_id,
                        tag_name,
                        event_name=event_name,
                    )
                    logs.append(_gtm_log("INFO", f"GA4 tag updated for event '{event_name}'"))
                    continue

                tag_resp = _gtm_request_with_retry(
                    client,
                    "POST",
                    f"{base}/tags",
                    headers=headers,
                    json_body=tag_payload,
                )
                if tag_resp.status_code not in [200, 201]:
                    raise RuntimeError(f"Tag creation failed for {event_name}: {tag_resp.status_code} {tag_resp.text}")
                new_tag_id = str(tag_resp.json().get("tagId", "")).strip()
                record_created(
                    deploy_manifest,
                    "tags",
                    new_tag_id,
                    tag_name,
                    event_name=event_name,
                )
                created_tags += 1
                logs.append(_gtm_log("INFO", f"GA4 tag created for event '{event_name}'"))

            logs.append(_gtm_log("SUCCESS", f"Tags synced: created {created_tags}, updated {updated_tags}"))
            steps[5] = _gtm_step(
                "create_tag",
                "Create GA4 Tags",
                "Create GA4 event tags in GTM",
                "completed",
                result={"tags_created": created_tags, "tags_updated": updated_tags},
            )
            _save_gtm_progress(db, config, status="running", current_step=6, total_steps=total_steps, steps=steps, logs=logs)

            # Step 7: create container version
            steps[6] = _gtm_step("create_version", "Create Version", "Create GTM container version", "running")
            _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)
            version_resp = _gtm_request_with_retry(
                client,
                "POST",
                f"{base}:create_version",
                headers=headers,
                json_body={"name": f"Auto Analytics GTM Deploy {int(time.time())}"},
            )
            if version_resp.status_code not in [200, 201]:
                raise RuntimeError(f"Version creation failed: {version_resp.status_code} {version_resp.text}")
            version_data = version_resp.json() if version_resp.headers.get("content-type", "").startswith("application/json") else {}
            if isinstance(version_data, dict) and version_data.get("compilerError") is True:
                logs.append(
                    _gtm_log(
                        "WARNING",
                        "GTM create_version set compilerError=true; continuing to publish. If publish fails, open the container in Tag Manager and fix any workspace issues.",
                    )
                )
            container_version = version_data.get("containerVersion", {}) if isinstance(version_data, dict) else {}
            if not isinstance(container_version, dict):
                container_version = {}
            new_ws = (
                str(version_data.get("newWorkspacePath") or "").strip()
                if isinstance(version_data, dict)
                else ""
            )
            if new_ws:
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM created a new default workspace after versioning: {new_ws}. Update workspace ID in config before the next deploy if needed.",
                    )
                )
            version_id = str(container_version.get("containerVersionId", "")).strip()
            if not version_id:
                version_path = str(container_version.get("path", "")).strip()
                if version_path:
                    version_id = version_path.split("/")[-1]
            if not version_id:
                raise RuntimeError("Version creation succeeded but version id not found in response")
            publish_paths = _gtm_publish_rel_candidates(
                container_version, account_id, container_id, version_id
            )
            logs.append(
                _gtm_log(
                    "INFO",
                    f"GTM publish candidate paths: {publish_paths}",
                )
            )
            logs.append(_gtm_log("SUCCESS", f"Container version created: {version_id}"))
            steps[6] = _gtm_step(
                "create_version",
                "Create Version",
                "Create GTM container version",
                "completed",
                result={"version_id": version_id, "publish_paths": publish_paths},
            )
            _save_gtm_progress(db, config, status="running", current_step=7, total_steps=total_steps, steps=steps, logs=logs)

            # Step 8: publish version (fallback paths + try without fingerprint before with)
            steps[7] = _gtm_step("publish_version", "Publish Version", "Publish GTM container version", "running")
            _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
            publish_resp = _gtm_request_publish_container_version(
                client,
                headers,
                container_version,
                account_id,
                container_id,
                version_id,
                rels=publish_paths,
            )
            if publish_resp.status_code not in [200, 201]:
                raise RuntimeError(f"Publish failed: {publish_resp.status_code} {publish_resp.text}")
            logs.append(_gtm_log("SUCCESS", f"Published container version: {version_id}"))
            steps[7] = _gtm_step(
                "publish_version",
                "Publish Version",
                "Publish GTM container version",
                "completed",
                result={"published_version_id": version_id},
            )
            _save_gtm_progress(db, config, status="running", current_step=8, total_steps=total_steps, steps=steps, logs=logs)
            finalize_deploy_workspace_after_publish(
                config,
                workspace_id_used=workspace_id,
                version_data=version_data if isinstance(version_data, dict) else {},
                deploy_manifest=deploy_manifest,
            )
            if deploy_manifest.get("post_publish_workspace_id"):
                logs.append(
                    _gtm_log(
                        "INFO",
                        f"GTM active workspace saved as {deploy_manifest['post_publish_workspace_id']}",
                    )
                )

            results = {
                "deploy_type": deploy_type,
                "deploy_type_label": deploy_type_label,
                "property_name": "GTM Container",
                "property_id": container_id,
                "extensions_count": 0,
                "data_elements_count": created_variables,
                "rules_count": created_triggers,
                "environments_count": 1,
                "head_tag_scripts": {},
                "tags_count": created_tags,
                "tags_updated": updated_tags,
                "triggers_updated": updated_triggers,
                "variables_updated": updated_variables,
                "events_covered": len(event_definitions),
                "published_version_id": version_id,
                "deploy_manifest": deploy_manifest,
            }
            logs.append(_gtm_log("SUCCESS", "GTM deploy implementation completed successfully"))
            append_gtm_heal_history(
                config,
                implementation_id,
                deploy_manifest,
                actor_email=actor_email,
                actor_user_id=actor_user_id,
            )
            _save_gtm_progress(
                db, config,
                status="completed",
                current_step=total_steps,
                total_steps=total_steps,
                steps=steps,
                logs=logs,
                results=results,
            )
            log_activity_for_actor(
                db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="GTM_DEPLOY_COMPLETE",
                description=f"Completed GTM deploy for project {project_id or config.project_id}",
                details={
                    "project_id": project_id or config.project_id,
                    "config_id": config_id,
                    "implementation_id": implementation_id,
                    "platform": "gtm",
                    "deploy_type": deploy_type,
                },
            )
            original_audit_id = (heal_context or {}).get("original_audit_id")
            if original_audit_id:
                from services.audit_workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=True,
                    implementation_id=implementation_id,
                )
    except Exception as e:
        original_audit_id = (heal_context or {}).get("original_audit_id")
        if original_audit_id:
            try:
                from services.audit_workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=False,
                    implementation_id=implementation_id,
                )
            except Exception as timing_error:
                logger.warning(
                    "Failed to record GTM Auto-Heal timing failure for audit_id=%s: %s",
                    original_audit_id,
                    timing_error,
                )
        try:
            config = db.get(AutotagConfigureDB, config_id)
            if config:
                logs.append(_gtm_log("ERROR", f"GTM deployment failed: {str(e)}"))
                _save_gtm_progress(
                    db, config,
                    status="error",
                    current_step=0,
                    total_steps=total_steps,
                    steps=steps,
                    logs=logs,
                    error=str(e),
                )
                log_activity_for_actor(
                    db,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    category="deploy",
                    action="GTM_DEPLOY_FAILED",
                    description=f"GTM deploy failed for project {project_id or config.project_id}",
                    details={
                        "project_id": project_id or config.project_id,
                        "config_id": config_id,
                        "implementation_id": implementation_id,
                        "platform": "gtm",
                        "error": str(e),
                    },
                )
        except Exception as persist_error:
            logger.error(
                "Failed to persist GTM deploy failure state for config %s: %s",
                config_id,
                persist_error,
                exc_info=True,
                extra={"implementation_id": implementation_id},
            )
            try:
                db.rollback()
            except Exception as rollback_error:
                logger.warning(
                    "GTM deploy failure rollback failed for config %s: %s",
                    config_id,
                    rollback_error,
                    exc_info=True,
                )
    finally:
        db.close()


@router.post("/gtm/trigger-implementation", response_model=Dict[str, Any])
async def trigger_gtm_implementation(
    background_tasks: BackgroundTasks,
    request: GtmTriggerImplementationRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Trigger GTM deployment process and expose progress via implementation status APIs."""
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

        implementation_id = f"gtm_impl_{request.config_id}_{int(datetime.now(timezone.utc).timestamp())}"
        config.implementation_id = implementation_id
        config.auto_tag_status = "implementing"
        config.updated_at = datetime.now(timezone.utc)
        config.implementation_results = json.dumps(
            {
                "implementation_id": implementation_id,
                "status": "running",
                "current_step": 0,
                "total_steps": 1,
                "steps": [],
                "results": {},
            }
        )
        config.implementation_logs = json.dumps(
            [_gtm_log("INFO", "GTM deploy queued and starting…")]
        )
        db.add(config)
        db.commit()

        heal_context = {
            "issue_types": list(request.issue_types or []),
            "categories": list(request.categories or []),
            "scenario_ids": list(request.scenario_ids or []),
            "deploy_all_goals": bool(request.deploy_all_goals),
            "row_keys": list(request.row_keys or []),
            "heal_rows": list(request.heal_rows or []),
            "scoped_project_data": request.scoped_project_data,
        }
        if request.original_audit_id:
            heal_context["original_audit_id"] = request.original_audit_id
            from services.audit_workflow_timing import start_auto_heal_stage

            start_auto_heal_stage(
                request.original_audit_id,
                implementation_id=implementation_id,
            )
        actor_user_id, actor_email = actor_fields(current_user)
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="GTM_DEPLOY_START",
            description=f"Started GTM deploy for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": implementation_id,
                "platform": "gtm",
                "issue_types": heal_context.get("issue_types") or [],
                "categories": heal_context.get("categories") or [],
            },
        )

        background_tasks.add_task(
            _execute_gtm_implementation_with_db_update,
            implementation_id,
            request.config_id,
            heal_context,
            actor_user_id,
            actor_email,
            request.project_id,
        )

        return {
            "implementation_id": implementation_id,
            "config_id": request.config_id,
            "project_id": request.project_id,
            "status": "started",
            "message": "GTM implementation started successfully",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering GTM implementation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error triggering GTM implementation: {str(e)}")


@router.post("/adobe/heal/send-beacon-preview", response_model=Dict[str, Any])
async def preview_adobe_send_beacon_heal(
    request: AdobeSendBeaconPreviewRequest,
    current_user: UserDB = Depends(get_current_user),
):
    """
    Preview scoped Auto-Heal rules and Send Beacon component chains without calling Adobe Reactor.

    Use this to verify Define Goals + heal selection produce the expected:
    Event → Set Variables → Send Beacon → Clear Variables chain before deploy.
    """
    try:
        heal_context = {
            "issue_types": list(request.issue_types or []),
            "categories": list(request.categories or []),
            "scenario_ids": list(request.scenario_ids or []),
            "deploy_all_goals": bool(request.deploy_all_goals),
            "row_keys": list(request.row_keys or []),
            "heal_rows": list(request.heal_rows or []),
            "scoped_project_data": request.scoped_project_data,
        }
        project_data = request.project_data if isinstance(request.project_data, dict) else {}
        heal_plan = build_adobe_deploy_plan(project_data, heal_context)
        scoped_project_data = heal_plan.get("scoped_project_data") or resolve_scoped_project_data_for_heal(
            project_data,
            heal_context,
        )
        validation_error = validate_heal_deploy_project_data(scoped_project_data, heal_context)
        deploy_xdr_config = {**scoped_project_data}
        service = AutotagService()
        rules = service.extract_rules(deploy_xdr_config)
        data_elements = service.extract_data_elements(deploy_xdr_config)
        data_elements_map = {
            str(item.get("evar_name") or "").strip(): str(item.get("name") or "").strip()
            for item in data_elements
            if str(item.get("evar_name") or "").strip() and str(item.get("name") or "").strip()
        }
        send_beacon_readiness_error = validate_rules_send_beacon_readiness(
            rules,
            global_page_beacon_exists=True,
        )
        de_dependency_error = validate_data_element_dependencies(
            rules,
            data_elements_map,
            known_data_element_names={
                str(item.get("name") or "").strip()
                for item in data_elements
                if str(item.get("name") or "").strip()
            },
        )
        mapping_error = validate_analytics_mapping_completeness(
            rules,
            data_elements_map,
            global_page_beacon_exists=True,
        )
        validation_errors = [
            error
            for error in (
                validation_error,
                send_beacon_readiness_error,
                de_dependency_error,
                mapping_error,
            )
            if error
        ]
        combined_validation_error = validation_errors[0] if validation_errors else None
        preview_extension_ids = {
            "client-data-layer": "EX_PREVIEW_CDL",
            "adobe-analytics": "EX_PREVIEW_AA",
            "common-analytics-plugins": "EX_PREVIEW_CAP",
        }
        rule_previews: List[Dict[str, Any]] = []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            component_payloads = build_rule_component_payloads(
                rule,
                "RL_PREVIEW",
                preview_extension_ids,
                data_elements_map,
                global_page_beacon_exists=True,
            )
            components = []
            send_beacon_settings: Dict[str, Any] = {}
            for payload in component_payloads:
                attrs = (payload.get("data") or {}).get("attributes") or {}
                delegate_id = str(attrs.get("delegate_descriptor_id") or "")
                settings_raw = attrs.get("settings")
                try:
                    settings = json.loads(settings_raw) if isinstance(settings_raw, str) else settings_raw
                except json.JSONDecodeError:
                    settings = {}
                if not isinstance(settings, dict):
                    settings = {}
                components.append(
                    {
                        "delegate_descriptor_id": delegate_id,
                        "name": attrs.get("name"),
                        "order": attrs.get("order"),
                        "settings": settings,
                    }
                )
                if delegate_id.endswith("::actions::send-beacon"):
                    send_beacon_settings = settings
            rule_previews.append(
                {
                    "rule_name": rule.get("name"),
                    "trigger_type": rule.get("trigger_type"),
                    "beacon_type": rule.get("beacon_type"),
                    "datalayer_event_name": rule.get("event_datalayer_name"),
                    "requires_send_beacon": rule_requires_send_beacon(
                        rule,
                        global_page_beacon_exists=True,
                    ),
                    "send_beacon_settings": send_beacon_settings or (
                        build_send_beacon_settings(rule)
                        if rule_requires_send_beacon(
                            rule,
                            global_page_beacon_exists=True,
                        )
                        else {}
                    ),
                    "components": components,
                }
            )
        ready = combined_validation_error is None
        return {
            "ready": ready,
            "validation_error": combined_validation_error,
            "send_beacon_readiness_error": send_beacon_readiness_error,
            "data_element_dependency_error": de_dependency_error,
            "analytics_mapping_error": mapping_error,
            "send_beacon_plan": summarize_heal_send_beacon_plan(
                rules,
                global_page_beacon_exists=True,
            ),
            "heal_plan": {
                "scenario_ids": heal_plan.get("scenario_ids"),
                "form_contexts": heal_plan.get("form_contexts"),
                "actions": heal_plan.get("actions"),
            },
            "rules": rule_previews,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error previewing Adobe Send Beacon heal: %s", e)
        raise HTTPException(status_code=500, detail=f"Error previewing Send Beacon heal: {str(e)}")


@router.post("/adobe/trigger-implementation", response_model=Dict[str, Any])
async def trigger_adobe_implementation(
    background_tasks: BackgroundTasks,
    request: AdobeTriggerImplementationRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Trigger scoped Adobe Launch Auto-Heal deploy on the connected property."""
    actor_user_id, actor_email = actor_fields(current_user)
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

        try:
            schema_details = json.loads(config.auto_tag_schema_details or "{}")
            project_details = json.loads(config.auto_tag_project_details or "{}")
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid configuration data: {str(e)}")

        property_id = resolve_configured_launch_property_id(schema_details)
        if not is_usable_launch_property_id(property_id):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Adobe Launch property is not configured. Select an existing Launch property "
                    "in Auto-Tag configuration, save, then retry Auto-Heal."
                ),
            )

        heal_context_preview = {
            "issue_types": list(request.issue_types or []),
            "categories": list(request.categories or []),
            "scenario_ids": list(request.scenario_ids or []),
            "deploy_all_goals": bool(request.deploy_all_goals),
            "row_keys": list(request.row_keys or []),
            "heal_rows": enrich_heal_rows_source_urls(
                list(request.heal_rows or []),
                row_keys=list(request.row_keys or []),
                heal_url=request.heal_url,
            ),
            "heal_url": request.heal_url,
        }

        complete_details = db.exec(
            select(ProjectCompleteDetailsDB).where(
                ProjectCompleteDetailsDB.project_id == request.project_id,
                ProjectCompleteDetailsDB.is_active == True,
            )
        ).first()
        project_data = (
            complete_details.project_data
            if complete_details and isinstance(complete_details.project_data, dict)
            else {}
        )
        if not project_data.get("goals"):
            project_data = project_details if isinstance(project_details, dict) else {}

        # Release the request DB connection before Adobe API calls that may take minutes.
        close_read_session(db, context="Adobe heal trigger verification")

        launch_credentials = SimpleDataProcessor.normalize_credentials(schema_details)
        access_token = await AutotagService().verify_launch_deploy_access(
            launch_credentials,
            property_id=property_id,
        )
        await AutotagService().verify_launch_heal_publish_readiness(
            access_token,
            launch_credentials,
            property_id,
        )
        if heal_selection_requires_tracking_rules(heal_context_preview):
            await AutotagService().verify_analytics_report_suites_for_heal(
                access_token,
                launch_credentials,
                property_id,
                str(schema_details.get("report_suite_dev", "")),
                str(schema_details.get("report_suite_staging", "")),
                str(schema_details.get("report_suite_prod", "")),
            )

        from env_defaults import env_adobe_heal_post_reaudit_enabled

        heal_context = {
            **heal_context_preview,
            "scoped_project_data": request.scoped_project_data,
            "auto_verify": bool(request.auto_verify) and env_adobe_heal_post_reaudit_enabled(),
            "publish_environment": normalize_launch_publish_environment(
                request.publish_environment
            ),
        }
        if request.original_audit_id:
            heal_context["original_audit_id"] = request.original_audit_id
        heal_plan = build_adobe_deploy_plan(project_data, heal_context)
        scoped_project_data = heal_plan.get("scoped_project_data") or resolve_scoped_project_data_for_heal(
            project_data, heal_context
        )
        validation_error = validate_heal_deploy_project_data(scoped_project_data, heal_context)
        from services.audit_step_tracker import (
            STEP_VALIDATION,
            log_auto_heal_step,
            resolve_audit_logger_for_original_audit,
        )

        heal_audit_logger = resolve_audit_logger_for_original_audit(
            request.original_audit_id,
            project_id=request.project_id,
        )
        if heal_audit_logger:
            if validation_error:
                heal_audit_logger.log_audit_step(
                    STEP_VALIDATION,
                    status="failure",
                    reason=validation_error,
                    payload_samples={
                        "scenario_ids": heal_context.get("scenario_ids"),
                        "issue_types": heal_context.get("issue_types"),
                    },
                )
            else:
                heal_audit_logger.log_audit_step(
                    STEP_VALIDATION,
                    status="success",
                    payload_samples={
                        "scenario_ids": heal_context.get("scenario_ids"),
                        "issue_types": heal_context.get("issue_types"),
                    },
                )
        if validation_error:
            raise HTTPException(status_code=400, detail=validation_error)

        implementation_id = f"adobe_impl_{request.config_id}_{int(datetime.now(timezone.utc).timestamp())}"

        from services.adobe_launch_deploy_lock import (
            acquire_launch_property_deploy_lock,
            launch_deploy_lock_conflict_message,
            release_launch_property_deploy_lock,
        )

        if not acquire_launch_property_deploy_lock(property_id, implementation_id):
            raise HTTPException(
                status_code=409,
                detail=launch_deploy_lock_conflict_message(property_id),
            )

        lock_held_by_trigger = True
        try:
            heal_deploy_step_count = 7

            if request.original_audit_id:
                from services.audit_workflow_timing import start_auto_heal_stage

                start_auto_heal_stage(
                    request.original_audit_id,
                    implementation_id=implementation_id,
                )

            with DatabaseSessionManager() as write_db:
                config = write_db.get(AutotagConfigureDB, request.config_id)
                if not config:
                    raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
                if config.project_id != request.project_id:
                    raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

                config.implementation_id = implementation_id
                config.auto_tag_status = "implementing"
                config.updated_at = datetime.now(timezone.utc)
                config.implementation_results = json.dumps(
                    {
                        "implementation_id": implementation_id,
                        "status": "running",
                        "current_step": 0,
                        "total_steps": heal_deploy_step_count,
                        "steps": [],
                        "results": {},
                        "implementation_finalized": False,
                    }
                )
                config.error_details = None
                register_adobe_heal_deploy_started(
                    config,
                    implementation_id,
                    heal_context,
                    actor_email=actor_email,
                    actor_user_id=actor_user_id,
                )
                write_db.add(config)

            implementation_request = ImplementationRequest(
                credentials=SimpleDataProcessor.normalize_credentials(schema_details),
                xdr_config={
                    **(project_details if isinstance(project_details, dict) else {}),
                    **scoped_project_data,
                },
                report_suite_dev=str(schema_details.get("report_suite_dev", "")),
                report_suite_staging=str(schema_details.get("report_suite_staging", "")),
                report_suite_prod=str(schema_details.get("report_suite_prod", "")),
                heal_context=heal_context,
                existing_property_id=property_id,
                healed_by_email=actor_email,
                healed_by_user_id=actor_user_id,
            )

            log_activity_fresh_session(
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="ADOBE_HEAL_START",
                description=f"Started Adobe Launch Auto-Heal for project {request.project_id}",
                details={
                    "project_id": request.project_id,
                    "config_id": request.config_id,
                    "implementation_id": implementation_id,
                    "platform": "adobe_launch",
                    "scenario_ids": heal_context.get("scenario_ids") or [],
                    "issue_types": heal_context.get("issue_types") or [],
                    "property_id": property_id,
                },
            )

            if heal_audit_logger:
                log_auto_heal_step(
                    heal_audit_logger,
                    success=True,
                    payload_samples={
                        "implementation_id": implementation_id,
                        "property_id": property_id,
                        "scenario_ids": heal_context.get("scenario_ids") or [],
                    },
                )

            background_tasks.add_task(
                execute_autotag_implementation_with_db_update,
                implementation_id,
                implementation_request,
                request.config_id,
                actor_user_id,
                actor_email,
                request.project_id,
            )
            lock_held_by_trigger = False

            return {
                "implementation_id": implementation_id,
                "config_id": request.config_id,
                "project_id": request.project_id,
                "status": "started",
                "message": "Adobe Launch Auto-Heal started successfully",
                "heal_plan": {
                    "scenario_ids": heal_plan.get("scenario_ids"),
                    "form_contexts": heal_plan.get("form_contexts"),
                    "actions": heal_plan.get("actions"),
                },
            }
        finally:
            if lock_held_by_trigger:
                release_launch_property_deploy_lock(property_id, implementation_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering Adobe implementation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error triggering Adobe implementation: {str(e)}")


@router.post("/adobe/heal/validation-log", response_model=Dict[str, Any])
async def log_adobe_heal_validation(
    request: AdobeHealValidationLogRequest,
    current_user: UserDB = Depends(get_current_user),
):
    """Record Auto Heal prerequisite validation (including blockers) in application logs."""
    try:
        from services.launch_auto_heal.core.validation_logging import log_heal_validation_result

        summary = log_heal_validation_result(
            project_id=request.project_id,
            original_audit_id=request.original_audit_id,
            audit_session_id=request.audit_session_id,
            heal_url=request.heal_url,
            scenario_ids=list(request.scenario_ids or []),
            goals_loaded=request.goals_loaded,
            goals_configured=request.goals_configured,
            goals_auto_selectable=request.goals_auto_selectable,
            checks=list(request.checks or []),
            heal_scope=request.heal_scope,
            site_blocker_ids=list(request.site_blocker_ids or []),
            launch_blocker_ids=list(request.launch_blocker_ids or []),
            actor_user_id=getattr(current_user, "id", None),
            actor_email=getattr(current_user, "email", None),
        )
        return {"status": "ok", "summary": summary}
    except Exception as e:
        logger.error("Error logging Adobe heal validation: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Error logging Adobe heal validation: {str(e)}",
        )


@router.post("/adobe/heal/runtime-proof", response_model=Dict[str, Any])
async def run_adobe_heal_runtime_proof(
    request: AdobeHealRuntimeProofRequest,
    current_user: UserDB = Depends(get_current_user),
):
    """
    Modules 4, 5, 7 — prove data layer pushes and /b/ss/ beacons after heal deploy.

    Uses Define Goals contracts + heal row scenario identity (not per-site regex).
    """
    try:
        from services.launch_auto_heal.core.runtime_proof import run_heal_runtime_proof
        from services.audit_step_tracker import log_verification_step, resolve_audit_logger_for_original_audit

        result = await run_heal_runtime_proof(
            request.project_data,
            list(request.heal_rows or []),
            library_build_skipped=bool(request.library_build_skipped),
            row_keys=list(request.row_keys or []),
            heal_url=request.heal_url,
        )
        verify_logger = resolve_audit_logger_for_original_audit(
            request.original_audit_id,
            project_id=request.project_id,
        )
        if verify_logger:
            row_results = result.get("row_results") or {}
            verified = sum(
                1
                for row in row_results.values()
                if isinstance(row, dict) and str(row.get("verification_status") or "").lower() == "verified"
            )
            failed = sum(
                1
                for row in row_results.values()
                if isinstance(row, dict) and str(row.get("verification_status") or "").lower() == "failed"
            )
            log_verification_step(
                verify_logger,
                success=not result.get("skipped") and failed == 0 and bool(row_results),
                reason=str(result.get("reason") or "") or (
                    None
                    if not result.get("skipped")
                    else f"Verification skipped: {result.get('reason')}"
                ),
                payload_samples={
                    "skipped": bool(result.get("skipped")),
                    "row_count": len(row_results),
                    "verified_count": verified,
                    "failed_count": failed,
                },
                evidence={
                    "sample_rows": list(row_results.values())[:3],
                },
            )
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error running Adobe heal runtime proof: %s", e)
        raise HTTPException(
            status_code=500,
            detail=f"Error running Adobe heal runtime proof: {str(e)}",
        )


@router.post("/adobe/heal-impact", response_model=Dict[str, Any])
async def compute_adobe_heal_impact(
    request: AdobeHealImpactRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Recalculate weighted health score on the original audit after verified heal patches."""
    del current_user
    try:
        from sqlmodel import select
        from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
        from services.launch_auto_heal.core.impact import compute_heal_impact
        from services.audit_weighted_scoring import scenarios_dicts_from_db_rows

        audit = db.get(AnalyticsPresenceAuditDB, request.original_audit_id)
        if not audit:
            raise HTTPException(
                status_code=404,
                detail=f"Audit with ID {request.original_audit_id} not found",
            )

        scenario_rows = db.exec(
            select(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.audit_id == request.original_audit_id
            )
        ).all()
        original_scenarios = scenarios_dicts_from_db_rows(list(scenario_rows))
        impact = compute_heal_impact(original_scenarios, list(request.row_results or []))
        if impact is None:
            raise HTTPException(
                status_code=422,
                detail="Original audit has no scenarios; heal impact cannot be calculated.",
            )

        return {"status": "ok", **impact}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error computing Adobe heal impact: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error computing Adobe heal impact: {str(e)}",
        )


@router.post("/adobe/heal-verification", response_model=Dict[str, Any])
async def persist_adobe_heal_verification(
    request: AdobeHealVerificationRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Persist post-heal verification results and score delta on the heal history record."""
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

        impact = None
        if request.original_audit_id:
            from services.launch_auto_heal.core.impact import apply_heal_impact_to_audit

            impact = apply_heal_impact_to_audit(
                db,
                request.original_audit_id,
                list(request.row_results or []),
            )

        verification = {
            "verified_at": datetime.now(timezone.utc).isoformat(),
            "original_audit_id": request.original_audit_id,
            "verification_audit_id": request.verification_audit_id,
            "before_health_score": (
                impact.get("before_health_score")
                if impact
                else request.before_health_score
            ),
            "after_health_score": (
                impact.get("after_health_score")
                if impact
                else request.after_health_score
            ),
            "score_delta": (
                impact.get("score_delta") if impact else request.score_delta
            ),
            "before_category_scores": (
                impact.get("before_category_scores")
                if impact
                else request.before_category_scores
            ),
            "after_category_scores": (
                impact.get("after_category_scores")
                if impact
                else request.after_category_scores
            ),
            "scenario_count": (
                impact.get("scenario_count")
                if impact
                else request.scenario_count
            ),
            "row_results": list(request.row_results or []),
        }
        update_adobe_heal_verification(config, request.implementation_id, verification)
        db.add(config)
        db.commit()

        log_activity(
            db,
            actor=current_user,
            category="deploy",
            action="ADOBE_HEAL_VERIFY",
            description=f"Stored Adobe heal verification for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "original_audit_id": request.original_audit_id,
                "score_delta": verification.get("score_delta"),
            },
        )

        return {
            "status": "saved",
            "implementation_id": request.implementation_id,
            "score_delta": verification.get("score_delta"),
            "before_health_score": verification.get("before_health_score"),
            "after_health_score": verification.get("after_health_score"),
            "before_category_scores": verification.get("before_category_scores"),
            "after_category_scores": verification.get("after_category_scores"),
            "scenario_count": verification.get("scenario_count"),
            "original_audit_updated": impact is not None,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error persisting Adobe heal verification: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error persisting Adobe heal verification: {str(e)}")


@router.post("/aep/trigger-implementation", response_model=Dict[str, Any])
async def trigger_aep_implementation(
    background_tasks: BackgroundTasks,
    request: AepTriggerImplementationRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Trigger AEP Web SDK Auto-Heal on the connected property.

    Parallel to ``/adobe/trigger-implementation`` but for the Web SDK path: it sends the heal
    scenarios with **empty report suites** + an **AEP marker** so ``execute_implementation``
    routes through the AEP heal branch. Always uses live Reactor writes via ``RealTagsClient``.
    """
    actor_user_id, actor_email = actor_fields(current_user)
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")
        try:
            schema_details = json.loads(config.auto_tag_schema_details or "{}")
            project_details = json.loads(config.auto_tag_project_details or "{}")
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid configuration data: {str(e)}")

        property_id = resolve_configured_launch_property_id(schema_details)

        schema_binding = resolve_aep_schema_binding(schema_details, config.completion_details)
        from services.aep_config import resolve_aep_dataset_id

        heal_context = {
            "issue_types": list(request.issue_types or []),
            "categories": list(request.categories or []),
            "scenario_ids": list(request.scenario_ids or []),
            "row_keys": list(request.row_keys or []),
            "heal_rows": list(request.heal_rows or []),
            "publish_environment": normalize_launch_publish_environment(request.publish_environment),
            # AEP connect options saved by the configure form (auto-fetched dropdowns).
            # publish_environment_id pins the EXACT environment the site's snippet loads
            # (properties can carry several same-stage envs); schema/dataset come from Save
            # Configuration (datatypes → field group → schema → dataset); tenant/sandbox
            # feed the correlation stamping + Platform headers.
            "publish_environment_id": str(schema_details.get("publish_environment_id") or "").strip(),
            "aep_schema_id": schema_binding["id"],
            "aep_schema_version": schema_binding["version"],
            "aep_dataset_id": resolve_aep_dataset_id(schema_details, config.completion_details),
            "aep_tenant": str(schema_details.get("aep_tenant") or "").strip(),
            "datastream_id": str(schema_details.get("datastream_id") or "").strip(),
            "aep_sandbox_name": str(
                schema_details.get("x_sandbox_name") or schema_details.get("sandbox_name") or ""
            ).strip(),
        }
        if request.original_audit_id:
            heal_context["original_audit_id"] = request.original_audit_id

        implementation_id = f"aep_impl_{request.config_id}_{int(datetime.now(timezone.utc).timestamp())}"

        with DatabaseSessionManager() as write_db:
            cfg = write_db.get(AutotagConfigureDB, request.config_id)
            if cfg:
                cfg.implementation_id = implementation_id
                cfg.auto_tag_status = "implementing"
                cfg.updated_at = datetime.now(timezone.utc)
                cfg.error_details = None
                write_db.add(cfg)

        implementation_request = ImplementationRequest(
            credentials=SimpleDataProcessor.normalize_credentials(schema_details),
            xdr_config={
                **(project_details if isinstance(project_details, dict) else {}),
                # AEP marker (a VALUE, not a key) so _is_aep_websdk_flow() selects the Web SDK path.
                "aep_websdk_heal": "aep web sdk heal",
            },
            report_suite_dev="",
            report_suite_staging="",
            report_suite_prod="",
            heal_context=heal_context,
            existing_property_id=property_id,
            healed_by_email=actor_email,
            healed_by_user_id=actor_user_id,
        )

        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="AEP_HEAL_START",
            description=f"Started AEP Web SDK Auto-Heal for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": implementation_id,
                "platform": "aep_websdk",
                "scenario_ids": heal_context.get("scenario_ids") or [],
                "issue_types": heal_context.get("issue_types") or [],
                "property_id": property_id,
            },
        )

        background_tasks.add_task(
            execute_autotag_implementation_with_db_update,
            implementation_id,
            implementation_request,
            request.config_id,
            actor_user_id,
            actor_email,
            request.project_id,
        )

        return {
            "implementation_id": implementation_id,
            "config_id": request.config_id,
            "project_id": request.project_id,
            "status": "started",
            "message": "AEP Web SDK Auto-Heal started successfully",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"AEP heal trigger failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start AEP Web SDK Auto-Heal: {str(e)}")


@router.post("/aep/heal-runtime-proof", response_model=Dict[str, Any])
async def run_aep_heal_runtime_proof(
    request: AepHealRuntimeProofRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Read-only proof that an already-deployed AEP Web SDK heal actually fires.

    Loads the stored heal (``heal_plan`` / ``heal_url`` / ``correlation_id`` from the config's
    ``completion_details``) and drives a headless browser to capture the live Edge beacons. Writes
    NOTHING to Adobe and never rolls back — invoke it after allowing publish/propagation time.
    Mirrors ``/adobe/heal/runtime-proof`` for the Web SDK path.
    """
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

        completion = config.completion_details if isinstance(config.completion_details, dict) else {}
        if completion.get("flow") != "aep_websdk_heal" or not ((completion.get("heal_plan") or {}).get("fixes")):
            raise HTTPException(
                status_code=400,
                detail="No AEP Web SDK heal found for this configuration; nothing to verify.",
            )

        from services.aep_heal_proof_service import real_audit_page_factory, run_aep_heal_proof_for_config

        # Read-only: drives a headless browser + reads beacons; no Reactor writes, no rollback.
        return await run_aep_heal_proof_for_config(completion, page_factory=real_audit_page_factory)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error running AEP heal runtime proof: %s", e)
        raise HTTPException(status_code=500, detail=f"Error running AEP heal runtime proof: {str(e)}")


@router.post("/aep/rollback", response_model=Dict[str, Any])
async def rollback_aep_implementation(
    request: AepRollbackRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Undo an AEP Web SDK Auto-Heal: delete the created rule + data element, then republish.

    Reads the heal manifest stored in the config's ``completion_details['aep_heal_manifest']``
    and runs the Web SDK rollback engine through the live ``RealTagsClient``. Mirrors
    ``/adobe/rollback`` for the Web SDK path.
    """
    actor_user_id, actor_email = actor_fields(current_user)
    try:
        config = db.get(AutotagConfigureDB, request.config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {request.config_id} not found")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Config ID and Project ID mismatch")

        completion = config.completion_details if isinstance(config.completion_details, dict) else {}
        manifest = completion.get("aep_heal_manifest")
        if not isinstance(manifest, dict) or not (manifest.get("created") or {}):
            raise HTTPException(
                status_code=400,
                detail="No AEP Web SDK heal found for this configuration; nothing to roll back.",
            )
        if manifest.get("rolled_back"):
            # Exact phrase matters: the frontend treats "already rolled back" as success
            # and clears the row instead of surfacing an error.
            raise HTTPException(
                status_code=400,
                detail="This AEP Web SDK heal was already rolled back.",
            )

        # Phase 4 — per-row scope. Partial applies only when every requested scenario maps
        # to a rule THIS deploy created (older grouped deploys fall back to a full rollback,
        # matching their all-or-nothing reality).
        requested_scenarios = {
            str(s).strip() for s in (request.scenario_ids or []) if str(s).strip()
        }
        manifest_rules = list((manifest.get("created") or {}).get("rules") or [])
        manifest_rule_sids = {
            str(r.get("scenario_id") or "").strip() for r in manifest_rules
        }
        effective_scenarios: List[str] = (
            sorted(requested_scenarios)
            if requested_scenarios and requested_scenarios <= manifest_rule_sids
            else []
        )
        if effective_scenarios:
            matching_active = [
                r for r in manifest_rules
                if str(r.get("scenario_id") or "").strip() in requested_scenarios
                and not r.get("rolled_back")
            ]
            if not matching_active:
                raise HTTPException(
                    status_code=400,
                    detail="The selected issue(s) were already rolled back.",
                )

        property_id = str(manifest.get("property_id") or "")
        heal_result_details = completion.get("heal_result") or {}
        environment = normalize_launch_publish_environment(
            heal_result_details.get("environment") or "staging"
        )
        environment_id = str(heal_result_details.get("environment_id") or "")

        from services.aep_heal_run_logger import AepHealRunLogger, LoggingTagsClient
        from services.aep_heal_setup import run_aep_heal_rollback
        from services.tags_client import get_tags_client

        rollback_run_logger = AepHealRunLogger(
            "rollback",
            property_id=property_id,
            correlation_id=str(completion.get("correlation_id") or ""),
            environment=environment,
            environment_id=environment_id,
            config_id=request.config_id,
            implementation_id=str(request.implementation_id or ""),
        )
        rollback_run_logger.log_manifest(manifest, label="manifest to roll back")
        rollback_run_logger.note(
            "scope: " + (f"scenarios {effective_scenarios}" if effective_scenarios else "WHOLE deploy")
        )

        async def _log_rollback_step(step_id, status, result_payload=None):
            rollback_run_logger.log_step(str(step_id), str(status), result_payload)

        # The client must carry the stored deploy credentials — a bare RealTagsClient
        # has no service/token and crashes on the first Reactor call.
        try:
            stored_schema = json.loads(config.auto_tag_schema_details or "{}")
        except (json.JSONDecodeError, TypeError):
            stored_schema = {}
        rollback_credentials = resolve_adobe_credentials_from_storage(stored_schema)
        rollback_service = AutotagService()
        rollback_token = await rollback_service.authenticate(rollback_credentials)
        raw_tags_client = get_tags_client(
            service=rollback_service,
            access_token=rollback_token,
            credentials=rollback_credentials,
        )

        tags_client = LoggingTagsClient(raw_tags_client, rollback_run_logger)

        try:
            result = await run_aep_heal_rollback(
                tags_client,
                manifest=manifest,
                property_id=property_id,
                environment=environment,
                environment_id=environment_id,
                scenario_ids=effective_scenarios or None,
                on_step=_log_rollback_step,
            )
        except Exception as rollback_exc:
            rollback_run_logger.log_error(f"rollback failed: {rollback_exc}")
            rollback_run_logger.finish({"error": str(rollback_exc)}, success=False)
            raise
        rollback_run_logger.finish(result, success=not (result.get("errors") or []))

        fully_rolled_back = bool(result.get("rolled_back"))
        with DatabaseSessionManager() as write_db:
            cfg = write_db.get(AutotagConfigureDB, request.config_id)
            if cfg and isinstance(cfg.completion_details, dict):
                cd = dict(cfg.completion_details)
                # Persist the MUTATED manifest (per-item rolled_back flags; manifest-level
                # flag only when nothing active remains — Phase 4).
                cd["aep_heal_manifest"] = dict(result.get("manifest") or manifest)
                cd["aep_rollback_result"] = {
                    k: v for k, v in result.items() if k != "manifest"
                }
                cfg.completion_details = cd
                if fully_rolled_back:
                    cfg.auto_tag_status = "rolled_back"
                cfg.updated_at = datetime.now(timezone.utc)
                write_db.add(cfg)

        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="AEP_ROLLBACK",
            description=f"Rolled back AEP Web SDK heal for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "platform": "aep_websdk",
                "deleted": result.get("deleted"),
                "errors": result.get("errors"),
            },
        )

        return {
            "implementation_id": request.implementation_id,
            "status": "completed",
            "aep_rollback_status": "completed",
            "deleted": result.get("deleted"),
            "errors": result.get("errors"),
            "publish_status": result.get("publish_status"),
            "partial": bool(result.get("partial")),
            "remaining_active_rules": result.get("remaining_active_rules"),
            "message": (
                "AEP Web SDK partial rollback completed (other healed issues stay active)"
                if result.get("partial")
                else "AEP Web SDK rollback completed successfully"
            ),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"AEP rollback failed: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to roll back AEP Web SDK heal: {str(e)}")


@router.post("/adobe/rollback", response_model=Dict[str, Any])
async def rollback_adobe_implementation(
    request: AdobeRollbackRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Remove Adobe Launch rules and data elements created by an Auto Heal deploy."""
    actor_user_id, actor_email = actor_fields(current_user)
    try:
        result = await execute_adobe_rollback(
            db,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            project_id=request.project_id,
            include_base=bool(request.include_base),
            rolled_back_by_email=actor_email,
            rolled_back_by_user_id=actor_user_id,
        )
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="ADOBE_ROLLBACK",
            description=f"Rolled back Adobe Launch deploy for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "platform": "adobe_launch",
            },
        )
        return result
    except AdobeRollbackDbSaveError as e:
        logger.warning("Adobe rollback DB save failed after successful Launch changes: %s", e)
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="ADOBE_ROLLBACK",
            description=f"Rolled back Adobe Launch deploy for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "platform": "adobe_launch",
                "db_save_status": "failed",
            },
        )
        return {
            **e.adobe_result,
            "db_save_status": "failed",
            "warning": str(e),
            "message": "Adobe Launch rollback completed, but saving status to the app failed.",
        }
    except AppError:
        raise
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error rolling back Adobe implementation: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Error rolling back Adobe implementation",
        ) from e


@router.post("/gtm/rollback", response_model=Dict[str, Any])
async def rollback_gtm_implementation(
    request: GtmRollbackRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Remove GTM entities created by an Auto Heal deploy and publish a new container version."""
    actor_user_id, actor_email = actor_fields(current_user)
    try:
        config = find_config_by_implementation_id(db, request.implementation_id)
        if not config:
            raise HTTPException(status_code=404, detail="Implementation not found")
        if config.id != request.config_id:
            raise HTTPException(status_code=400, detail="Config ID does not match implementation")
        if config.project_id != request.project_id:
            raise HTTPException(status_code=400, detail="Project ID does not match implementation")

        result = execute_gtm_rollback(
            db,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            project_id=request.project_id,
            event_names=list(request.event_names or []) or None,
            include_base=bool(request.include_base),
            rolled_back_by_email=actor_email,
            rolled_back_by_user_id=actor_user_id,
        )
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="GTM_ROLLBACK",
            description=f"Rolled back GTM deploy for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "platform": "gtm",
            },
        )
        return result
    except GtmRollbackDbSaveError as e:
        logger.warning("GTM rollback DB save failed after successful GTM changes: %s", e)
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="GTM_ROLLBACK",
            description=f"Rolled back GTM deploy for project {request.project_id}",
            details={
                "project_id": request.project_id,
                "config_id": request.config_id,
                "implementation_id": request.implementation_id,
                "platform": "gtm",
                "db_save_status": "failed",
            },
        )
        return {
            **e.gtm_result,
            "db_save_status": "failed",
            "status": "completed",
            "message": str(e),
            "warning": str(e),
        }
    except ValueError as e:
        raise ValidationError(str(e), client_message=str(e)) from e
    except RuntimeError as e:
        raise ExternalServiceError(str(e), client_message=str(e)) from e
    except AppError:
        raise
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error rolling back GTM implementation: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Error rolling back GTM implementation",
        ) from e

@router.post("/trigger-implementation", response_model=Dict[str, Any])
async def trigger_autotag_implementation(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    request: Dict[str, Any] = Body(..., 
        examples={
            "default": {
                "summary": "Trigger implementation request",
                "value": {
                    "config_id": 1,
                    "project_id": 1
                }
            }
        }
    )
):
    """Trigger autotag implementation for a configuration"""
    try:
        config_id = request.get("config_id")
        project_id = request.get("project_id")
        
        if not config_id:
            raise HTTPException(status_code=400, detail="Config ID is required")
        
        if not project_id:
            raise HTTPException(status_code=400, detail="Project ID is required")
        
        # Get the autotag configuration
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            raise HTTPException(status_code=404, detail=f"Configuration with ID {config_id} not found")
        
        # Parse the configuration data
        try:
            schema_details = json.loads(config.auto_tag_schema_details)
            project_details = json.loads(config.auto_tag_project_details)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"Invalid configuration data: {str(e)}")
        
        # Generate implementation ID
        implementation_id = f"impl_{config_id}_{int(datetime.now(timezone.utc).timestamp())}"
        
        # Create implementation request
        implementation_request = ImplementationRequest(
            credentials=SimpleDataProcessor.normalize_credentials(schema_details),
            xdr_config=project_details,
        )
        
        # Update config status
        config.auto_tag_status = "implementing"
        config.implementation_id = implementation_id
        config.updated_at = datetime.now(timezone.utc)
        config.implementation_results = json.dumps(
            {
                "implementation_id": implementation_id,
                "status": "running",
                "current_step": 0,
                "total_steps": 1,
                "steps": [],
                "results": {},
            }
        )
        config.error_details = None
        db.add(config)
        db.commit()
        
        actor_user_id, actor_email = actor_fields(current_user)
        log_activity_fresh_session(
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            category="deploy",
            action="ADOBE_DEPLOY_START",
            description=f"Started Adobe deploy for project {project_id}",
            details={
                "project_id": project_id,
                "config_id": config_id,
                "implementation_id": implementation_id,
                "platform": "adobe",
            },
        )

        # Start implementation in background
        background_tasks.add_task(
            execute_autotag_implementation_with_db_update,
            implementation_id,
            implementation_request,
            config_id,
            actor_user_id,
            actor_email,
            project_id,
        )
        
        logger.info(f" Autotag implementation triggered for config {config_id} with ID {implementation_id}")
        
        return {
            "implementation_id": implementation_id,
            "config_id": config_id,
            "project_id": project_id,
            "status": "started",
            "message": "Implementation started successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error triggering autotag implementation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error triggering autotag implementation: {str(e)}")

@router.get("/implementation-status/{implementation_id}", response_model=Dict[str, Any])
async def get_implementation_status(
    implementation_id: str,
    db: Session = Depends(get_db)
):
    """Get the current status of an implementation"""
    try:
        # Get the latest configuration with this implementation ID
        config = db.query(AutotagConfigureDB).filter(
            AutotagConfigureDB.implementation_id == implementation_id
        ).first()
        
        if not config:
            raise HTTPException(status_code=404, detail="Implementation not found")
            
        # Parse implementation results from JSON string
        try:
            implementation_results = json.loads(config.implementation_results) if config.implementation_results else {}
        except (json.JSONDecodeError, TypeError):
            implementation_results = {}
            
        # Ignore stale progress only when results are explicitly tagged with another run id.
        stored_impl_id = str(implementation_results.get("implementation_id") or "").strip()
        requested_impl_id = str(implementation_id).strip()
        if stored_impl_id and stored_impl_id != requested_impl_id:
            implementation_results = {
                "implementation_id": requested_impl_id,
                "status": "running",
                "current_step": 0,
                "total_steps": 1,
                "steps": [],
            }
        elif not implementation_results:
            implementation_results = {
                "implementation_id": requested_impl_id,
                "status": "running",
                "current_step": 0,
                "total_steps": 1,
                "steps": [],
            }

        # Extract status information
        current_step = implementation_results.get("current_step", 0)
        total_steps = implementation_results.get("total_steps", 0)
        steps = implementation_results.get("steps", [])
        status = implementation_results.get("status", "pending")

        # Progress from actual step states — a RUNNING step is in-flight, not done
        # (current_step counts the running step as finished, which showed 100% while
        # the last step was still working). Running steps earn half credit, and the
        # bar can never read 100 until the run itself is completed.
        from services.implementation_progress import implementation_progress_percent

        progress = implementation_progress_percent(
            steps,
            status=status,
            current_step=current_step,
            total_steps=total_steps,
        )
        
        # Format steps for frontend
        formatted_steps = []
        for step in steps:
            if step:  # Guard against None values
                formatted_step = {
                    "id": step.get("id", str(uuid.uuid4())),
                    "name": step.get("name", "Unknown Step"),
                    "description": step.get("description", ""),
                    "status": step.get("status", "pending"),
                    "started_at": step.get("started_at"),
                    "completed_at": step.get("completed_at"),
                    "result": step.get("result", {}),
                    "error": step.get("error")
                }
                formatted_steps.append(formatted_step)
        
        # Get logs from the database
        logs = []
        if config.implementation_logs:
            try:
                logs = json.loads(config.implementation_logs)
            except json.JSONDecodeError:
                logs = []
        
        error_message = implementation_results.get("error")
        if not error_message and config.error_details:
            try:
                error_payload = json.loads(config.error_details)
                if isinstance(error_payload, dict):
                    error_message = error_payload.get("details") or error_payload.get("error")
            except (json.JSONDecodeError, TypeError):
                pass
        if not error_message:
            for step in reversed(formatted_steps):
                if step.get("status") == "error" and step.get("error"):
                    error_message = step.get("error")
                    break

        # Prepare response
        response = {
            "implementation_id": implementation_id,
            "status": status,
            "progress": progress,
            "current_step": current_step,
            "total_steps": total_steps,
            "steps": formatted_steps,
            "implementation_finalized": bool(implementation_results.get("implementation_finalized")),
            "started_at": config.created_at.isoformat() if config.created_at else None,
            "completed_at": config.updated_at.isoformat() if status in ["completed", "error", "failed"] else None,
            "error": error_message,
            "results": implementation_results.get("results", {}),
            "logs": logs
        }
        
        return response
        
    except Exception as e:
        logger.error(f"Error getting implementation status: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error getting implementation status: {str(e)}"
        )

@router.get("/extension-task-status/{task_id}", response_model=Dict)
def get_extension_task_status(task_id: str):
    """Get the status of a background extension creation task"""
    progress = background_tasks_progress.get(task_id)
    if progress:
        return {
            "task_id": task_id,
            "status": progress["status"],
            "message": progress["message"],
            "progress": progress["progress"],
            "steps": progress["steps"],
            "logs": progress["logs"]
        }
    else:
        raise HTTPException(status_code=404, detail="Task not found")

# ===========================
# NEW SCRIPT EXTRACTION AND COMPLETION ENDPOINTS
# ===========================

@router.post("/extract-script-data/{autotag_id}", response_model=Dict[str, Any])
async def extract_and_store_script_data(
    autotag_id: int,
    environment_data: Dict[str, Any] = Body(..., 
        examples={
            "default": {
                "summary": "Adobe environment response",
                "value": {
                    "environments": [
                        {
                            "data": {
                                "id": "EN8e58983700f644e19bea25be6545ec55",
                                "attributes": {
                                    "name": "Development",
                                    "stage": "development"
                                },
                                "links": {
                                    "library_download": "https://assets.adobedtm.com/4fa03d1212c6/323316ae27fda/launch-48437b7e5.min.js"
                                }
                            }
                        }
                    ],
                    "data_elements_count": 100,
                    "rules_count": 50,
                    "extensions_count": 3
                }
            }
        }
    ),
    db: Session = Depends(get_db)
):
    """Extract and store script data from Adobe environment response"""
    try:
        # Get autotag configuration
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Extract environment data from the response
        environments = environment_data.get("environments", [])
        if not environments:
            raise HTTPException(status_code=400, detail="No environment data found")
        
        # Use the first environment (usually development)
        primary_env = environments[0]["data"]
        env_id = primary_env["id"]
        env_name = primary_env["attributes"]["name"]
        env_stage = primary_env["attributes"]["stage"]
        
        # Extract library URL
        library_url = ""
        if "links" in primary_env and "library_download" in primary_env["links"]:
            library_url = primary_env["links"]["library_download"]
        elif autotag.property_id:
            # Fallback: construct URL from property ID
            library_url = f"https://assets.adobedtm.com/{autotag.property_id}/build/{env_stage}/libraries/{env_id}.min.js"
        
        # Generate head tag script
        script_async = environment_data.get("script_async", True)
        async_attr = " async" if script_async else ""
        head_tag_script = f'<script src="{library_url}"{async_attr}></script>'
        
        # Update autotag with extracted data
        autotag.environment_id = env_id
        autotag.environment_name = env_name
        autotag.environment_stage = env_stage
        autotag.library_url = library_url
        autotag.head_tag_script = head_tag_script
        autotag.script_async = script_async
        autotag.script_extracted = True
        
        # Update implementation statistics if provided
        if "data_elements_count" in environment_data:
            autotag.data_elements_count = environment_data["data_elements_count"]
        if "rules_count" in environment_data:
            autotag.rules_count = environment_data["rules_count"]
        
        # Mark implementation as completed
        if autotag.status == "running":
            autotag.status = "completed"
            autotag.implementation_completed_at = datetime.now(timezone.utc)
        
        autotag.updated_at = datetime.now(timezone.utc)
        
        # Commit changes
        db.add(autotag)
        db.commit()
        db.refresh(autotag)
        
        logger.info(f" Script data extracted and stored for autotag {autotag_id}")
        
        return {
            "success": True,
            "message": "Script data extracted and stored successfully",
            "autotag_id": autotag_id,
            "environment_id": env_id,
            "library_url": library_url,
            "head_tag_script": head_tag_script,
            "data_elements_count": autotag.data_elements_count,
            "rules_count": autotag.rules_count
        }
        
    except Exception as e:
        logger.error(f"❌ Error extracting script data: {str(e)}")
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error extracting script data: {str(e)}")

@router.get("/completion-status/{autotag_id}", response_model=AutotagCompletionResponse)
async def get_autotag_completion_status(
    autotag_id: int,
    db: Session = Depends(get_db)
):
    """Get autotag completion status with script data for the completion page"""
    try:
        # Get autotag configuration
        autotag = db.get(AutotagDB, autotag_id)
        if not autotag:
            raise HTTPException(status_code=404, detail="Autotag configuration not found")
        
        # Return completion status
        return AutotagCompletionResponse(
            id=autotag.id,
            status=autotag.status,
            environment_id=autotag.environment_id,
            environment_name=autotag.environment_name,
            environment_stage=autotag.environment_stage,
            library_url=autotag.library_url,
            head_tag_script=autotag.head_tag_script,
            data_elements_count=autotag.data_elements_count,
            rules_count=autotag.rules_count,
            script_async=autotag.script_async,
            implementation_completed_at=autotag.implementation_completed_at,
            script_extracted=autotag.script_extracted
        )
        
    except Exception as e:
        logger.error(f"❌ Error getting completion status for autotag_id {autotag_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error getting completion status: {str(e)}")

@router.post("/poll-implementation-status/{implementation_id}", response_model=Dict[str, Any])
async def poll_implementation_status_with_script_extraction(
    implementation_id: str,
    db: Session = Depends(get_db)
):
    """Poll implementation status and extract script data when completed"""
    try:
        # Get implementation from autotag_configure table
        statement = select(AutotagConfigureDB).where(AutotagConfigureDB.implementation_id == implementation_id)
        result = db.exec(statement)
        config = result.first()
        
        if not config:
            raise HTTPException(status_code=404, detail="Implementation not found")
        
        # Parse implementation results
        implementation_results = {}
        if config.implementation_results:
            try:
                implementation_results = json.loads(config.implementation_results)
            except (json.JSONDecodeError, TypeError):
                implementation_results = {}
        
        status = implementation_results.get("status", config.auto_tag_status)
        
        # If completed and script not extracted yet, try to extract script data
        if status == "completed" and not config.script_data:
            try:
                # Look for environment data in implementation results
                steps = implementation_results.get("steps", [])
                environment_step = None
                
                for step in steps:
                    if step.get("id") == "create_environments" and step.get("result"):
                        environment_step = step["result"]
                        break
                
                if environment_step and "environments" in environment_step:
                    # Extract script data from environment step
                    environments = environment_step["environments"]
                    if environments:
                        env_details = {}
                        head_tag_scripts = {}
                        
                        for env in environments:
                            # Correctly access nested response data
                            env_response = env.get("response", {})
                            env_data = env_response.get("data", {})
                            
                            if not env_data:
                                logger.warning(f"⚠️ No 'data' found in environment response: {env}")
                                continue

                            env_id = env_data.get("id", "")
                            env_stage = env_data.get("attributes", {}).get("stage", "")
                            env_name = env_data.get("attributes", {}).get("name", "")
                            
                            # Extract library URL
                            library_url = ""
                            if "links" in env_data and "library_download" in env_data["links"]:
                                library_url = env_data["links"]["library_download"]
                            
                            env_details[env_stage] = {
                                "environment_id": env_id,
                                "environment_name": env_name,
                                "library_url": library_url
                            }
                            
                            # Generate head tag script
                            if library_url:
                                head_tag_scripts[env_stage] = f'<script src="{library_url}" async></script>'
                        
                        # Update config with extracted script data
                        config.environment_details = env_details
                        config.head_tag_scripts = head_tag_scripts
                        config.script_data = {
                            "environments": env_details,
                            "scripts": head_tag_scripts
                        }
                        
                        db.add(config)
                        db.commit()
                        db.refresh(config)
                        
                        logger.info(f" Script data extracted for implementation {implementation_id}")
                        
            except Exception as extract_error:
                logger.warning(f"⚠️ Could not extract script data: {str(extract_error)}")
        
        # Prepare response
        response = {
            "implementation_id": implementation_id,
            "status": status,
            "current_step": implementation_results.get("current_step", 0),
            "total_steps": implementation_results.get("total_steps", 0),
            "data_elements_count": config.data_elements_count,
            "rules_count": config.rules_count,
            "extensions_count": config.extensions_count,
            "script_extracted": bool(config.script_data),
            "environment_details": config.environment_details,
            "head_tag_scripts": config.head_tag_scripts,
            "completion_details": config.completion_details
        }
        
        # Add meta field with script_sources for frontend consumption
        if config.environment_details and config.head_tag_scripts:
            script_sources = []
            
            # First priority: Use script_sources from environment_details if available
            if isinstance(config.environment_details, dict) and "script_sources" in config.environment_details:
                dev_script_sources = config.environment_details["script_sources"].get("development", [])
                if dev_script_sources:
                    script_sources = dev_script_sources
                    logger.info(f" Using stored script_sources from environment_details: {len(script_sources)} sources")
            
            # Second priority: Extract from head_tag_scripts
            if not script_sources:
                dev_script = config.head_tag_scripts.get("development")
                if dev_script:
                    # Extract URL from script tag like '<script src="https://..." async></script>'
                    import re
                    url_match = re.search(r'src="([^"]+)"', dev_script)
                    if url_match:
                        minified_url = url_match.group(1)
                        script_sources.append({
                            "hosting_region": "Standard",
                            "minified": minified_url,
                            "license_path": minified_url.replace(".min.js", ".js"),
                            "debug": minified_url.replace(".min.js", ".js")
                        })
                        logger.info(f" Extracted script_sources from head_tag_scripts: {minified_url}")
            
            # Third priority: Check environment details for development environment
            if not script_sources and config.environment_details and "development" in config.environment_details:
                dev_env = config.environment_details["development"]
                if dev_env.get("library_url"):
                    library_url = dev_env["library_url"]
                    script_sources.append({
                        "hosting_region": "Standard",
                        "minified": library_url,
                        "license_path": library_url.replace(".min.js", ".js"),
                        "debug": library_url.replace(".min.js", ".js")
                    })
                    logger.info(f" Extracted script_sources from environment library_url: {library_url}")
            
            if script_sources:
                response["meta"] = {
                    "script_sources": script_sources
                }
                logger.info(f" Added meta.script_sources to response with {len(script_sources)} sources")
            else:
                logger.warning("⚠️ No script sources found to add to meta field")
        
        # Add steps if available
        if "steps" in implementation_results:
            response["steps"] = implementation_results["steps"]
        
        return response
        
    except Exception as e:
        logger.error(f"❌ Error polling implementation status for implementation_id {implementation_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error polling status: {str(e)}")