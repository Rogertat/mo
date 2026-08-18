#!/usr/bin/env python3
"""
Adobe Launch Autotag Implementation Service
Complete FastAPI service for automated Adobe Launch property setup
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, field_validator
from typing import AbstractSet, Awaitable, Callable, Dict, List, Optional, Any, Set, Tuple
import asyncio
import httpx
import json
from datetime import datetime, timezone
import logging
from enum import Enum
import uuid
import os
import re
from urllib.parse import quote

from sqlmodel import Session, select
from database import DatabaseSessionManager
from models import AutotagConfigureDB
from env_defaults import env_aep_sandbox_name
from middleware.decorators import instrument
from core.deploy.cancellation import ImplementationCancellationRequested
from core.platform.gtm.deploy_catalog import coerce_first_path, _normalize_datalayer_path
from core.platform.launch.trigger_types import (
    beacon_type_for_canonical_trigger,
    canonicalize_trigger_type,
)
from core.platform.launch.rule_components import (
    build_desired_rule_component_manifest,
    build_global_page_send_beacon_settings,
    build_global_page_set_variables_settings,
    build_rule_component_payloads,
    components_for_deploy_manifest,
    DELEGATE_DATALAYER_PUSH,
    DELEGATE_SET_VARIABLES,
    GLOBAL_PAGE_INFO_TITLE_DE_NAME,
    CORE_PAGE_INFO_DELEGATE,
    global_page_tracker_covers_desired,
    inspect_rule_send_beacon_structure,
    interaction_rule_requires_send_beacon,
    is_pageload_trigger as _is_pageload_trigger,
    match_rules_by_name,
    normalize_launch_send_beacon_link_type,
    resolve_global_page_event_name,
    rule_component_manifests_match,
    rule_requires_send_beacon,
    summarize_heal_send_beacon_plan,
    validate_analytics_mapping_completeness,
    validate_data_element_dependencies,
    validate_rule_components_from_payloads,
    validate_rule_components_have_send_beacon,
    validate_rules_send_beacon_readiness,
)
from core.platform.launch.copublish_session import (
    LaunchCoPublishSession,
    gather_with_concurrency_limit,
)
from core.platform.launch.revision_wait import (
    launch_revision_number_for_id,
    wait_for_launch_library_ready_revision,
)
from core.platform.launch.integrity import (
    DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    dedupe_launch_prepared_resources,
    format_analytics_discovery_error,
    launch_publish_prerequisite_stages,
    normalize_launch_publish_environment,
    validate_launch_environment_host_consistency,
    validate_launch_extension_inventory_consistency,
    validate_launch_host_health,
    validate_report_suites_required_for_analytics_heal,
)
from core.heal.launch.deploy.constants import (
    LAUNCH_LIBRARY_ADD_ORDER,
    LAUNCH_LIBRARY_BUILD_MAX_WAIT_SEC,
    LAUNCH_LIBRARY_BUILD_POLL_INTERVAL_SEC,
    LAUNCH_LIBRARY_RESOURCE_TYPES,
)
from core.heal.launch.deploy.manifest import (
    collect_deploy_run_resource_ids,
    collect_heal_publish_resource_ids,
    heal_manifest_has_publishable_changes,
    launch_data_element_config_matches,
    launch_working_copy_is_dirty,
    manifest_created_resource_ids,
    manifest_deploy_resource_ids,
    merge_launch_library_resource_ids,
    normalize_launch_settings_value,
    resolve_heal_library_publish_resource_ids,
)
from core.contract.data_layer_globals import (
    NAMESPACE_ADOBE_DATA_LAYER,
    default_namespace_for_platform,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Adobe Launch Autotag Implementation Service", 
    version="1.0.0",
    description="Automated Adobe Launch property setup with XDR configuration support"
)

# Origins are hardcoded so no .env variable is required.
# Add any new frontend host to this list.
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "https://truemeasuredev.xerago.com",
    "https://truemeasure.xerago.com",
    "https://tagkpidev-api.xerago.com",
    "https://tagkpitest-api.xerago.com",
    "https://xelera-api.xerago.com",
    "https://truemeasuretest.xerago.com",
    "https://truemeasuredemo.xerago.com",
    "http://truemeasuredemo.xerago.com",
    "https://autoanalyticskotak.xerago.com",
    "https://autoanalytics.xerago.com",
]

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    # Cache-Control and Pragma are sent by polling requests; must be allowed or preflight returns 400.
    allow_headers=["Content-Type", "Authorization", "Cache-Control", "Pragma", "X-Requested-With"],
)

# ===========================
# MODELS AND ENUMS
# ===========================

class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    ERROR = "error"


def format_implementation_error(exc: Exception) -> str:
    """Return a user-facing deploy error message (HTTPException detail when present)."""
    from core.platform.launch.reactor_client import (
        format_reactor_transport_error,
        is_reactor_timeout_error,
    )

    detail = getattr(exc, "detail", None)
    if isinstance(detail, str) and detail.strip():
        return detail.strip()
    if detail is not None and not isinstance(detail, str):
        return str(detail)
    text = str(exc).strip()
    if text:
        if text.startswith("500:"):
            return text[4:].strip() or text
        return text
    if is_reactor_timeout_error(exc):
        return format_reactor_transport_error(exc, "REQUEST", "Adobe Launch")
    return exc.__class__.__name__


DEFAULT_ADOBE_OAUTH_SCOPES = (
    "AdobeID,openid,read_organizations,additional_info.job_function,"
    "additional_info.projectedProductContext,additional_info.roles"
)

REACTOR_NO_AVAILABLE_ORGS_DETAIL = (
    "Adobe Launch access is not authorized for this technical account. "
    "In Adobe Developer Console, add the Adobe Experience Platform Launch API to the "
    "OAuth Server-to-Server credential, assign a product profile with Launch access for "
    "your IMS organization, and save Auto-Tag configuration with the same Organization ID "
    "and API scope used in Step 1."
)

REACTOR_COMPANY_ORG_MISMATCH_DETAIL = (
    "Adobe Launch Company ID does not match the configured Organization ID. "
    "Open Auto-Tag configuration, load properties for your Organization ID, "
    "re-select the Launch property, save, and retry."
)

ANALYTICS_API_ACCESS_DETAIL = (
    "Adobe Analytics API access is not configured for this Client ID. "
    "In Adobe Developer Console, open the same OAuth Server-to-Server credential used in "
    "Auto-Tag Step 1, add the Adobe Analytics API, assign a product profile with Analytics "
    "access for your IMS organization, save Auto-Tag configuration, and retry."
)

AA_ACTION_SEND_BEACON = "adobe-analytics::actions::send-beacon"
AA_ACTION_CLEAR_VARIABLES = "adobe-analytics::actions::clear-variables"
LABEL_PAGE_VIEW_RULE_USING_API = "Page View Rule Using API"
PARAM_PAGE_SIZE = "page[size]"
MSG_AUTHENTICATE_WITH_ADOBE_IMS_TO_GET_ACCESS_TOKEN = "Authenticate with Adobe IMS to get access token."
LABEL_ADOBE_ANALYTICS = "Adobe Analytics"
HOST_IMS_NA1 = "ims-na1.adobelogin.com"
MIME_APPLICATION_JSON = "application/json"
PARAM_PAGE_NUMBER = "page[number]"
MSG_LAUNCH_ENVIRONMENT_ID_IS_REQUIRED = "Launch environment id is required."
KEY_META_XDM_TYPE = "meta:xdmType"
LABEL_TITLE_NOT_UNIQUE = "Title not unique"
LABEL_MUST_BE_UNIQUE = "must be unique"
XDM_EXPERIENCE_EVENT_NS = "https://ns.adobe.com/xdm/context/experienceevent"

EXTENSION_NAME_TO_CANONICAL: Dict[str, str] = {
    "adobe-analytics": "adobe-analytics",
    LABEL_ADOBE_ANALYTICS: "adobe-analytics",
    "client-data-layer": "client-data-layer",
    "Adobe Client Data Layer": "client-data-layer",
    "Adobe Client Data Layer Extension": "client-data-layer",
    "Client Data Layer": "client-data-layer",
    "gcoe-adobe-client-data-layer": "client-data-layer",
    "common-analytics-plugins": "common-analytics-plugins",
    "Common Analytics Plugins": "common-analytics-plugins",
    "Common Analytics Plugins Extension": "common-analytics-plugins",
    "core": "core",
    "Core": "core",
}


def canonical_extension_key_from_attributes(attrs: Dict[str, Any]) -> Optional[str]:
    """Map Launch extension attributes to a stable canonical key."""
    if not isinstance(attrs, dict):
        return None
    name = str(attrs.get("name") or "").strip()
    if name in EXTENSION_NAME_TO_CANONICAL:
        return EXTENSION_NAME_TO_CANONICAL[name]
    descriptor = str(attrs.get("delegate_descriptor_id") or "").strip().lower()
    if not descriptor:
        return None
    if "client-data-layer" in descriptor and "extensionconfiguration" in descriptor:
        return "client-data-layer"
    if descriptor.startswith("adobe-analytics::extensionconfiguration"):
        return "adobe-analytics"
    if "common-analytics-plugins" in descriptor and "extensionconfiguration" in descriptor:
        return "common-analytics-plugins"
    if descriptor.startswith("core::extensionconfiguration"):
        return "core"
    return None


def merge_launch_extension(extension_ids: Dict[str, str], extension_record: Dict[str, Any]) -> None:
    """Merge one extension API row into extension_ids by display name and canonical key."""
    if not isinstance(extension_record, dict):
        return
    ext_id = str(extension_record.get("id") or "").strip()
    attrs = extension_record.get("attributes") if isinstance(extension_record.get("attributes"), dict) else {}
    name = str(attrs.get("name") or "").strip()
    if not ext_id:
        return
    if name:
        extension_ids[name] = ext_id
    canonical = canonical_extension_key_from_attributes(attrs)
    if canonical and not extension_ids.get(canonical):
        extension_ids[canonical] = ext_id


def merge_launch_extension_payload(extension_ids: Dict[str, str], payload: Any) -> None:
    """Accept a create-response wrapper or a bare list API extension row."""
    if not isinstance(payload, dict):
        return
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    merge_launch_extension(extension_ids, data)


def build_extension_ids_from_property(extensions: List[Dict[str, Any]]) -> Dict[str, str]:
    """Build canonical extension ID map from Launch property extension rows."""
    extension_ids: Dict[str, str] = {}
    for ext in extensions:
        merge_launch_extension(extension_ids, ext)
    return extension_ids


def missing_required_launch_extension_keys(
    extension_ids: Dict[str, str],
    *,
    skip_adobe_analytics: bool = False,
) -> List[str]:
    """Return canonical keys for required Launch extensions that are not installed."""
    required = ["client-data-layer", "core", "common-analytics-plugins"]
    if not skip_adobe_analytics:
        required.insert(0, "adobe-analytics")
    return [key for key in required if not extension_ids.get(key)]


# Keep tel:/wa.me/mailto out of automatic exit-link (lnk_e) so heal click rules can
# send the intended custom link (lnk_o) instead of competing with AppMeasurement.
LINK_INTERNAL_FILTERS_HEAL = "javascript:,tel:,mailto:,sms:,whatsapp,wa.me"


def merge_link_internal_filters(
    existing: str,
    required: str = LINK_INTERNAL_FILTERS_HEAL,
) -> str:
    """Union comma-separated AppMeasurement linkInternalFilters tokens."""
    parts: List[str] = []
    seen: Set[str] = set()
    for raw in f"{existing},{required}".split(","):
        token = str(raw or "").strip()
        if not token:
            continue
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        parts.append(token)
    return ",".join(parts)


def adobe_analytics_settings_need_link_internal_filters(settings: Dict[str, Any]) -> bool:
    tracker = settings.get("trackerProperties")
    if not isinstance(tracker, dict):
        return True
    current = str(tracker.get("linkInternalFilters") or "")
    return merge_link_internal_filters(current) != current


DEFAULT_ADOBE_CLIENT_DATA_LAYER_NAME = NAMESPACE_ADOBE_DATA_LAYER


def client_data_layer_settings_need_data_layer_name(
    settings: Dict[str, Any],
    data_layer_name: Optional[str],
) -> bool:
    """True when the ACDL extension is not watching the site-observed data layer global."""
    target = str(data_layer_name or "").strip()
    if not target:
        return False
    current = str(
        (settings or {}).get("dataLayerName")
        or default_namespace_for_platform("adobe_launch")
    ).strip()
    return current != target


def resolve_observed_data_layer_name(config_data: Any) -> Optional[str]:
    """Return the site-observed data layer global name from contract provenance.

    The Adobe Client Data Layer extension only sees pushes made into its configured
    ``dataLayerName``. When audit evidence shows the site pushes into a different
    global (e.g. ``window.dataLayer``), datalayer-push rule triggers never fire and
    heal Send Beacon actions are silently lost. Returns None when no namespace was
    captured or when captured namespaces conflict across metrics.
    """
    if not isinstance(config_data, dict):
        return None
    names: Set[str] = set()
    for goal in config_data.get("goals") or []:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    metadata = metric.get("metadata")
                    if not isinstance(metadata, dict):
                        continue
                    provenance = metadata.get("contract_provenance")
                    if not isinstance(provenance, dict):
                        continue
                    name = str(provenance.get("data_layer_namespace") or "").strip()
                    if name:
                        names.add(name)
    if len(names) == 1:
        return next(iter(names))
    if len(names) > 1:
        logger.warning(
            "Conflicting observed data layer namespaces in contract provenance %s; "
            "keeping the extension's configured dataLayerName.",
            sorted(names),
        )
    return None


LAUNCH_PROPERTY_NOT_FOUND_DETAIL = (
    "Adobe Launch property was not found or is not accessible with the configured credentials. "
    "Open Auto-Tag configuration, confirm Company ID and Organization ID match the property account, "
    "re-select the Launch property from the list, save, and retry."
)


def normalize_launch_property_id(property_id: Optional[str]) -> str:
    return str(property_id or "").strip()


def is_usable_launch_property_id(property_id: Optional[str]) -> bool:
    """Return True when value looks like a Reactor property id (not a placeholder)."""
    value = normalize_launch_property_id(property_id)
    if not value:
        return False
    if value.startswith("mock_property_"):
        return False
    return value.startswith("PR")


def resolve_configured_launch_property_id(schema_details: Dict[str, Any]) -> str:
    """Read the Launch property id saved in auto_tag_schema_details."""
    if not isinstance(schema_details, dict):
        return ""
    mode = str(schema_details.get("property_mode") or "").strip().lower()
    if mode == "existing":
        return normalize_launch_property_id(
            schema_details.get("selected_existing_property") or schema_details.get("property_id")
        )
    return normalize_launch_property_id(schema_details.get("property_id"))


class AdobeCredentials(BaseModel):
    client_secret: str
    api_key: str
    ims_org: str
    technical_account_id: str
    ims: str = HOST_IMS_NA1
    scopes: str = "AdobeID,openid,read_organizations,additional_info.job_function,additional_info.projectedProductContext,additional_info.roles"
    company_id: str = ""

    @field_validator(
        "client_secret",
        "api_key",
        "ims_org",
        "technical_account_id",
        "company_id",
        mode="before",
    )
    @classmethod
    def strip_credential_fields(cls, value: object) -> str:
        return str(value or "").strip()


def _first_non_empty_storage_value(data: Dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def normalize_ims_origin(ims: Optional[str]) -> str:
    """Normalize IMS host to https origin (matches configure Step 1 token endpoint)."""
    value = str(ims or "").strip() or HOST_IMS_NA1
    if value.startswith("https://"):
        return value.rstrip("/")
    if value.startswith("http://"):
        return f"https://{value[7:].rstrip('/')}"
    return f"https://{value.rstrip('/')}"


def resolve_adobe_credentials_from_storage(raw_data: Dict[str, Any]) -> AdobeCredentials:
    """Map saved auto_tag_schema_details / credential payloads to AdobeCredentials."""
    data = raw_data if isinstance(raw_data, dict) else {}
    scopes = _first_non_empty_storage_value(data, "scopes", "scope")
    ims_raw = _first_non_empty_storage_value(data, "ims") or HOST_IMS_NA1
    return AdobeCredentials(
        client_secret=_first_non_empty_storage_value(data, "client_secret", "secret"),
        api_key=_first_non_empty_storage_value(data, "client_id", "api_key"),
        ims_org=_first_non_empty_storage_value(data, "ims_org", "organization_id"),
        technical_account_id=_first_non_empty_storage_value(
            data, "technical_account_id", "account_id"
        ),
        ims=normalize_ims_origin(ims_raw).removeprefix("https://"),
        scopes=scopes or DEFAULT_ADOBE_OAUTH_SCOPES,
        company_id=_first_non_empty_storage_value(data, "company_id"),
    )


def validate_launch_reactor_credentials(credentials: AdobeCredentials) -> None:
    """Ensure Reactor API prerequisites are present before deploy."""
    missing: List[str] = []
    if not (credentials.api_key or "").strip():
        missing.append("Client ID (API key)")
    if not (credentials.client_secret or "").strip():
        missing.append("Client secret")
    if not (credentials.ims_org or "").strip():
        missing.append("Organization ID")
    if not (credentials.company_id or "").strip():
        missing.append("Company ID")
    if missing:
        raise HTTPException(
            status_code=400,
            detail=(
                "Adobe Launch configuration is incomplete: "
                + ", ".join(missing)
                + ". Open Auto-Tag configuration, complete Step 2, save, and retry."
            ),
        )


def _normalize_reactor_org_id(value: Optional[str]) -> str:
    return str(value or "").strip().lower()


def _company_row_org_id(company_row: Dict[str, Any]) -> str:
    if not isinstance(company_row, dict):
        return ""
    attrs = company_row.get("attributes") if isinstance(company_row.get("attributes"), dict) else {}
    return _normalize_reactor_org_id(attrs.get("org_id") or attrs.get("orgId"))


def _property_company_id(property_row: Dict[str, Any]) -> str:
    if not isinstance(property_row, dict):
        return ""
    relationships = (
        property_row.get("relationships")
        if isinstance(property_row.get("relationships"), dict)
        else {}
    )
    company_rel = relationships.get("company")
    if not isinstance(company_rel, dict):
        return ""
    data = company_rel.get("data")
    if isinstance(data, dict):
        return normalize_launch_property_id(data.get("id"))
    return ""


def _reactor_error_detail(prefix: str, response: httpx.Response) -> str:
    return format_reactor_api_error(prefix, response.text or "")


LAUNCH_REVISABLE_ATTRIBUTES: Dict[str, tuple[str, ...]] = {
    "rules": ("name", "enabled"),
    "data_elements": (
        "name",
        "enabled",
        "delegate_descriptor_id",
        "settings",
        "default_value",
        "clean_text",
        "force_lower_case",
        "storage_duration",
    ),
    "extensions": ("enabled", "delegate_descriptor_id", "settings"),
}


def find_launch_environment_id(
    environments_result: List[Dict[str, Any]], stage: str
) -> str:
    """Resolve a Launch environment id by its stage attribute (development, staging, production)."""
    target_stage = str(stage or "").strip().lower()
    if not target_stage:
        return ""
    for env in environments_result:
        env_data = env.get("data") if isinstance(env, dict) else {}
        if not env_data and isinstance(env, dict):
            env_data = env
        if not isinstance(env_data, dict):
            continue
        attrs = env_data.get("attributes") or {}
        env_stage = str(attrs.get("stage") or "").strip().lower()
        if env_stage == target_stage:
            env_id = str(env_data.get("id") or "").strip()
            if env_id:
                return env_id
    return ""


def launch_environment_host_id(env_payload: Dict[str, Any]) -> str:
    """Return the host id assigned to a Launch environment, when present."""
    env_data = env_payload.get("data") if isinstance(env_payload.get("data"), dict) else env_payload
    if not isinstance(env_data, dict):
        return ""
    rel = (env_data.get("relationships") or {}).get("host") or {}
    host_data = rel.get("data") if isinstance(rel.get("data"), dict) else {}
    return str(host_data.get("id") or "").strip()


def launch_environment_display_name(env_payload: Dict[str, Any]) -> str:
    env_data = env_payload.get("data") if isinstance(env_payload.get("data"), dict) else env_payload
    if not isinstance(env_data, dict):
        return "environment"
    attrs = env_data.get("attributes") or {}
    return str(attrs.get("name") or attrs.get("stage") or "environment").strip()


def find_launch_environment_payload(
    environments_result: List[Dict[str, Any]], stage: str
) -> Optional[Dict[str, Any]]:
    """Return the full environment payload for a stage (development, staging, production)."""
    env_id = find_launch_environment_id(environments_result, stage)
    if not env_id:
        return None
    for env in environments_result:
        env_data = env.get("data") if isinstance(env.get("data"), dict) else env
        if not isinstance(env_data, dict):
            continue
        if str(env_data.get("id") or "").strip() == env_id:
            return env if isinstance(env.get("data"), dict) else {"data": env_data}
    return None


def validate_launch_publish_readiness(
    environments_result: List[Dict[str, Any]],
    *,
    target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
) -> Optional[str]:
    """
    Return an error when required Launch environments cannot accept a library build.

    Used before heal deploy to fail fast instead of surfacing host errors only from Reactor builds.
    """
    target = normalize_launch_publish_environment(target_environment)
    for stage in launch_publish_prerequisite_stages(target):
        env_payload = find_launch_environment_payload(environments_result, stage)
        if not env_payload:
            return (
                f"Adobe Launch {stage} environment is missing on this property. "
                f"Add a {stage} environment in Adobe Tags before Auto Heal can publish to {target}."
            )
        if not launch_environment_host_id(env_payload):
            env_name = launch_environment_display_name(env_payload)
            return (
                f'Adobe Launch environment "{env_name}" ({stage}) has no host assigned. '
                f"Assign an Akamai-managed or SFTP host in Adobe Tags before publishing to {target}."
            )
    return None


def extract_reactor_data_resource_id(payload: Optional[Dict[str, Any]]) -> str:
    """Return the resource id from a Reactor JSON:API payload's top-level data object."""
    if not isinstance(payload, dict):
        return ""
    data = payload.get("data")
    if isinstance(data, dict):
        return str(data.get("id") or "").strip()
    return ""


def launch_library_publishing_state(payload: Optional[Dict[str, Any]]) -> str:
    """Return the Launch library publishing state from a Reactor library payload."""
    if not isinstance(payload, dict):
        return ""
    data = payload.get("data")
    if not isinstance(data, dict):
        return ""
    attrs = data.get("attributes")
    if not isinstance(attrs, dict):
        return ""
    return str(attrs.get("state") or "").strip().lower()


def launch_library_display_name(payload: Optional[Dict[str, Any]]) -> str:
    """Return the Launch library name from a Reactor library payload."""
    if not isinstance(payload, dict):
        return ""
    data = payload.get("data")
    if not isinstance(data, dict):
        return ""
    attrs = data.get("attributes")
    if not isinstance(attrs, dict):
        return ""
    return str(attrs.get("name") or "").strip()


def is_launch_library_currently_live(payload: Optional[Dict[str, Any]]) -> bool:
    """Return whether a Launch library payload is marked as currently live."""
    if not isinstance(payload, dict):
        return False
    data = payload.get("data")
    if not isinstance(data, dict):
        return False
    meta = data.get("meta")
    if not isinstance(meta, dict):
        return False
    return bool(meta.get("currently_live"))


LAUNCH_LIBRARY_UNWIND_TRANSITIONS: Dict[str, str] = {
    "approved": "reject",
    "submitted": "reject",
    "rejected": "develop",
}

LAUNCH_LIBRARY_UNWIND_MAX_ATTEMPTS = 8


def revision_attributes_for_launch_resource(
    resource_type: str,
    attributes: Dict[str, Any],
) -> Dict[str, Any]:
    """Build the attribute payload Adobe expects when revising a Launch resource."""
    allowed = LAUNCH_REVISABLE_ATTRIBUTES.get(resource_type) or ()
    revised: Dict[str, Any] = {}
    for key in allowed:
        if key in attributes:
            revised[key] = attributes[key]
    return revised


def launch_resource_origin_id(resource_data: Dict[str, Any]) -> str:
    """Return the working-copy id for a Launch resource revision chain."""
    resource_id = str(resource_data.get("id") or "").strip()
    origin_rel = (resource_data.get("relationships") or {}).get("origin") or {}
    origin_data = origin_rel.get("data") if isinstance(origin_rel.get("data"), dict) else {}
    origin_id = str(origin_data.get("id") or "").strip()
    return origin_id or resource_id


def is_launch_resource_library_ready(resource_data: Dict[str, Any]) -> bool:
    """True when a Launch resource snapshot can be added to a library."""
    attrs = resource_data.get("attributes") or {}
    if attrs.get("dirty") is True:
        return False
    try:
        return int(attrs.get("revision_number") or 0) > 0
    except (TypeError, ValueError):
        return False


def launch_resource_has_pending_publish_changes(
    resource_data: Dict[str, Any],
    *,
    existing_revisions: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """
    True when a Launch resource has unpublished changes that must be added to a library.

    Resources whose working copy is clean and already revisioned are inherited from the
    upstream publishing baseline when they are published alone. Dependent extension
    revisions must still be added when rules or data elements are published in the
    same library.

    When the working copy is clean with revision_number 0, pass existing_revisions from
    Reactor so a published revision chain is not mistaken for a brand-new resource.
    """
    attrs = resource_data.get("attributes") or {}
    if attrs.get("dirty") is True:
        return True
    try:
        revision_number = int(attrs.get("revision_number") or 0)
    except (TypeError, ValueError):
        revision_number = 0
    if revision_number > 0:
        return False
    if existing_revisions is not None:
        return not bool(select_latest_launch_revision_id(existing_revisions))
    return True


def describe_launch_resource_publish_state(
    resource_data: Dict[str, Any],
    *,
    existing_revisions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Summarize Launch resource publish readiness for structured deploy logging."""
    attrs = resource_data.get("attributes") or {}
    latest_revision_id = ""
    if existing_revisions is not None:
        latest_revision_id = select_latest_launch_revision_id(existing_revisions)
    pending_publish_changes = launch_resource_has_pending_publish_changes(
        resource_data,
        existing_revisions=existing_revisions,
    )
    return {
        "resource_id": str(resource_data.get("id") or "").strip(),
        "origin_id": launch_resource_origin_id(resource_data),
        "name": str(attrs.get("name") or "").strip(),
        "dirty": attrs.get("dirty"),
        "revision_number": attrs.get("revision_number"),
        "existing_revision_count": len(existing_revisions or []),
        "latest_revision_id": latest_revision_id,
        "pending_publish_changes": pending_publish_changes,
        "upstream_baseline": not pending_publish_changes,
        "library_ready": is_launch_resource_library_ready(resource_data),
    }


def launch_extension_revision_is_upstream_baseline(
    resource_data: Dict[str, Any],
    *,
    existing_revisions: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """
    True when an extension working copy has no unpublished changes and its latest
    revision is already inherited from the Launch publishing baseline.

    Skip adding these to a development library — Reactor rejects the build with
    "revision N is already upstream". This includes clean heads at revision_number 0
    whose latest revision snapshot is already published.
    """
    return not launch_resource_has_pending_publish_changes(
        resource_data,
        existing_revisions=existing_revisions,
    )


def launch_extension_revision_snapshot_is_upstream_baseline(
    revision_data: Dict[str, Any],
) -> bool:
    """
    True when an extension revision snapshot is explicitly marked published upstream.

    Reactor can also treat revisions as upstream after a successful environment build
    without setting published=true — use extension_revision_delivered_to_environment()
    for that case.
    """
    attrs = revision_data.get("attributes") or {}
    if attrs.get("dirty") is True:
        return False
    return attrs.get("published") is True


def launch_extension_head_is_fixed_upstream_snapshot(head_data: Dict[str, Any]) -> bool:
    """True when the extension working copy is a clean revision snapshot (revision_number > 0)."""
    attrs = head_data.get("attributes") or {}
    if attrs.get("dirty") is True:
        return False
    try:
        return int(attrs.get("revision_number") or 0) > 0
    except (TypeError, ValueError):
        return False


def launch_extension_upstream_revision_id(
    resource_data: Dict[str, Any],
    *,
    existing_revisions: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Return the latest upstream extension revision id when reuse is safe, else empty."""
    if not launch_extension_revision_is_upstream_baseline(
        resource_data,
        existing_revisions=existing_revisions,
    ):
        return ""
    if existing_revisions is not None:
        latest_revision_id = select_latest_launch_revision_id(existing_revisions)
        if latest_revision_id:
            return latest_revision_id
    attrs = resource_data.get("attributes") or {}
    try:
        revision_number = int(attrs.get("revision_number") or 0)
    except (TypeError, ValueError):
        revision_number = 0
    if revision_number > 0:
        return str(resource_data.get("id") or "").strip()
    return ""


def select_latest_launch_revision_id(revisions: List[Dict[str, Any]]) -> str:
    """Pick the newest non-dirty Launch revision id from a Reactor revisions list."""
    best_number = -1
    best_id = ""
    for item in revisions:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        if attrs.get("dirty") is True:
            continue
        revision_id = str(item.get("id") or "").strip()
        if not revision_id:
            continue
        try:
            revision_number = int(attrs.get("revision_number") or 0)
        except (TypeError, ValueError):
            revision_number = 0
        if revision_number > best_number:
            best_number = revision_number
            best_id = revision_id
    return best_id


def launch_resource_extension_id(resource_data: Dict[str, Any]) -> str:
    """Return the extension id a Launch resource depends on, when present."""
    if not isinstance(resource_data, dict):
        return ""
    rel = (resource_data.get("relationships") or {}).get("extension") or {}
    ext_data = rel.get("data") if isinstance(rel.get("data"), dict) else {}
    return str(ext_data.get("id") or "").strip()


def format_launch_library_extension_coverage_error(issues: List[str]) -> str:
    """Format a pre-build validation error for missing extension revisions."""
    if not issues:
        return "Launch library publish is missing required extension revisions."
    return (
        "Launch library publish is missing required extension revisions: "
        + "; ".join(issues)
    )


def extract_launch_build_failure_details(build_payload: Dict[str, Any]) -> List[str]:
    """Return human-readable Adobe build failure messages from a Reactor build payload."""
    data = (build_payload or {}).get("data") or {}
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    status_details = meta.get("status_details") if isinstance(meta.get("status_details"), dict) else {}
    errors = status_details.get("errors") if isinstance(status_details.get("errors"), list) else []
    details: List[str] = []
    for item in errors:
        if not isinstance(item, dict):
            continue
        detail = str(item.get("detail") or item.get("title") or "").strip()
        if detail:
            details.append(detail)
    return details


def extract_launch_build_artifact_url(build_payload: Dict[str, Any]) -> str:
    """Return the CDN URL from a Reactor build response payload."""
    data = (build_payload or {}).get("data") or {}
    meta = data.get("meta") or {}
    for key in ("direct_artifact_url", "artifact_url"):
        url = str(meta.get(key) or "").strip()
        if url:
            return url
    links = data.get("links") or {}
    return str(links.get("cdn") or "").strip()


def format_reactor_api_error(prefix: str, response_text: str) -> str:
    """Turn a Reactor JSON error body into a concise deploy message."""
    body = (response_text or "").strip()
    if not body:
        return prefix
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return f"{prefix}: {body}"
    errors = payload.get("errors")
    if not isinstance(errors, list):
        return f"{prefix}: {body}"
    details: List[str] = []
    for item in errors:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip()
        if code == "no-available-orgs":
            return REACTOR_NO_AVAILABLE_ORGS_DETAIL
        detail = str(item.get("detail") or item.get("title") or "").strip()
        if detail:
            details.append(detail)
    if details:
        return f"{prefix}: {'; '.join(details)}"
    return f"{prefix}: {body}"


class ImplementationStep(BaseModel):
    id: str
    name: str
    description: str
    status: StepStatus = StepStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

class ImplementationRequest(BaseModel):
    xdr_config: Dict[str, Any]
    credentials: AdobeCredentials
    # Add report suite fields to accept user input
    report_suite_dev: Optional[str] = None
    report_suite_staging: Optional[str] = None
    report_suite_prod: Optional[str] = None
    heal_context: Optional[Dict[str, Any]] = None
    existing_property_id: Optional[str] = None
    healed_by_email: Optional[str] = None
    healed_by_user_id: Optional[int] = None

class ImplementationProgress(BaseModel):
    implementation_id: str
    status: StepStatus
    current_step: int
    total_steps: int
    steps: List[ImplementationStep]
    started_at: datetime
    completed_at: Optional[datetime] = None
    results: Dict[str, Any] = {}

# The in-memory storage will be removed as it's the source of the multi-worker issue.
# implementations: Dict[str, ImplementationProgress] = {}

# ===========================
# AUTOTAG SERVICE CLASS
# ===========================

class AutotagService:
    def __init__(self):
        self.base_url = "https://reactor.adobe.io"
        self.ims_url = "https://ims-na1.adobelogin.com"
    
    @staticmethod
    def clean_domain(domain: str) -> str:
        """
        Clean domain string to match Adobe API requirements.
        
        Removes:
        - Protocol (http://, https://)
        - Trailing slashes
        - Paths after domain
        - Whitespace
        
        Converts to lowercase.
        
        Args:
            domain: Raw domain string (may contain protocol, slashes, paths)
            
        Returns:
            Cleaned domain string (e.g., "example.com")
            
        Examples:
            "https://example.com/" -> "example.com"
            "http://www.example.com/path" -> "www.example.com"
            "EXAMPLE.COM" -> "example.com"
        """
        if not domain:
            return domain
        
        # Remove whitespace
        clean_domain = domain.strip()
        # Remove protocol (http:// or https://)
        clean_domain = re.sub(r'^https?://', '', clean_domain)
        # Remove trailing slashes
        clean_domain = clean_domain.rstrip('/')
        # Remove any path after domain (keep only domain part)
        clean_domain = clean_domain.split('/')[0]
        # Convert to lowercase
        clean_domain = clean_domain.lower()
        
        return clean_domain
    
    def _get_config_data(self, xdr_config: Dict[str, Any]) -> Dict[str, Any]:
        """Helper method to extract config data from nested structure"""
        if not xdr_config:
            logger.warning("Empty XDR config provided")
            return {}
        
        logger.info(f"XDR config keys: {list(xdr_config.keys()) if xdr_config else 'None'}")
        
        # Check if config has a nested structure with 'details'
        if 'details' in xdr_config and xdr_config['details'] is not None:
            logger.info("Found nested structure with 'details' key")
            details_data = xdr_config['details']
            logger.info(f"Details keys: {list(details_data.keys()) if details_data else 'None'}")
            
            # If details has goals, use it
            if 'goals' in details_data and details_data['goals']:
                logger.info(f"Found {len(details_data['goals'])} goals in details")
                return details_data
            else:
                logger.info("No goals found in details, checking root level")
        
        # Check if config has goals directly at root level
        if 'goals' in xdr_config and xdr_config['goals']:
            logger.info(f"Found {len(xdr_config['goals'])} goals at root level")
            return xdr_config
        
        # If neither structure is found, return the original config
        logger.warning("No standard structure found, returning original config")
        return xdr_config
        
    def generate_property_name(self, xdr_config: Dict[str, Any]) -> str:
        """Generate property name using naming convention: 01|domain|platform"""
        if not xdr_config:
            logger.warning("Empty XDR config provided, using default values")
            return "01|unknown.com|web"
            
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found, using default values")
            return "01|unknown.com|web"
            
        domain = config_data.get("project_domain", "unknown.com")
        if domain:
            domain = domain.replace("www.", "")
        else:
            domain = "unknown.com"
            
        platform = config_data.get("project_platform", "web")
        if not platform:
            platform = "web"
            
        property_name = f"01|{domain}|{platform}"
        logger.info(f"Generated property name: {property_name}")
        return property_name
    
    def generate_data_element_name(self, dimension_name: str, evar_scope: str, counter: int) -> str:
        """Generate data element name: auto-increment|event_scope|dimension_name"""
        auto_increment = str(counter).zfill(2)
        # Clean dimension name (remove spaces)
        clean_dimension = dimension_name.replace(" ", "")
        return f"{auto_increment}|{evar_scope}|{clean_dimension}"
    
    def generate_rule_name(self, event_scope: str, trigger_type: str, event_name: str, counter: int) -> str:
        """Generate rule name: auto-increment|event_scope|event_trigger_type|static_value|event_name"""
        auto_increment = str(counter).zfill(2)
        static_value = LABEL_ADOBE_ANALYTICS
        return f"{auto_increment}|{event_scope}|{trigger_type}|{static_value}|{event_name}"
    
    def extract_data_elements(self, xdr_config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract data elements from XDR configuration for Adobe Analytics integration"""
        elements = []
        counter = 1
        
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found for data elements extraction")
            return elements
        
        logger.info(f"Config data keys: {list(config_data.keys()) if config_data else 'None'}")
        goals = config_data.get('goals', [])
        logger.info(f"Found {len(goals)} goals in config")
        
        for goal_idx, goal in enumerate(goals):
            logger.info(f"Processing goal {goal_idx + 1}: {goal.get('goal_name', 'Unnamed')}")
            kpi_categories = goal.get('kpi_categories', [])
            logger.info(f"  Found {len(kpi_categories)} KPI categories in goal {goal_idx + 1}")
            
            for category_idx, kpi_category in enumerate(kpi_categories):
                logger.info(f"  Processing KPI category {category_idx + 1}")
                kpis = kpi_category.get('kpis', [])
                logger.info(f"    Found {len(kpis)} KPIs in category {category_idx + 1}")
                
                for kpi_idx, kpi in enumerate(kpis):
                    logger.info(f"    Processing KPI {kpi_idx + 1}: {kpi.get('kpi_name', 'Unnamed')}")
                    kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "").strip()
                    dimensions = kpi.get('dimensions', [])
                    logger.info(f"      Found {len(dimensions)} dimensions in KPI {kpi_idx + 1}")
                    
                    for dimension_idx, dimension in enumerate(dimensions):
                        dimension_name = dimension.get('dimension_name')
                        logger.info(f"      Processing dimension {dimension_idx + 1}: {dimension_name}")
                        evars = dimension.get('evars', [])
                        logger.info(f"        Found {len(evars)} eVars in dimension {dimension_idx + 1}")
                        
                        for evar_idx, evar in enumerate(evars):
                            logger.info(f"        Processing eVar {evar_idx + 1}: {evar.get('evar_name', 'Unnamed')}")
                            
                            # Extract evar scope from events if available, default to Global
                            evar_scope = "Global"
                            
                            # Check if there are metrics with events to get scope
                            metrics = kpi.get('metrics', [])
                            logger.info(f"        Found {len(metrics)} metrics in KPI {kpi_idx + 1}")
                            
                            for metric in metrics:
                                events = metric.get('events', [])
                                logger.info(f"          Found {len(events)} events in metric {metric.get('metric_name', 'Unnamed')}")
                                
                                for event in events:
                                    if event.get('event_scope'):
                                        evar_scope = event.get('event_scope')
                                        logger.info(f"          Using event scope: {evar_scope}")
                                        break
                                if evar_scope != "Global":
                                    break
                            metric_scenario_ids = {
                                str((metric.get("metadata") or {}).get("scenario_id") or "").strip()
                                for metric in metrics
                                if isinstance(metric, dict)
                                and isinstance(metric.get("metadata"), dict)
                                and str((metric.get("metadata") or {}).get("scenario_id") or "").strip()
                            }
                            
                            raw_path = coerce_first_path(
                                evar.get("data_layer_path") or evar.get("datalayer_path")
                            )
                            resolved_path = _normalize_datalayer_path(
                                raw_path,
                                dimension_name=dimension_name or "",
                            )
                            data_layer_paths = [resolved_path] if resolved_path else []
                            
                            for path in data_layer_paths:
                                element_name = self.generate_data_element_name(dimension_name, evar_scope, counter)
                                
                                # Create simplified data element name for referencing (without prefix/scope)
                                simple_name = dimension_name.replace(" ", "")
                                
                                element_payload = {
                                    "name": element_name,
                                    "simple_name": simple_name,  # For eVar referencing
                                    "original_dimension_name": dimension_name,
                                    "path": path,
                                    "evar_name": evar.get('evar_name'),
                                    "kpi_name": kpi_name,
                                    "evar_scope": evar_scope,
                                    "settings": json.dumps({"path": path})
                                }
                                if len(metric_scenario_ids) == 1:
                                    element_payload["scenario_id"] = next(iter(metric_scenario_ids))
                                elements.append(element_payload)
                                counter += 1
                                logger.info(f"        Created data element: {element_name} with path: {path}")

                        # Phase 2 — props (cN): create DEs + map like eVars.
                        properties = (
                            dimension.get("properties")
                            or dimension.get("props")
                            or []
                        )
                        logger.info(
                            "        Found %s properties in dimension %s",
                            len(properties) if isinstance(properties, list) else 0,
                            dimension_idx + 1,
                        )
                        # Prefer first eVar path on the same dimension when prop path is absent.
                        sibling_evar_path = ""
                        for evar in evars if isinstance(evars, list) else []:
                            if not isinstance(evar, dict):
                                continue
                            sibling_raw = coerce_first_path(
                                evar.get("data_layer_path") or evar.get("datalayer_path")
                            )
                            sibling_evar_path = _normalize_datalayer_path(
                                sibling_raw,
                                dimension_name=dimension_name or "",
                            )
                            if sibling_evar_path:
                                break

                        for prop_idx, prop in enumerate(properties if isinstance(properties, list) else []):
                            if not isinstance(prop, dict):
                                continue
                            prop_name = str(
                                prop.get("property_name")
                                or prop.get("prop_name")
                                or prop.get("name")
                                or prop.get("adobe_analytics_name")
                                or ""
                            ).strip()
                            logger.info(
                                "        Processing prop %s: %s",
                                prop_idx + 1,
                                prop_name or "Unnamed",
                            )
                            if not prop_name:
                                continue

                            prop_scope = "Global"
                            metrics = kpi.get("metrics", [])
                            for metric in metrics if isinstance(metrics, list) else []:
                                for event in (metric.get("events") or []) if isinstance(metric, dict) else []:
                                    if isinstance(event, dict) and event.get("event_scope"):
                                        prop_scope = event.get("event_scope")
                                        break
                                if prop_scope != "Global":
                                    break

                            metric_scenario_ids = {
                                str((metric.get("metadata") or {}).get("scenario_id") or "").strip()
                                for metric in (metrics if isinstance(metrics, list) else [])
                                if isinstance(metric, dict)
                                and isinstance(metric.get("metadata"), dict)
                                and str((metric.get("metadata") or {}).get("scenario_id") or "").strip()
                            }

                            raw_path = coerce_first_path(
                                prop.get("data_layer_path")
                                or prop.get("datalayer_path")
                                or prop.get("path")
                                or prop.get("Path")
                            )
                            resolved_path = _normalize_datalayer_path(
                                raw_path,
                                dimension_name=dimension_name or "",
                            )
                            if not resolved_path and sibling_evar_path:
                                resolved_path = sibling_evar_path
                            if not resolved_path:
                                logger.warning(
                                    "        Skipping prop %s on dimension %s: missing data_layer_path",
                                    prop_name,
                                    dimension_name,
                                )
                                continue

                            element_name = self.generate_data_element_name(
                                dimension_name, prop_scope, counter
                            )
                            simple_name = (dimension_name or "").replace(" ", "")
                            element_payload = {
                                "name": element_name,
                                "simple_name": simple_name,
                                "original_dimension_name": dimension_name,
                                "path": resolved_path,
                                "prop_name": prop_name,
                                "kpi_name": kpi_name,
                                "evar_scope": prop_scope,
                                "settings": json.dumps({"path": resolved_path}),
                            }
                            if len(metric_scenario_ids) == 1:
                                element_payload["scenario_id"] = next(iter(metric_scenario_ids))
                            elements.append(element_payload)
                            counter += 1
                            logger.info(
                                "        Created prop data element: %s with path: %s",
                                element_name,
                                resolved_path,
                            )
        
        logger.info(f"Extracted {len(elements)} data elements from XDR config")
        return elements
    
    def extract_rules(self, xdr_config: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract rules from XDR configuration with improved mapping"""
        rules = []
        counter = 1
        
        config_data = self._get_config_data(xdr_config)
        if not config_data:
            logger.warning("No config data found for rules extraction")
            return rules
        
        logger.info(f"Config data keys for rules: {list(config_data.keys()) if config_data else 'None'}")
        goals = config_data.get('goals', [])
        from core.heal.launch.core.metrics_matcher import collapse_goals_for_heal_deploy

        deploy_all_goals = bool(xdr_config.get("deploy_all_goals"))
        goals = collapse_goals_for_heal_deploy(goals, deploy_all_goals=deploy_all_goals)
        logger.info(f"Found {len(goals)} goals for rules extraction (after metric collapse)")
        
        for goal_idx, goal in enumerate(goals):
            logger.info(f"Processing goal {goal_idx + 1} for rules: {goal.get('goal_name', 'Unnamed')}")
            kpi_categories = goal.get('kpi_categories', [])
            logger.info(f"  Found {len(kpi_categories)} KPI categories in goal {goal_idx + 1}")
            
            for category_idx, kpi_category in enumerate(kpi_categories):
                logger.info(f"  Processing KPI category {category_idx + 1} for rules")
                kpis = kpi_category.get('kpis', [])
                logger.info(f"    Found {len(kpis)} KPIs in category {category_idx + 1}")
                
                for kpi_idx, kpi in enumerate(kpis):
                    logger.info(f"    Processing KPI {kpi_idx + 1} for rules: {kpi.get('kpi_name', 'Unnamed')}")
                    kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "").strip()
                    metrics = kpi.get('metrics', [])
                    logger.info(f"      Found {len(metrics)} metrics in KPI {kpi_idx + 1}")
                    
                    for metric_idx, metric in enumerate(metrics):
                        metric_name = metric.get('metric_name', 'Unnamed')
                        logger.info(f"      Processing metric {metric_idx + 1}: {metric_name}")
                        events = metric.get('events', [])
                        logger.info(f"        Found {len(events)} events in metric {metric_idx + 1}")
                        
                        for event_idx, event in enumerate(events):
                            logger.info(f"        Processing event {event_idx + 1}: {event.get('event_name', 'Unnamed')}")
                            event_scope = event.get('event_scope', 'Global')
                            trigger_type = event.get('event_trigger_type')
                            canonical = canonicalize_trigger_type(trigger_type)
                            if canonical is None:
                                logger.error(
                                    "Skipping rule for metric '%s': missing or unknown "
                                    "event_trigger_type %r",
                                    metric_name,
                                    trigger_type,
                                )
                                continue

                            # Use metric_name as the event_name for display in Adobe Launch UI
                            event_name = metric_name
                            event_rule_name = event.get('event_name')

                            logger.info(
                                "          Event scope: %s, trigger type: %s, canonical: %s, event name: %s",
                                event_scope,
                                trigger_type,
                                canonical,
                                event_name,
                            )

                            rule_name = self.generate_rule_name(
                                event_scope, trigger_type, metric_name, counter
                            )

                            # Get datalayer_event_name directly from the event, without fallback
                            event_datalayer_name = event.get('datalayer_event_name')
                            if event_datalayer_name is None:
                                logger.warning(
                                    "Datalayer event name not found for metric: %s, event: %s. "
                                    "Setting eventKey to empty string.",
                                    metric_name,
                                    event.get('event_name'),
                                )
                                event_datalayer_name = ""

                            event_key = event_datalayer_name

                            if _is_pageload_trigger(trigger_type):
                                rule_type = 'page_load'
                                beacon_type = (
                                    str(event.get('beacon_type') or '').strip()
                                    or beacon_type_for_canonical_trigger(canonical)
                                )
                                link_settings = {}
                            else:
                                rule_type = 'non_page_load'
                                beacon_type = (
                                    str(event.get('beacon_type') or '').strip()
                                    or beacon_type_for_canonical_trigger(canonical)
                                )
                                launch_link_type = str(
                                    event.get('launch_link_type') or ''
                                ).strip()
                                link_settings = {
                                    "linkName": metric_name,
                                    "linkType": normalize_launch_send_beacon_link_type(
                                        launch_link_type or "o"
                                    ),
                                }

                            # Get associated dimensions and eVars/props for this metric/event
                            associated_evars = []
                            associated_props = []
                            dimensions = kpi.get('dimensions', [])
                            logger.info(f"          Found {len(dimensions)} dimensions for associated eVars")

                            for dimension in dimensions:
                                evars = dimension.get('evars', [])
                                logger.info(f"            Found {len(evars)} eVars in dimension {dimension.get('dimension_name', 'Unnamed')}")

                                for evar in evars:
                                    associated_evars.append({
                                        "name": evar.get('evar_name', 'eVar1'),
                                        "kpi_name": kpi_name,
                                        "dimension_name": dimension.get('dimension_name', ''),
                                        "data_layer_path": evar.get('data_layer_path', [])
                                    })

                                properties = (
                                    dimension.get("properties")
                                    or dimension.get("props")
                                    or []
                                )
                                sibling_evar_path = None
                                for evar in evars if isinstance(evars, list) else []:
                                    if isinstance(evar, dict) and (
                                        evar.get("data_layer_path") or evar.get("datalayer_path")
                                    ):
                                        sibling_evar_path = (
                                            evar.get("data_layer_path")
                                            or evar.get("datalayer_path")
                                        )
                                        break
                                for prop in properties if isinstance(properties, list) else []:
                                    if not isinstance(prop, dict):
                                        continue
                                    prop_name = str(
                                        prop.get("property_name")
                                        or prop.get("prop_name")
                                        or prop.get("name")
                                        or prop.get("adobe_analytics_name")
                                        or ""
                                    ).strip()
                                    if not prop_name:
                                        continue
                                    prop_path = (
                                        prop.get("data_layer_path")
                                        or prop.get("datalayer_path")
                                        or prop.get("path")
                                        or prop.get("Path")
                                        or sibling_evar_path
                                        or []
                                    )
                                    associated_props.append({
                                        "name": prop_name,
                                        "kpi_name": kpi_name,
                                        "dimension_name": dimension.get("dimension_name", ""),
                                        "data_layer_path": prop_path,
                                    })

                            metric_meta = metric.get('metadata') if isinstance(metric.get('metadata'), dict) else {}
                            rule_payload = {
                                "name": rule_name,
                                "event_scope": event_scope,
                                "trigger_type": canonical,
                                "metric_name": metric_name,
                                "kpi_name": kpi_name,
                                "event_name": event_rule_name,
                                "event_key": event_key,
                                "event_datalayer_name": event_datalayer_name,
                                "rule_type": rule_type,
                                "beacon_type": beacon_type,
                                "link_settings": link_settings,
                                "associated_evars": associated_evars,
                                "associated_props": associated_props,
                                "event_details": event.get('event_details'),
                                "metric_id": metric.get('metric_id'),
                                "event_id": event.get('event_id'),
                            }
                            scenario_id = str(metric_meta.get("scenario_id") or "").strip()
                            if scenario_id:
                                rule_payload["scenario_id"] = scenario_id
                            for trigger_field in (
                                "trigger_mode",
                                "trigger_mode_reason",
                                "trigger_mode_inputs",
                                "contract_source",
                            ):
                                if trigger_field in metric_meta:
                                    rule_payload[trigger_field] = metric_meta[trigger_field]
                            element_selector = str(metric_meta.get("element_selector") or "").strip()
                            condition_source = str(metric_meta.get("heal_condition_source") or "").strip()
                            push_source = str(metric_meta.get("heal_datalayer_push_source") or "").strip()
                            interaction_filter_key = str(
                                metric_meta.get("interaction_filter_key") or ""
                            ).strip()
                            if element_selector:
                                rule_payload["element_selector"] = element_selector
                            if condition_source:
                                rule_payload["condition_source"] = condition_source
                            if push_source:
                                rule_payload["heal_datalayer_push_source"] = push_source
                            if interaction_filter_key:
                                rule_payload["interaction_filter_key"] = interaction_filter_key
                            if metric_meta.get("heal_selector_weak"):
                                rule_payload["heal_selector_weak"] = True
                                warning = str(metric_meta.get("heal_selector_warning") or "").strip()
                                if warning:
                                    rule_payload["heal_selector_warning"] = warning
                                candidate = str(
                                    metric_meta.get("heal_selector_candidate") or ""
                                ).strip()
                                if candidate:
                                    rule_payload["heal_selector_candidate"] = candidate
                            if metric_meta.get("selector_unique") is not None:
                                rule_payload["selector_unique"] = bool(
                                    metric_meta.get("selector_unique")
                                )
                            rules.append(rule_payload)
                            counter += 1
                            logger.info(f"          Created rule: {rule_name}")
        
        logger.info(f"Extracted {len(rules)} rules from XDR config")
        return rules

    async def authenticate(self, credentials: AdobeCredentials) -> str:
        """Authenticate with Adobe IMS (token v3, same as configure Step 1)."""
        ims_origin = normalize_ims_origin(credentials.ims)
        auth_url = f"{ims_origin}/ims/token/v3"
        form_body = {
            "grant_type": "client_credentials",
            "client_id": (credentials.api_key or "").strip(),
            "client_secret": (credentials.client_secret or "").strip(),
            "scope": (credentials.scopes or "").strip(),
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                auth_url,
                data=form_body,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            if response.status_code != 200:
                raise HTTPException(
                    status_code=400,
                    detail=f"Authentication failed: {response.text}",
                )

            result = response.json()
            access_token = result.get("access_token")
            if not access_token:
                raise HTTPException(
                    status_code=400,
                    detail="Authentication failed: IMS response did not include access_token",
                )
            return access_token

    @staticmethod
    def _platform_headers(
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        accept: str = MIME_APPLICATION_JSON,
        content_type: str = MIME_APPLICATION_JSON,
    ) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {access_token}",
            "x-api-key": (credentials.api_key or "").strip(),
            "x-gw-ims-org-id": (credentials.ims_org or "").strip(),
            "x-sandbox-name": sandbox_name,
            "Accept": accept,
            "Content-Type": content_type,
        }

    async def get_aep_tenant_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
    ) -> str:
        """Retrieve tenant namespace from Schema Registry stats endpoint."""
        url = "https://platform.adobe.io/data/foundation/schemaregistry/stats"
        headers = self._platform_headers(access_token, credentials, sandbox_name)

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to retrieve tenant ID: {response.text}",
            )

        payload = response.json() if response.text else {}
        tenant_id = (
            payload.get("tenantId")
            or payload.get("tenantID")
            or payload.get("tenant")
        )
        if not tenant_id:
            raise HTTPException(
                status_code=500,
                detail=f"Tenant ID not found in response: {payload}",
            )
        return str(tenant_id)

    async def create_aep_datatype(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        title: str,
        properties: Dict[str, Any],
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/datatypes"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "meta:resourceType": "datatypes",
            "version": "1.0",
            "title": title,
            "type": "object",
            "description": "",
            "properties": properties,
            KEY_META_XDM_TYPE: "object",
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        # Idempotency: Schema Registry enforces unique titles. If it already exists, reuse it.
        body_text = response.text or ""
        if response.status_code == 400 and (LABEL_TITLE_NOT_UNIQUE in body_text or LABEL_MUST_BE_UNIQUE in body_text):
            # Error usually includes an existing datatype URL like:
            # https://ns.adobe.com/<tenant>/datatypes/<id>
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/datatypes/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Datatype title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create datatype '{title}': {body_text}",
        )

    async def create_aep_fieldgroup(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        tenant_id: str,
        datatype_refs: Dict[str, str],
        title: str,
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/fieldgroups"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        tenant_key = tenant_id.lstrip("_")

        tenant_props: Dict[str, Any] = {}
        if datatype_refs.get("form"):
            tenant_props["fillOutForm"] = {
                "type": "object",
                "title": "fillOutForm",
                "$ref": datatype_refs["form"],
            }
        if datatype_refs.get("search"):
            tenant_props["search"] = {
                "type": "object",
                "title": "search",
                "$ref": datatype_refs["search"],
            }
        if datatype_refs.get("webInteraction"):
            tenant_props["webInteraction"] = {
                "type": "object",
                "title": "webInteraction",
                "$ref": datatype_refs["webInteraction"],
            }

        payload = {
            "title": title,
            "description": title,
            "type": "object",
            "meta:intendedToExtend": [XDM_EXPERIENCE_EVENT_NS],
            "definitions": {
                "property": {
                    "properties": {
                        f"_{tenant_key}": {
                            "type": "object",
                            "properties": tenant_props,
                        }
                    }
                }
            },
            "allOf": [{"$ref": "#/definitions/property"}],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        body_text = response.text or ""
        if response.status_code == 400 and (LABEL_TITLE_NOT_UNIQUE in body_text or LABEL_MUST_BE_UNIQUE in body_text):
            # Field groups are also called "mixins" in Schema Registry and show up as:
            # https://ns.adobe.com/<tenant>/mixins/<id>
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/mixins/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Field group title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create field group: {body_text}",
        )

    async def create_aep_web_event_schema(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        title: str,
        fieldgroup_ref: str,
    ) -> Dict[str, Any]:
        url = "https://platform.adobe.io/data/foundation/schemaregistry/tenant/schemas"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "meta:resourceType": "schemas",
            "title": title,
            "type": "object",
            "description": "",
            "allOf": [
                {
                    "$ref": XDM_EXPERIENCE_EVENT_NS,
                    "type": "object",
                    KEY_META_XDM_TYPE: "object",
                },
                {
                    "$ref": "https://ns.adobe.com/experience/aep-web-sdk-experienceevent",
                    "type": "object",
                    KEY_META_XDM_TYPE: "object",
                },
                {
                    "$ref": "https://ns.adobe.com/xdm/mixins/events/formfilledout",
                    "type": "object",
                    KEY_META_XDM_TYPE: "object",
                },
                {
                    "$ref": "https://ns.adobe.com/xdm/context/experienceevent-search",
                    "type": "object",
                    KEY_META_XDM_TYPE: "object",
                },
                {
                    "$ref": fieldgroup_ref,
                    "type": "object",
                    KEY_META_XDM_TYPE: "object",
                },
            ],
            "meta:extensible": False,
            "meta:abstract": False,
            "meta:extends": [
                "https://ns.adobe.com/xdm/data/time-series",
                XDM_EXPERIENCE_EVENT_NS,
                "https://ns.adobe.com/experience/aep-web-sdk-experienceevent",
                "https://ns.adobe.com/xdm/context/experienceevent-consumer",
            ],
            KEY_META_XDM_TYPE: "object",
            "meta:class": XDM_EXPERIENCE_EVENT_NS,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in [200, 201]:
            return response.json()

        body_text = response.text or ""
        if response.status_code == 400 and (LABEL_TITLE_NOT_UNIQUE in body_text or LABEL_MUST_BE_UNIQUE in body_text):
            m = re.search(r"https://ns\.adobe\.com/[^\s\"']+/schemas/[a-zA-Z0-9]+", body_text)
            if m:
                existing_id = m.group(0)
                logger.info("Schema title already exists; reusing: %s", existing_id)
                return {"$id": existing_id, "reused": True, "title": title}

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create web event schema: {body_text}",
        )

    async def create_aep_web_event_dataset(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        name: str,
        schema_id: str,
    ) -> Dict[str, Any]:
        from core.platform.aep_websdk.cloud_setup import extract_dataset_id

        url = "https://platform.adobe.io/data/foundation/catalog/dataSet"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = {
            "name": name,
            "schemaRef": {
                "id": schema_id,
                "contentType": "application/vnd.adobe.xed-full-notext+json; version=1",
            },
            "fileDescription": {
                "persisted": True,
                "containerFormat": "parquet",
                "format": "parquet",
            },
            "enableErrorDiagnostics": True,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code not in [200, 201]:
            body_text = response.text or ""
            # Best-effort idempotency: if dataset already exists, try to extract its ID from error payload.
            if response.status_code in [400, 409] and ("already exists" in body_text.lower() or "exists" in body_text.lower()):
                # Sometimes errors include dataset id or a URL containing /dataSet/<id>
                m = re.search(r"/dataSet/([a-zA-Z0-9_-]+)", body_text)
                if m:
                    dataset_id = m.group(1)
                    logger.info("Dataset already exists; reusing id: %s", dataset_id)
                    return {"id": dataset_id, "reused": True, "name": name}
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to create web event dataset: {body_text}",
            )

        data = response.json()
        if isinstance(data, list):
            if len(data) == 1 and isinstance(data[0], str):
                # Catalog returns ["@/dataSets/<id>"] — a reference path; store the bare id.
                dataset_id = extract_dataset_id(data)
                logger.info("Dataset created; catalog returned id array: %s", dataset_id)
                return {"id": dataset_id, "name": name}
            data = {"data": data}
        dataset_id = extract_dataset_id(data)
        if dataset_id:
            if isinstance(data, dict) and not data.get("id"):
                data = {**data, "id": dataset_id}
            return data

        existing_id = await self.find_aep_web_event_dataset_id(
            access_token, credentials, sandbox_name, name, schema_id=schema_id
        )
        if existing_id:
            logger.info("Dataset already exists in catalog; reusing id: %s", existing_id)
            return {"id": existing_id, "reused": True, "name": name}

        logger.warning(
            "Dataset create succeeded but id was not parsed; response keys=%s",
            list(data.keys())[:10] if isinstance(data, dict) else type(data).__name__,
        )
        return data if isinstance(data, dict) else {"data": data}

    async def find_aep_web_event_dataset_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        name: str,
        *,
        schema_id: str = "",
    ) -> str:
        """Look up a Web Event dataset id by exact catalog name (idempotent reuse)."""
        from core.platform.aep_websdk.cloud_setup import find_dataset_id_in_catalog_body

        url = "https://platform.adobe.io/data/foundation/catalog/dataSets"
        headers = self._platform_headers(access_token, credentials, sandbox_name)
        query_variants = [
            {"property": f"name=={name}", "limit": 20, "orderBy": "-created"},
            {"limit": 100, "page": 0, "orderBy": "-created", "properties": "name,schemaRef"},
            {"limit": 100, "page": 0, "orderBy": "-created"},
        ]

        async with httpx.AsyncClient(timeout=60.0) as client:
            for params in query_variants:
                for page in range(0, 10):
                    page_params = dict(params)
                    if "page" in page_params:
                        page_params["page"] = page
                    response = await client.get(url, headers=headers, params=page_params)
                    if response.status_code not in (200, 201):
                        logger.warning(
                            "Dataset catalog lookup failed (%s) params=%s: %s",
                            response.status_code,
                            page_params,
                            response.text or "",
                        )
                        break
                    body = response.json() if response.text else {}
                    found = find_dataset_id_in_catalog_body(body, name, schema_id=schema_id)
                    if found:
                        return found
                    row_count = 0
                    if isinstance(body, dict):
                        row_count = len(
                            [
                                k
                                for k, v in body.items()
                                if isinstance(v, dict) and k not in {"_links", "type"}
                            ]
                        )
                    elif isinstance(body, list):
                        row_count = len(body)
                    if row_count < int(page_params.get("limit") or 100):
                        break
        return ""

    async def create_aep_datastream(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        name: str,
        dataset_id: str,
        schema_id: str = "",
    ) -> Dict[str, Any]:
        """Create a datastream (Edge Config) with the AEP service enabled + dataset bound.

        The "data link": POST /data/core/edge/configs with the Experience Platform
        service enabled and the Web Event dataset bound as the event dataset.
        Idempotent: on a name conflict, look up and reuse the existing datastream.
        """
        from core.platform.aep_websdk.datastream import (
            DATASTREAM_ENDPOINT,
            build_datastream_payload,
            datastream_result,
            extract_datastream_id,
            find_datastream_id_by_name,
        )

        headers = self._platform_headers(access_token, credentials, sandbox_name)
        payload = build_datastream_payload(name, dataset_id, schema_id=schema_id)

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(DATASTREAM_ENDPOINT, headers=headers, json=payload)

        if response.status_code in (200, 201):
            body = response.json() if response.text else {}
            return datastream_result(extract_datastream_id(body), name, dataset_id)

        body_text = response.text or ""
        # Idempotency: if a datastream with this name already exists, reuse it.
        if response.status_code in (400, 409) and (
            "exist" in body_text.lower() or "conflict" in body_text.lower()
        ):
            async with httpx.AsyncClient(timeout=60.0) as client:
                listing = await client.get(DATASTREAM_ENDPOINT, headers=headers)
            if listing.status_code in (200, 201):
                existing_id = find_datastream_id_by_name(
                    listing.json() if listing.text else {}, name
                )
                if existing_id:
                    logger.info("Datastream already exists; reusing id: %s", existing_id)
                    return datastream_result(existing_id, name, dataset_id, reused=True)

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create datastream '{name}': {body_text}",
        )

    async def bind_aep_datastream_dataset(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        sandbox_name: str,
        datastream_id: str,
        dataset_id: str,
        schema_id: str = "",
    ) -> Dict[str, Any]:
        """Bind the property's existing datastream to a Web Event dataset (+ schema).

        Tries the edge metadata record API first (what the Data Collection UI reads/writes),
        then falls back to legacy ``platform.adobe.io/data/core/edge/configs``. Idempotent.
        """
        from core.platform.aep_websdk.datastream import (
            DATASTREAM_ENDPOINT,
            aep_binding_already_matches,
            build_datastream_aep_binding_patch_payload,
            build_edge_metadata_list_headers,
            datastream_bind_result,
            datastream_uses_event_array_format,
            edge_datastream_record_url,
            merge_datastream_settings_for_put,
            merge_edge_record_for_put,
            normalize_catalog_dataset_id,
        )

        ds_id = str(datastream_id or "").strip()
        dset_id = normalize_catalog_dataset_id(dataset_id)
        schema = str(schema_id or "").strip()
        if not ds_id or not dset_id:
            return {"skipped": True, "reason": "missing_ids"}
        if "/" in dset_id or "@" in dset_id:
            # The verify-read echoes back whatever we write, so a reference-shaped id
            # would "bind" cleanly while leaving the Event Dataset broken in Adobe.
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Dataset id '{dset_id}' looks like a catalog reference, not a bare "
                    "dataset id; refusing to write it to the datastream."
                ),
            )

        edge_headers = build_edge_metadata_list_headers(
            access_token, (credentials.ims_org or "").strip(), sandbox_name
        )
        edge_url = edge_datastream_record_url(ds_id)

        async with httpx.AsyncClient(timeout=60.0) as client:
            edge_get = await client.get(edge_url, headers=edge_headers)

        if edge_get.status_code in (200, 201):
            edge_body = edge_get.json() if edge_get.text else {}
            if aep_binding_already_matches(edge_body, dset_id, schema):
                logger.info(
                    "Datastream %s already bound to dataset %s via edge metadata; reusing.",
                    ds_id,
                    dset_id,
                )
                return datastream_bind_result(
                    ds_id, dset_id, schema_id=schema, reused=True, via="edge_metadata"
                )

            use_event_array = datastream_uses_event_array_format(edge_body)
            edge_patch = merge_edge_record_for_put(
                edge_body,
                dset_id,
                schema_id=schema,
                use_event_array=use_event_array,
            )
            async with httpx.AsyncClient(timeout=60.0) as client:
                for method in ("PATCH", "PUT"):
                    edge_write = await client.request(
                        method, edge_url, headers=edge_headers, json=edge_patch
                    )
                    if edge_write.status_code not in (200, 201, 204):
                        continue
                    verify_get = await client.get(edge_url, headers=edge_headers)
                    if verify_get.status_code in (200, 201):
                        verify_body = verify_get.json() if verify_get.text else {}
                        if aep_binding_already_matches(verify_body, dset_id, schema):
                            logger.info(
                                "Bound datastream %s to dataset %s via edge metadata %s.",
                                ds_id,
                                dset_id,
                                method,
                            )
                            return datastream_bind_result(
                                ds_id,
                                dset_id,
                                schema_id=schema,
                                via="edge_metadata",
                            )
                    logger.warning(
                        "Edge metadata %s returned %s but verify read did not match "
                        "dataset %s / schema %s on datastream %s.",
                        method,
                        edge_write.status_code,
                        dset_id,
                        schema,
                        ds_id,
                    )
            edge_error = edge_write.text if "edge_write" in locals() else edge_get.text or ""
            logger.warning(
                "Edge metadata bind failed for datastream %s; falling back to platform API. %s",
                ds_id,
                edge_error,
            )

        platform_headers = self._platform_headers(access_token, credentials, sandbox_name)
        platform_url = f"{DATASTREAM_ENDPOINT}/{ds_id}"

        async with httpx.AsyncClient(timeout=60.0) as client:
            get_response = await client.get(platform_url, headers=platform_headers)

        current_body: Dict[str, Any] = {}
        if get_response.status_code in (200, 201):
            current_body = get_response.json() if get_response.text else {}
            if aep_binding_already_matches(current_body, dset_id, schema):
                logger.info(
                    "Datastream %s already bound to dataset %s via platform API; reusing.",
                    ds_id,
                    dset_id,
                )
                return datastream_bind_result(
                    ds_id, dset_id, schema_id=schema, reused=True, via="platform_edge_configs"
                )
        elif get_response.status_code == 404 and edge_get.status_code not in (200, 201):
            raise HTTPException(
                status_code=404,
                detail=f"Datastream '{ds_id}' was not found in sandbox '{sandbox_name}'.",
            )
        elif get_response.status_code == 404:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"Could not update datastream '{ds_id}' event dataset binding. "
                    f"Edge metadata write failed and platform lookup returned 404."
                ),
            )
        elif get_response.status_code not in (200, 201):
            raise HTTPException(
                status_code=get_response.status_code,
                detail=(
                    f"Failed to read datastream '{ds_id}' before binding: "
                    f"{get_response.text or get_response.status_code}"
                ),
            )

        use_event_array = datastream_uses_event_array_format(current_body)
        patch_payload = build_datastream_aep_binding_patch_payload(
            dset_id,
            schema_id=schema,
            use_event_array=use_event_array,
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            patch_response = await client.patch(platform_url, headers=platform_headers, json=patch_payload)

        if patch_response.status_code in (200, 201, 204):
            return datastream_bind_result(
                ds_id, dset_id, schema_id=schema, via="platform_edge_configs"
            )

        put_payload = merge_datastream_settings_for_put(
            current_body,
            dset_id,
            schema_id=schema,
            use_event_array=use_event_array,
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            put_response = await client.put(platform_url, headers=platform_headers, json=put_payload)

        if put_response.status_code in (200, 201, 204):
            return datastream_bind_result(
                ds_id, dset_id, schema_id=schema, via="platform_edge_configs"
            )

        detail_text = put_response.text or patch_response.text or edge_get.text or ""
        raise HTTPException(
            status_code=put_response.status_code or patch_response.status_code,
            detail=(
                f"Failed to bind datastream '{ds_id}' to dataset '{dset_id}': {detail_text}"
            ),
        )

    async def install_websdk_extension(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        datastream_id: str,
    ) -> Dict[str, Any]:
        """Install the Adobe Experience Platform Web SDK (alloy) extension (WBS 2.1).

        Looks up the alloy extension package, then installs it on the property with
        the datastream bound across environments. Idempotent: reuses an existing
        alloy extension on a name/already-exists conflict.
        """
        from core.platform.aep_websdk.extension import (
            EXTENSION_PACKAGES_PATH,
            WEBSDK_EXTENSION_DISPLAY_NAME,
            build_websdk_extension_payload,
            build_websdk_extension_settings,
            extract_extension_id,
            find_extension_package_id,
            find_installed_extension_id,
        )

        read_headers = self._reactor_request_headers(access_token, credentials)
        write_headers = self._reactor_request_headers(
            access_token, credentials, include_content_type=True
        )

        # 1. Resolve the alloy extension package id.
        pkg_url = f"{self.base_url}/{EXTENSION_PACKAGES_PATH}?filter[name]=EQ%20adobe-alloy"
        async with httpx.AsyncClient(timeout=60.0) as client:
            pkg_response = await client.get(pkg_url, headers=read_headers)
        if pkg_response.status_code != 200:
            raise HTTPException(
                status_code=pkg_response.status_code,
                detail=f"Failed to find Web SDK extension package: {pkg_response.text}",
            )
        package_id = find_extension_package_id(pkg_response.json() if pkg_response.text else {})
        if not package_id:
            raise HTTPException(
                status_code=404,
                detail="Adobe Experience Platform Web SDK (alloy) extension package not found.",
            )

        # 2. Install the extension on the property.
        settings = build_websdk_extension_settings(datastream_id, credentials.ims_org)
        payload = build_websdk_extension_payload(package_id, settings)
        ext_url = f"{self.base_url}/properties/{property_id}/extensions"
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(ext_url, headers=write_headers, json=payload)

        if response.status_code in (200, 201):
            extension_id = extract_extension_id(response.json() if response.text else {})
            return {
                "extension_id": extension_id,
                "property_id": property_id,
                "datastream_id": datastream_id,
                "package_id": package_id,
                "name": WEBSDK_EXTENSION_DISPLAY_NAME,
            }

        body_text = response.text or ""
        # Idempotency: if already installed, reuse the existing alloy extension.
        if response.status_code in (400, 409) and "exist" in body_text.lower():
            async with httpx.AsyncClient(timeout=60.0) as client:
                listing = await client.get(ext_url, headers=read_headers)
            if listing.status_code == 200:
                existing_id = find_installed_extension_id(listing.json() if listing.text else {})
                if existing_id:
                    logger.info("Web SDK extension already installed; reusing id: %s", existing_id)
                    return {
                        "extension_id": existing_id,
                        "property_id": property_id,
                        "datastream_id": datastream_id,
                        "package_id": package_id,
                        "name": WEBSDK_EXTENSION_DISPLAY_NAME,
                        "reused": True,
                    }

        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to install Web SDK extension: {body_text}",
        )

    async def find_websdk_extension(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> Dict[str, Any]:
        """Find the already-installed alloy extension on a property (heal attaches to it).

        Read-only — no install attempt (mirrors the idempotent reuse path of
        ``install_websdk_extension``). Returns ``{extension_id, reused}``; ``extension_id`` is
        "" when alloy is not present on the property.
        """
        from core.platform.aep_websdk.extension import find_installed_extension_id

        read_headers = self._reactor_request_headers(access_token, credentials)
        ext_url = f"{self.base_url}/properties/{property_id}/extensions"
        async with httpx.AsyncClient(timeout=60.0) as client:
            listing = await client.get(ext_url, headers=read_headers)
        if listing.status_code != 200:
            raise HTTPException(
                status_code=listing.status_code,
                detail=f"Failed to list extensions for property {property_id}: {listing.text}",
            )
        existing_id = find_installed_extension_id(listing.json() if listing.text else {})
        return {"extension_id": existing_id, "property_id": property_id, "reused": bool(existing_id)}

    async def find_xdm_schema_binding_on_property(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> Dict[str, str]:
        """Reuse schema {id, version} from an existing alloy XDM data element on the property."""
        from core.platform.aep_websdk.connect_options import parse_xdm_schema_binding_from_settings
        from core.platform.aep_websdk.rules import XDM_DATA_ELEMENT_DELEGATE

        headers = self._reactor_request_headers(access_token, credentials)
        url = f"{self.base_url}/properties/{property_id}/data_elements"
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers, params={PARAM_PAGE_SIZE: 100})
        if response.status_code != 200:
            logger.warning(
                "Could not list data elements on property %s for schema reuse: %s",
                property_id,
                response.text[:300],
            )
            return {}
        body = response.json() if response.text else {}
        rows = body.get("data") if isinstance(body, dict) else None
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            attrs = row.get("attributes") or {}
            if str(attrs.get("delegate_descriptor_id") or "") != XDM_DATA_ELEMENT_DELEGATE:
                continue
            binding = parse_xdm_schema_binding_from_settings(attrs.get("settings"))
            if binding.get("id"):
                return binding
        return {}

    async def find_xdm_data_element_by_name(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        name: str,
    ) -> Dict[str, Any]:
        """Return an existing alloy XDM-object data element on the property by exact name."""
        from core.platform.aep_websdk.rules import XDM_DATA_ELEMENT_DELEGATE

        target_name = str(name or "").strip()
        if not target_name:
            return {}
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            item = await self.find_property_resource_by_name(
                client,
                headers,
                property_id,
                "data_elements",
                target_name,
            )
        if not item:
            return {}
        attrs = item.get("attributes") or {}
        if str(attrs.get("delegate_descriptor_id") or "") != XDM_DATA_ELEMENT_DELEGATE:
            return {}
        data_element_id = str(item.get("id") or "").strip()
        if not data_element_id:
            return {}
        return {"data_element_id": data_element_id, "name": target_name}

    async def create_xdm_data_element(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        extension_id: str,
        name: str,
        xdm_path: str,
        event_type: str = "",
        correlation_id: str = "",
        tenant: str = "",
        web_interaction_type: str = "",
        web_interaction_name: str = "",
        schema_id: str = "",
        schema_version: str = "1.0",
        sandbox_name: str = "",
        xdm_value: Any = None,
    ) -> Dict[str, Any]:
        """Create an alloy XDM-object data element on a property (WBS 2.2).

        ``event_type`` (optional) stamps the XDM root ``eventType`` field so AEP classifies the
        event; omitted by the from-scratch setup path, supplied by the heal recipes.
        ``web_interaction_type``/``web_interaction_name`` (optional) stamp the standard
        ``web.webInteraction.type``/``name`` fields so non-click interactions (e.g. hover) stay
        distinct from clicks in reporting. ``correlation_id``/``tenant`` (optional) stamp
        ``_{tenant}.healCorrelationId`` for the heal runtime proof (default ``""`` adds nothing —
        wire body unchanged).
        """
        from core.platform.aep_websdk.rules import build_xdm_data_element_payload, extract_data_element_id

        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        url = f"{self.base_url}/properties/{property_id}/data_elements"
        payload = build_xdm_data_element_payload(
            name, extension_id, xdm_path, event_type, correlation_id, tenant,
            web_interaction_type, web_interaction_name,
            schema_id=schema_id, schema_version=schema_version, sandbox_name=sandbox_name,
            xdm_value=xdm_value,
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in (200, 201):
            data_element_id = extract_data_element_id(response.json() if response.text else {})
            return {"data_element_id": data_element_id, "name": name, "xdm_path": xdm_path, "event_type": event_type}
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create XDM data element '{name}': {response.text}",
        )

    async def create_custom_code_data_element(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        name: str,
        source: str,
    ) -> Dict[str, Any]:
        """Create a CORE custom-code data element (resolves the core extension itself).

        First used by the click-name resolver (2026-07-12): %this.@cleanText% resolves empty
        for image-wrapped controls, so click recipes name the control via this data element.
        """
        from core.platform.aep_websdk.rules import (
            build_custom_code_data_element_payload,
            extract_data_element_id,
        )

        core_extension = await self.get_core_extension(access_token, credentials, property_id)
        core_extension_id = str((core_extension or {}).get("id") or "")
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        url = f"{self.base_url}/properties/{property_id}/data_elements"
        payload = build_custom_code_data_element_payload(name, core_extension_id, source)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code in (200, 201):
            data_element_id = extract_data_element_id(response.json() if response.text else {})
            return {"data_element_id": data_element_id, "name": name}
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create custom-code data element '{name}': {response.text}",
        )

    async def update_custom_code_data_element(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        data_element_id: str,
        source: str,
        *,
        name: str = "",
    ) -> Dict[str, Any]:
        """PATCH an existing Core custom-code data element's ``settings.source``.

        Used to refresh the shared click-name resolver so every linkClicks heal gets
        ``Button | section`` metadata without recreating the data element.
        """
        de_id = str(data_element_id or "").strip()
        if not de_id:
            raise HTTPException(status_code=400, detail="data_element_id is required")
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        url = f"{self.base_url}/data_elements/{de_id}"
        patch_payload = {
            "data": {
                "id": de_id,
                "type": "data_elements",
                "attributes": {
                    "settings": json.dumps({"source": source}),
                },
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.patch(url, headers=headers, json=patch_payload)
        if response.status_code in (200, 201):
            return {
                "data_element_id": de_id,
                "name": name,
                "updated": True,
            }
        raise HTTPException(
            status_code=response.status_code,
            detail=(
                f"Failed to update custom-code data element "
                f"'{name or de_id}': {response.text}"
            ),
        )

    async def create_websdk_rule(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        extension_id: str,
        name: str,
        data_element_refs: Optional[List[str]] = None,
        trigger: str = "click",
        element_selector: str = "",
        condition_source: str = "",
    ) -> Dict[str, Any]:
        """Create a Web SDK rule: a trigger (event) + an alloy send-event action (WBS 2.2 / B1).

        The rule fires on ``trigger`` ("click" / "pageload", owned by the **Core** extension) and
        then runs the alloy send-event action with the XDM data element. Without the trigger the
        rule would never fire — that was the B1 gap.

        Phase 3 (2026-07-05): ``element_selector`` scopes a click trigger to ONE element (the
        per-bulb switch) — it replaces the trigger's default catch-all selector. Empty keeps
        the recipe's default settings (grouped rule).

        Item 4 (2026-07-05): ``condition_source`` installs a custom-code CONDITION (the
        "doorman") between trigger and action — e.g. field-error rules only send when the
        changed field is actually invalid. A doorman that fails to install FAILS the whole
        rule creation: deploying the rule without it would mistrack (fire on every change).
        """
        from core.platform.aep_websdk.extension import find_alloy_instance_name, find_core_extension_id
        from core.platform.aep_websdk.rules import (
            build_rule_condition_component_payload,
            build_rule_event_component_payload,
            build_send_event_component_payload,
            build_websdk_rule_payload,
            event_delegate_for_trigger,
            event_settings_for,
            extract_rule_component_id,
            extract_rule_id,
        )

        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        read_headers = self._reactor_request_headers(access_token, credentials)
        rule_url = f"{self.base_url}/properties/{property_id}/rules"
        component_url = f"{self.base_url}/properties/{property_id}/rule_components"
        ext_url = f"{self.base_url}/properties/{property_id}/extensions"

        async with httpx.AsyncClient(timeout=60.0) as client:
            rule_response = await client.post(rule_url, headers=headers, json=build_websdk_rule_payload(name))
        if rule_response.status_code not in (200, 201):
            raise HTTPException(
                status_code=rule_response.status_code,
                detail=f"Failed to create Web SDK rule '{name}': {rule_response.text}",
            )
        rule_id = extract_rule_id(rule_response.json() if rule_response.text else {})

        # B1: trigger (event) component — owned by the Core extension; this makes the rule fire.
        event_component_id = ""
        async with httpx.AsyncClient(timeout=60.0) as client:
            ext_listing = await client.get(ext_url, headers=read_headers)
        ext_listing_body = ext_listing.json() if ext_listing.status_code == 200 and ext_listing.text else {}
        core_extension_id = find_core_extension_id(ext_listing_body)
        # The send-event action must name the alloy SDK instance configured on THIS property
        # (live sample shape: {"instanceName":"alloy", ...}); default "alloy" if unreadable.
        alloy_instance_name = find_alloy_instance_name(ext_listing_body, extension_id)
        if core_extension_id:
            event_settings = event_settings_for(trigger, element_selector)
            event_payload = build_rule_event_component_payload(
                rule_id,
                core_extension_id,
                f"{name} - {trigger} trigger",
                event_delegate_for_trigger(trigger),
                event_settings,
            )
            async with httpx.AsyncClient(timeout=60.0) as client:
                event_response = await client.post(component_url, headers=headers, json=event_payload)
            if event_response.status_code in (200, 201):
                event_component_id = extract_rule_component_id(event_response.json() if event_response.text else {})
            else:
                logger.warning(
                    "Web SDK rule '%s': failed to create %s trigger: %s",
                    name, trigger, event_response.text,
                )
        else:
            logger.warning("Web SDK rule '%s': Core extension not found; rule created without a trigger.", name)

        # CONDITION component (the doorman) — must succeed or the rule must not exist:
        # without it a field-error rule would fire on EVERY change (mistracked data).
        condition_component_id = ""
        if str(condition_source or "").strip():
            if not core_extension_id:
                raise HTTPException(
                    status_code=502,
                    detail=f"Web SDK rule '{name}': condition required but Core extension not found",
                )
            condition_payload = build_rule_condition_component_payload(
                rule_id, core_extension_id, f"{name} - condition", condition_source.strip(),
            )
            async with httpx.AsyncClient(timeout=60.0) as client:
                condition_response = await client.post(component_url, headers=headers, json=condition_payload)
            if condition_response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=condition_response.status_code,
                    detail=f"Failed to create Web SDK condition for '{name}': {condition_response.text}",
                )
            condition_component_id = extract_rule_component_id(
                condition_response.json() if condition_response.text else {}
            )

        # Send-event ACTION component (alloy), referencing the XDM data element.
        ref = ""
        refs = list(data_element_refs or [])
        if refs:
            ref = str(refs[0] or "")
        component_payload = build_send_event_component_payload(
            rule_id, extension_id, f"{name} - Send Event", ref,
            instance_name=alloy_instance_name,
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            component_response = await client.post(component_url, headers=headers, json=component_payload)
        if component_response.status_code not in (200, 201):
            raise HTTPException(
                status_code=component_response.status_code,
                detail=f"Failed to create Web SDK send-event action for '{name}': {component_response.text}",
            )
        component_id = extract_rule_component_id(component_response.json() if component_response.text else {})

        return {
            "rule_id": rule_id,
            "component_id": component_id,
            "event_component_id": event_component_id,
            "condition_component_id": condition_component_id,
            "trigger": trigger,
            "name": name,
            "data_element_refs": refs,
        }

    async def correct_aep_firing_rule(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        rule_name: str,
        correction: str,
    ) -> Dict[str, Any]:
        """Live Tier-2: dedupe/throttle an existing Web SDK send-event rule (Release 7B)."""
        from core.heal.aep.tier2_correction import correct_aep_firing_rule as _correct

        return await _correct(
            self, access_token, credentials, property_id, rule_name, correction
        )

    async def restore_aep_firing_rule(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        rule_id: str,
        prior_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Restore a Tier-2 corrected rule from its captured pre-snapshot."""
        from core.heal.aep.tier2_correction import restore_aep_firing_rule_from_prior_state

        return await restore_aep_firing_rule_from_prior_state(
            self, access_token, credentials, property_id, rule_id, prior_state
        )

    async def _websdk_extension_attach_plans(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        *,
        dependency_head_ids: List[str],
        extensions_rel_url: str,
        read_headers: Dict[str, str],
        co_publish: bool,
        environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Plan extension attach/remove steps for a joined Web SDK library.

        Re-attaching an extension HEAD with ``revise`` while the library already holds any
        revision of that extension returns Reactor ``invalid-extension``. When the property
        has a newer revision (package upgrade), remove the stale library row(s) first, then
        attach the latest revision snapshot directly.
        """
        from collections import defaultdict

        from core.platform.aep_websdk.publish import extract_relationship_row_ids, extract_revision_origin_id

        dependency_head_ids = [
            str(head_id).strip() for head_id in (dependency_head_ids or []) if str(head_id or "").strip()
        ]
        if not dependency_head_ids:
            return []

        origin_to_library_rows: Dict[str, List[str]] = defaultdict(list)
        existing_library_revision_ids: Set[str] = set()
        async with httpx.AsyncClient(timeout=60.0) as client:
            existing_ext = await client.get(extensions_rel_url, headers=read_headers)
        if existing_ext.status_code == 200 and existing_ext.text:
            for row_id in extract_relationship_row_ids(existing_ext.json()):
                existing_library_revision_ids.add(row_id)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    rev = await client.get(
                        f"{self.base_url}/extensions/{row_id}", headers=read_headers
                    )
                if rev.status_code == 200 and rev.text:
                    origin = extract_revision_origin_id(rev.json())
                    if origin:
                        origin_to_library_rows[origin].append(row_id)

        plans: List[Dict[str, Any]] = []
        for head_id in dependency_head_ids:
            resolved_head_id, latest_revision_id, _, _ = await self._resolve_latest_launch_extension_revision(
                access_token, credentials, head_id
            )
            resolved_head_id = resolved_head_id or head_id
            library_rows = list(origin_to_library_rows.get(resolved_head_id) or [])

            if not library_rows:
                plans.append({
                    "head_id": resolved_head_id,
                    "attach_id": resolved_head_id,
                    "revise": True,
                    "remove_row_ids": [],
                })
                continue

            if not co_publish:
                continue

            attach_revision_id = str(latest_revision_id or "").strip()
            scheduled_revision = await self.schedule_launch_extension_revision_for_library(
                access_token,
                credentials,
                resolved_head_id,
                target_build_environment_id=environment_id,
                environment_upstream_extension_revision_ids=(
                    environment_upstream_extension_revision_ids or set()
                ),
                co_publish_with_dependent_revisions=True,
            )
            if scheduled_revision:
                attach_revision_id = scheduled_revision
            elif attach_revision_id and attach_revision_id in existing_library_revision_ids:
                continue

            if not attach_revision_id or attach_revision_id in existing_library_revision_ids:
                continue

            stale_rows = [row_id for row_id in library_rows if row_id != attach_revision_id]
            logger.info(
                "Web SDK library publish replacing stale extension %s rows %s with revision %s",
                resolved_head_id,
                stale_rows,
                attach_revision_id,
            )
            plans.append({
                "head_id": resolved_head_id,
                "attach_id": attach_revision_id,
                "revise": False,
                "remove_row_ids": stale_rows,
            })
        return plans

    async def _websdk_joined_library_resource_attach_plans(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        *,
        resource_type: str,
        attach_revision_ids: List[str],
        typed_rel_url: str,
        read_headers: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """Plan remove-then-attach steps for prepared revision snapshots on a joined library.

        Re-attaching an upstream revision snapshot that is already in the library fails the
        build with "revision N is already upstream". Replace stale rows for the same origin
        with the fresh co-publish revision instead.
        """
        from collections import defaultdict

        from core.platform.aep_websdk.publish import extract_relationship_row_ids, extract_revision_origin_id

        attach_revision_ids = [
            str(revision_id).strip()
            for revision_id in (attach_revision_ids or [])
            if str(revision_id or "").strip()
        ]
        if not attach_revision_ids:
            return []

        origin_to_library_rows: Dict[str, List[str]] = defaultdict(list)
        existing_library_revision_ids: Set[str] = set()
        async with httpx.AsyncClient(timeout=60.0) as client:
            existing = await client.get(typed_rel_url, headers=read_headers)
        if existing.status_code == 200 and existing.text:
            for row_id in extract_relationship_row_ids(existing.json()):
                existing_library_revision_ids.add(row_id)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    revision_response = await client.get(
                        f"{self.base_url}/{resource_type}/{row_id}",
                        headers=read_headers,
                    )
                if revision_response.status_code == 200 and revision_response.text:
                    origin = extract_revision_origin_id(revision_response.json())
                    if origin:
                        origin_to_library_rows[origin].append(row_id)

        plans: List[Dict[str, Any]] = []
        for attach_revision_id in attach_revision_ids:
            if attach_revision_id in existing_library_revision_ids:
                continue

            origin = attach_revision_id
            try:
                resource_payload = await self.get_launch_resource(
                    access_token, credentials, resource_type, attach_revision_id
                )
                origin = launch_resource_origin_id(resource_payload.get("data") or {}) or attach_revision_id
            except HTTPException:
                pass
            library_rows = list(origin_to_library_rows.get(origin) or [])
            stale_rows = [row_id for row_id in library_rows if row_id != attach_revision_id]
            if stale_rows or not library_rows:
                logger.info(
                    "Web SDK library publish replacing stale %s origin %s rows %s with revision %s",
                    resource_type,
                    origin,
                    stale_rows,
                    attach_revision_id,
                )
                plans.append({
                    "attach_id": attach_revision_id,
                    "revise": False,
                    "remove_row_ids": stale_rows,
                })
        return plans

    async def build_and_publish_websdk(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        environment: str = "staging",
        library_name: Optional[str] = None,
        environment_id: str = "",
        resource_ids: Optional[Dict[str, List[str]]] = None,
        library_id: str = "",
        remove_resource_ids: Optional[Dict[str, List[str]]] = None,
        remove_revision_rows: Optional[Dict[str, List[str]]] = None,
        remove_rows_by_origin: Optional[Dict[str, List[str]]] = None,
        poll_interval_s: float = 3.0,
        poll_timeout_s: float = 180.0,
        on_phase: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        """Join/create a Web SDK library, attach env + resources, build, and WAIT (WBS 2.3).

        Phase 2 (2026-07-05) — library REUSE: when the target environment already holds a
        library, the deploy JOINS it (attaches our revisions to the occupant and rebuilds)
        instead of creating a new one; the occupant is never deleted, renamed, or replaced.
        The result carries ``library_ownership`` ("existing"|"created") and
        ``attached_revision_rows`` — the exact relationship rows THIS publish added, so a
        rollback can strip precisely those (``remove_revision_rows``) and leave the
        occupant's own content untouched. ``remove_resource_ids`` keeps the legacy
        strip-everything behavior for pre-Phase-2 manifests (only safe on libraries the
        pipeline created for itself).

        Completed 2026-07-04 for the live Phase 6 run. A Reactor build only contains the
        resources attached to the library plus the published upstream baseline — on the test
        property NOTHING is published upstream, so the library must carry the created rules and
        data elements (``resource_ids``) AND their extension dependencies (alloy + core, resolved
        from the property automatically). ``environment_id`` pins the exact environment the
        site's embed snippet loads (the test property has three dev envs — resolution by stage
        refuses to guess between several). Rollback passes ``library_id`` (from the deploy
        manifest) + ``remove_resource_ids`` to rebuild the same library back to empty.
        The build is polled to a terminal state so the runtime proof never runs against a
        half-built bundle.
        """
        from core.platform.aep_websdk.extension import ALLOY_PACKAGE_NAME, CORE_EXTENSION_NAME
        from core.platform.aep_websdk.publish import (
            LIBRARY_OWNERSHIP_CREATED,
            LIBRARY_OWNERSHIP_EXISTING,
            LIBRARY_RESOURCE_TYPES,
            build_library_build_payload,
            build_library_environment_relationship_payload,
            build_library_payload,
            build_library_typed_resources_payload,
            build_status_from_response,
            extract_build_id,
            extract_environment_library,
            extract_library_id,
            extract_relationship_row_ids,
            extract_revision_origin_id,
            is_build_terminal,
            resolve_environment_id,
        )

        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        read_headers = self._reactor_request_headers(access_token, credentials)
        name = library_name or f"Web SDK Library ({environment})"

        async def _phase(phase_name: str) -> None:
            if on_phase is not None:
                await on_phase(phase_name)

        await _phase("prepare_library")

        # 1) Pin the target environment (explicit id wins; stage lookup refuses ambiguity).
        env_id = str(environment_id or "").strip()
        if not env_id and not library_id:
            env_list_url = f"{self.base_url}/properties/{property_id}/environments"
            async with httpx.AsyncClient(timeout=60.0) as client:
                env_response = await client.get(env_list_url, headers=read_headers)
            if env_response.status_code != 200:
                raise HTTPException(
                    status_code=env_response.status_code,
                    detail=f"Failed to list environments for publish: {env_response.text}",
                )
            env_id, env_error = resolve_environment_id(
                env_response.json() if env_response.text else {}, environment
            )
            if not env_id:
                raise HTTPException(status_code=409, detail=f"Cannot pin publish environment: {env_error}")

        # 2) Resolve the library. Phase 2 (2026-07-05): if the environment already holds a
        #    library, JOIN it — real properties keep the customer's library in the env slot,
        #    and it must never be deleted or replaced. Only a FREE environment gets a new
        #    pipeline-created library.
        library_id = str(library_id or "").strip()
        library_ownership = LIBRARY_OWNERSHIP_EXISTING if library_id else LIBRARY_OWNERSHIP_CREATED
        if not library_id and env_id:
            occupant_url = f"{self.base_url}/environments/{env_id}/library"
            async with httpx.AsyncClient(timeout=60.0) as client:
                occupant_response = await client.get(occupant_url, headers=read_headers)
            if occupant_response.status_code == 200 and occupant_response.text:
                occupant_id, occupant_name = extract_environment_library(occupant_response.json())
                if occupant_id:
                    library_id = occupant_id
                    library_ownership = LIBRARY_OWNERSHIP_EXISTING
                    name = occupant_name or name
                    logger.info(
                        "Environment %s already holds library %s (%r) — joining it "
                        "instead of creating a new one.",
                        env_id, occupant_id, occupant_name,
                    )
        if not library_id:
            lib_url = f"{self.base_url}/properties/{property_id}/libraries"
            async with httpx.AsyncClient(timeout=60.0) as client:
                lib_response = await client.post(lib_url, headers=headers, json=build_library_payload(name))
            if lib_response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=lib_response.status_code,
                    detail=f"Failed to create Web SDK library: {lib_response.text}",
                )
            library_id = extract_library_id(lib_response.json() if lib_response.text else {})

            from core.platform.aep_websdk.publish import (
                is_heal_library_name,
                parse_environment_in_use_library_id,
            )

            env_rel_url = f"{self.base_url}/libraries/{library_id}/relationships/environment"
            async with httpx.AsyncClient(timeout=60.0) as client:
                env_rel_response = await client.patch(
                    env_rel_url, headers=headers,
                    json=build_library_environment_relationship_payload(env_id),
                )

            # Self-heal the recurring clog: each env holds ONE library, and a rolled-back heal
            # can leave its emptied library parked in the slot (env-in-use 409). If the occupant
            # is one of OURS (an "AEP Auto-Heal …" library), delete it and retry once. A
            # non-ours occupant (e.g. a colleague's library) is never touched — surface the 409.
            if env_rel_response.status_code == 409:
                blocker_id = parse_environment_in_use_library_id(env_rel_response.text)
                blocker_is_ours = False
                if blocker_id:
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        blk = await client.get(f"{self.base_url}/libraries/{blocker_id}", headers=read_headers)
                    if blk.status_code == 200 and blk.text:
                        blk_name = ((blk.json().get("data") or {}).get("attributes") or {}).get("name")
                        blocker_is_ours = is_heal_library_name(blk_name)
                if blocker_is_ours:
                    logger.warning(
                        "Environment %s clogged by our stale library %s; removing it and retrying.",
                        env_id, blocker_id,
                    )
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        await client.delete(f"{self.base_url}/libraries/{blocker_id}", headers=headers)
                        env_rel_response = await client.patch(
                            env_rel_url, headers=headers,
                            json=build_library_environment_relationship_payload(env_id),
                        )

            if env_rel_response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=env_rel_response.status_code,
                    detail=(
                        f"Failed to assign environment {env_id} to library {library_id} "
                        f"(is another library already attached to it?): {env_rel_response.text}"
                    ),
                )

        # NOTE (live-verified 2026-07-04): Reactor has NO combined relationships/resources
        # endpoint — rules / data_elements / extensions each have their own relationship URL.
        def _typed_rel_url(resource_type: str) -> str:
            return f"{self.base_url}/libraries/{library_id}/relationships/{resource_type}"

        # 3) Rollback republish: strip the library BEFORE rebuilding. The library's relationship
        #    rows hold REVISION ids, not the original resource ids (live-verified 2026-07-04:
        #    removing by original ids silently no-ops, and the later resource deletes then 409
        #    with "invalid-deleted_at ... upstream revisions must be removed from libraries").
        #
        #    Phase 4 PER-ROW strip (remove_rows_by_origin): remove only the rows whose ORIGIN
        #    resource is being rolled back — resolves each library row's origin (rows hold
        #    revision ids) so a partial rollback can pull ONE rule out of a shared library
        #    while every other row (ours or the customer's) survives.
        if remove_rows_by_origin:
            for resource_type in LIBRARY_RESOURCE_TYPES:
                wanted_origins = {
                    str(x).strip() for x in (remove_rows_by_origin.get(resource_type) or [])
                    if str(x or "").strip()
                }
                if not wanted_origins:
                    continue
                rel_url = _typed_rel_url(resource_type)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    current = await client.get(rel_url, headers=read_headers)
                row_ids = (
                    extract_relationship_row_ids(current.json())
                    if current.status_code == 200 and current.text else []
                )
                rows: List[Dict[str, str]] = []
                for row_id in row_ids:
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        rev = await client.get(
                            f"{self.base_url}/{resource_type}/{row_id}", headers=read_headers
                        )
                    if rev.status_code == 200 and rev.text:
                        origin = extract_revision_origin_id(rev.json())
                        if origin in wanted_origins:
                            rows.append({"id": row_id, "type": resource_type})
                if not rows:
                    continue
                async with httpx.AsyncClient(timeout=60.0) as client:
                    remove_response = await client.request(
                        "DELETE", rel_url, headers=headers, json={"data": rows}
                    )
                if remove_response.status_code not in (200, 201, 204):
                    raise HTTPException(
                        status_code=remove_response.status_code,
                        detail=(
                            f"Failed to strip {resource_type} rows (by origin) from library "
                            f"{library_id}: {remove_response.text}"
                        ),
                    )
        #    Phase 2 SURGICAL strip (remove_revision_rows): remove ONLY the rows the deploy
        #    recorded as its own — mandatory when the deploy JOINED an occupant library, whose
        #    other rows belong to the customer and must survive the rollback.
        elif remove_revision_rows:
            for resource_type in LIBRARY_RESOURCE_TYPES:
                wanted = [
                    str(x).strip() for x in (remove_revision_rows.get(resource_type) or [])
                    if str(x or "").strip()
                ]
                if not wanted:
                    continue
                rel_url = _typed_rel_url(resource_type)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    current = await client.get(rel_url, headers=read_headers)
                present = set(
                    extract_relationship_row_ids(current.json())
                    if current.status_code == 200 and current.text else []
                )
                rows = [{"id": rid, "type": resource_type} for rid in wanted if rid in present]
                if not rows:
                    continue
                async with httpx.AsyncClient(timeout=60.0) as client:
                    remove_response = await client.request(
                        "DELETE", rel_url, headers=headers, json={"data": rows}
                    )
                if remove_response.status_code not in (200, 201, 204):
                    raise HTTPException(
                        status_code=remove_response.status_code,
                        detail=(
                            f"Failed to strip our {resource_type} rows from library "
                            f"{library_id}: {remove_response.text}"
                        ),
                    )
        #    LEGACY strip (pre-Phase-2 manifests): remove EVERYTHING the library contains —
        #    only safe on libraries the pipeline created exclusively for itself.
        elif remove_resource_ids:
            for resource_type in LIBRARY_RESOURCE_TYPES:
                rel_url = _typed_rel_url(resource_type)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    current = await client.get(rel_url, headers=read_headers)
                raw_rows = (
                    (current.json() or {}).get("data")
                    if current.status_code == 200 and current.text else []
                )
                rows = [
                    {"id": str(row.get("id")), "type": resource_type}
                    for row in (raw_rows or [])
                    if isinstance(row, dict) and row.get("id")
                ]
                if not rows:
                    continue
                async with httpx.AsyncClient(timeout=60.0) as client:
                    remove_response = await client.request(
                        "DELETE", rel_url, headers=headers, json={"data": rows}
                    )
                if remove_response.status_code not in (200, 201, 204):
                    raise HTTPException(
                        status_code=remove_response.status_code,
                        detail=(
                            f"Failed to strip {resource_type} from library {library_id}: "
                            f"{remove_response.text}"
                        ),
                    )

        is_rollback_republish = bool(
            remove_revision_rows or remove_rows_by_origin or remove_resource_ids
        )

        # 4) Attach resources + their extension dependencies (alloy + core), per type.
        #    On a JOINED library, a dependency whose ORIGIN is already attached is skipped
        #    (the occupant's own alloy/core row must not be duplicated or claimed as ours).
        #    The rows each attach CREATES are recorded (pre/post diff) so the manifest can
        #    later strip exactly them — the per-bulb rollback contract.
        await _phase("revisions")
        attach_ids: Dict[str, List[str]] = {k: list(v) for k, v in (resource_ids or {}).items() if v}
        attached_revision_rows: Dict[str, List[str]] = {}
        resource_attach_plans: Dict[str, List[Dict[str, Any]]] = {}
        attached_extension_head_ids: List[str] = []
        co_publish_extension_revision_ids: Set[str] = set()
        co_publish = bool(
            (attach_ids.get("rules") or []) or (attach_ids.get("data_elements") or [])
        )
        env_upstream_ext_ids: Set[str] = set()
        if env_id:
            env_upstream_ext_ids = await self.capture_environment_upstream_extension_revision_ids(
                access_token, credentials, env_id
            )
        if is_rollback_republish and not co_publish:
            extension_candidate_ids: Set[str] = set()
            ext_url = f"{self.base_url}/properties/{property_id}/extensions"
            async with httpx.AsyncClient(timeout=60.0) as client:
                ext_response = await client.get(ext_url, headers=read_headers)
            if ext_response.status_code == 200:
                for row in (ext_response.json() or {}).get("data", []):
                    attrs = (row or {}).get("attributes") or {}
                    if str(attrs.get("name") or "").strip().lower() in (
                        ALLOY_PACKAGE_NAME, CORE_EXTENSION_NAME,
                    ) and row.get("id"):
                        extension_candidate_ids.add(str(row["id"]))
            if extension_candidate_ids:
                rollback_copublish_session = LaunchCoPublishSession()
                scheduled_rollback_extensions = await self._schedule_extension_refs_for_library_publish(
                    access_token,
                    credentials,
                    extension_candidate_ids,
                    copublish_session=rollback_copublish_session,
                    target_build_environment_id=env_id,
                    environment_upstream_extension_revision_ids=env_upstream_ext_ids,
                    co_publish_with_dependent_revisions=False,
                )
                if scheduled_rollback_extensions:
                    attach_ids["extensions"] = sorted(scheduled_rollback_extensions)
                    co_publish_extension_revision_ids = set(scheduled_rollback_extensions)
                    logger.info(
                        "Web SDK rollback republish scheduling %d upgraded extension "
                        "revision(s) before build",
                        len(scheduled_rollback_extensions),
                    )
        if attach_ids and co_publish:
            copublish_session = LaunchCoPublishSession()
            input_rule_ids = [
                str(resource_id).strip()
                for resource_id in (attach_ids.get("rules") or [])
                if str(resource_id or "").strip()
            ]
            input_data_element_ids = [
                str(resource_id).strip()
                for resource_id in (attach_ids.get("data_elements") or [])
                if str(resource_id or "").strip()
            ]
            extension_candidate_ids: Set[str] = set()
            ext_url = f"{self.base_url}/properties/{property_id}/extensions"
            async with httpx.AsyncClient(timeout=60.0) as client:
                ext_response = await client.get(ext_url, headers=read_headers)
            if ext_response.status_code == 200:
                for row in (ext_response.json() or {}).get("data", []):
                    attrs = (row or {}).get("attributes") or {}
                    if str(attrs.get("name") or "").strip().lower() in (
                        ALLOY_PACKAGE_NAME, CORE_EXTENSION_NAME,
                    ) and row.get("id"):
                        extension_candidate_ids.add(str(row["id"]))
            extension_refs = await self._collect_extension_refs_for_library_publish(
                access_token,
                credentials,
                rule_ids=input_rule_ids,
                data_element_ids=input_data_element_ids,
                extension_candidate_ids=extension_candidate_ids,
                co_publish=True,
            )
            logger.info(
                "Web SDK co-publish scheduling %d extension ref(s) before dependent revisions",
                len(extension_refs),
            )
            scheduled_extension_revisions = await self._schedule_extension_refs_for_library_publish(
                access_token,
                credentials,
                extension_refs,
                copublish_session=copublish_session,
                target_build_environment_id=env_id,
                environment_upstream_extension_revision_ids=env_upstream_ext_ids,
                co_publish_with_dependent_revisions=True,
            )
            co_publish_extension_revision_ids = set(scheduled_extension_revisions)
            prepared: Dict[str, List[str]] = {
                "rules": [],
                "data_elements": [],
                "extensions": sorted(scheduled_extension_revisions),
            }
            for resource_type in ("rules", "data_elements"):
                revised_ids: List[str] = []
                for resource_id in attach_ids.get(resource_type) or []:
                    resource_id = str(resource_id or "").strip()
                    if not resource_id:
                        continue
                    revised_id = await self.revise_launch_resource_for_co_publish(
                        access_token, credentials, resource_type, resource_id
                    )
                    if revised_id:
                        revised_ids.append(revised_id)
                prepared[resource_type] = revised_ids
            if copublish_session.bumped_extension_heads:
                prepared = await self._reconcile_co_publish_dependent_resource_revisions(
                    access_token,
                    credentials,
                    prepared,
                    bumped_extension_heads=copublish_session.bumped_extension_heads,
                    copublish_session=copublish_session,
                )
            attach_ids = dedupe_launch_prepared_resources(prepared)
            for extension_revision_id in attach_ids.get("extensions") or []:
                extension_payload = await self.get_launch_resource(
                    access_token, credentials, "extensions", extension_revision_id
                )
                extension_head_id = launch_resource_origin_id(
                    extension_payload.get("data") or {}
                )
                if extension_head_id:
                    attached_extension_head_ids.append(extension_head_id)
            attached_extension_head_ids = list(dict.fromkeys(attached_extension_head_ids))
            if (
                not attach_ids.get("extensions")
                and library_ownership != LIBRARY_OWNERSHIP_EXISTING
            ):
                fallback_extension_ids = list(extension_candidate_ids)
                fallback_extension_ids.extend(
                    await self.collect_launch_resource_extension_dependency_ids(
                        access_token,
                        credentials,
                        input_rule_ids,
                        input_data_element_ids,
                    )
                )
                attach_ids["extensions"] = list(dict.fromkeys(fallback_extension_ids))
                attached_extension_head_ids = list(attach_ids["extensions"])
        elif attach_ids:
            ext_url = f"{self.base_url}/properties/{property_id}/extensions"
            async with httpx.AsyncClient(timeout=60.0) as client:
                ext_response = await client.get(ext_url, headers=read_headers)
            if ext_response.status_code == 200:
                dependency_ids: List[str] = []
                for row in (ext_response.json() or {}).get("data", []):
                    attrs = (row or {}).get("attributes") or {}
                    if str(attrs.get("name") or "").strip().lower() in (
                        ALLOY_PACKAGE_NAME, CORE_EXTENSION_NAME,
                    ) and row.get("id"):
                        dependency_ids.append(str(row["id"]))
                resource_extension_ids = await self.collect_launch_resource_extension_dependency_ids(
                    access_token,
                    credentials,
                    list(attach_ids.get("rules") or []),
                    list(attach_ids.get("data_elements") or []),
                )
                dependency_ids = list(dict.fromkeys(dependency_ids + resource_extension_ids))
                attach_ids.setdefault("extensions", [])
                attach_ids["extensions"] = list(dict.fromkeys(
                    attach_ids["extensions"] + dependency_ids
                ))
                attached_extension_head_ids = list(attach_ids.get("extensions") or [])

        await _phase("attach")
        if attach_ids and library_ownership == LIBRARY_OWNERSHIP_EXISTING:
            for resource_type in ("rules", "data_elements", "extensions"):
                revision_ids = attach_ids.get(resource_type) or []
                if not revision_ids:
                    continue
                plans = await self._websdk_joined_library_resource_attach_plans(
                    access_token,
                    credentials,
                    resource_type=resource_type,
                    attach_revision_ids=revision_ids,
                    typed_rel_url=_typed_rel_url(resource_type),
                    read_headers=read_headers,
                )
                if plans:
                    resource_attach_plans[resource_type] = plans

        if attach_ids:
            async def _execute_resource_attach_plans(
                resource_type: str,
                plans: List[Dict[str, Any]],
            ) -> None:
                pre_rows: Set[str] = set()
                if library_ownership == LIBRARY_OWNERSHIP_EXISTING:
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        pre_response = await client.get(
                            _typed_rel_url(resource_type), headers=read_headers
                        )
                    if pre_response.status_code == 200 and pre_response.text:
                        pre_rows = set(extract_relationship_row_ids(pre_response.json()))
                for plan in plans:
                    remove_row_ids = [
                        str(row_id).strip()
                        for row_id in (plan.get("remove_row_ids") or [])
                        if str(row_id or "").strip()
                    ]
                    if remove_row_ids:
                        remove_payload = build_library_typed_resources_payload(
                            resource_type, remove_row_ids, revise=False
                        )
                        async with httpx.AsyncClient(timeout=60.0) as client:
                            remove_response = await client.request(
                                "DELETE",
                                _typed_rel_url(resource_type),
                                headers=headers,
                                json=remove_payload,
                            )
                        if remove_response.status_code not in (200, 201, 204):
                            raise HTTPException(
                                status_code=remove_response.status_code,
                                detail=(
                                    f"Failed to remove stale {resource_type} from library "
                                    f"{library_id}: {remove_response.text}"
                                ),
                            )
                        pre_rows -= set(remove_row_ids)
                    attach_id = str(plan.get("attach_id") or "").strip()
                    if not attach_id:
                        continue
                    attach = build_library_typed_resources_payload(
                        resource_type,
                        [attach_id],
                        revise=bool(plan.get("revise", False)),
                    )
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        attach_response = await client.post(
                            _typed_rel_url(resource_type), headers=headers, json=attach
                        )
                    if attach_response.status_code not in (200, 201):
                        raise HTTPException(
                            status_code=attach_response.status_code,
                            detail=(
                                f"Failed to attach {resource_type} to library {library_id}: "
                                f"{attach_response.text}"
                            ),
                        )
                    post_rows = (
                        extract_relationship_row_ids(attach_response.json())
                        if attach_response.text else []
                    )
                    new_rows = [row_id for row_id in post_rows if row_id not in pre_rows]
                    pre_rows.update(post_rows)
                    if new_rows:
                        attached_revision_rows.setdefault(resource_type, []).extend(new_rows)

            for resource_type, plans in resource_attach_plans.items():
                await _execute_resource_attach_plans(resource_type, plans)

            async def _bulk_attach_typed_resources(
                resource_type: str,
                resource_ids: List[str],
                *,
                revise: bool,
            ) -> None:
                attach = build_library_typed_resources_payload(
                    resource_type,
                    resource_ids,
                    revise=revise,
                )
                if not attach["data"]:
                    return
                pre_rows: Set[str] = set()
                if library_ownership == LIBRARY_OWNERSHIP_EXISTING:
                    async with httpx.AsyncClient(timeout=60.0) as client:
                        pre_response = await client.get(
                            _typed_rel_url(resource_type), headers=read_headers
                        )
                    if pre_response.status_code == 200 and pre_response.text:
                        pre_rows = set(extract_relationship_row_ids(pre_response.json()))
                async with httpx.AsyncClient(timeout=60.0) as client:
                    attach_response = await client.post(
                        _typed_rel_url(resource_type), headers=headers, json=attach
                    )
                if attach_response.status_code not in (200, 201):
                    raise HTTPException(
                        status_code=attach_response.status_code,
                        detail=(
                            f"Failed to attach {resource_type} to library {library_id}: "
                            f"{attach_response.text}"
                        ),
                    )
                post_rows = (
                    extract_relationship_row_ids(attach_response.json())
                    if attach_response.text else []
                )
                new_rows = [row_id for row_id in post_rows if row_id not in pre_rows]
                if new_rows:
                    attached_revision_rows.setdefault(resource_type, []).extend(new_rows)

            for resource_type in LIBRARY_RESOURCE_TYPES:
                if resource_type in resource_attach_plans:
                    continue
                resource_ids = [
                    str(resource_id).strip()
                    for resource_id in (attach_ids.get(resource_type) or [])
                    if str(resource_id or "").strip()
                ]
                if not resource_ids:
                    continue
                if resource_type == "extensions":
                    revision_snapshot_ids = [
                        resource_id
                        for resource_id in resource_ids
                        if resource_id in co_publish_extension_revision_ids
                    ]
                    extension_head_ids = [
                        resource_id
                        for resource_id in resource_ids
                        if resource_id not in co_publish_extension_revision_ids
                    ]
                    await _bulk_attach_typed_resources(
                        resource_type,
                        revision_snapshot_ids,
                        revise=False,
                    )
                    await _bulk_attach_typed_resources(
                        resource_type,
                        extension_head_ids,
                        revise=True,
                    )
                    continue
                await _bulk_attach_typed_resources(
                    resource_type,
                    resource_ids,
                    revise=not co_publish,
                )

        # 4b) Joined occupant libraries (e.g. the customer's dev library) are often
        #     submitted/approved; Reactor refuses to build until they are back in
        #     development — same unwind path as Adobe Launch heal publish.
        await _phase("build")
        library_payload = await self.get_launch_library(access_token, credentials, library_id)
        lib_state = launch_library_publishing_state(library_payload)
        logger.info(
            "Web SDK library %s publishing state before build: %r",
            library_id,
            lib_state or "development",
        )
        await self._unwind_launch_library_for_environment_release(
            access_token, credentials, library_id
        )

        # 5) Build and poll to a terminal state (dev builds are async server-side).
        build_url = f"{self.base_url}/libraries/{library_id}/builds"
        async with httpx.AsyncClient(timeout=60.0) as client:
            build_response = await client.post(build_url, headers=headers, json=build_library_build_payload())
        if build_response.status_code not in (200, 201):
            raise HTTPException(
                status_code=build_response.status_code,
                detail=f"Failed to build Web SDK library: {build_response.text}",
            )
        build_body = build_response.json() if build_response.text else {}
        build_id = extract_build_id(build_body)
        try:
            completed_build = await self.wait_for_launch_build(
                access_token,
                credentials,
                build_id,
                max_wait_sec=poll_timeout_s,
                poll_interval_sec=poll_interval_s,
            )
        except HTTPException as exc:
            if exc.status_code == 400:
                raise HTTPException(
                    status_code=502,
                    detail=(
                        f"Web SDK library build {build_id} FAILED (library {library_id}). "
                        f"{exc.detail}"
                    ),
                ) from exc
            if exc.status_code == 408:
                raise HTTPException(
                    status_code=504,
                    detail=(
                        f"Web SDK library build {build_id} still in progress after "
                        f"{poll_timeout_s:.0f}s (library {library_id})."
                    ),
                ) from exc
            raise
        status = build_status_from_response(completed_build)
        return {
            "library_id": library_id,
            "build_id": build_id,
            "status": status,
            "environment": environment,
            "environment_id": env_id,
            # The extension ORIGIN ids this publish attached as dependencies (already-present
            # deps on a joined library are skipped and never claimed as ours).
            "attached_extension_ids": attached_extension_head_ids if attach_ids else [],
            # Phase 2: exactly the relationship rows THIS publish created, per type — the
            # rollback strips these (and only these) via remove_revision_rows.
            "attached_revision_rows": attached_revision_rows,
            "library_ownership": library_ownership,
            "name": name,
        }

    async def check_websdk_environments(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        stage: str = "staging",
    ) -> Dict[str, Any]:
        """Validate the property has a ``stage`` environment with a host pre-publish (WBS 2.4)."""
        from core.platform.aep_websdk.environments import validate_publish_readiness

        headers = self._reactor_request_headers(access_token, credentials)
        url = f"{self.base_url}/properties/{property_id}/environments"
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to list environments: {response.text}",
            )
        body = response.json() if response.text else {}
        environments = body.get("data") if isinstance(body, dict) else None
        return validate_publish_readiness(
            environments if isinstance(environments, list) else [], stage
        )

    async def get_property_by_name(self, access_token: str, credentials: AdobeCredentials,
                                   property_name: str) -> Optional[Dict[str, Any]]:
        """Fetch an existing Adobe Launch property by name (for 409 reuse)."""
        url = f"{self.base_url}/companies/{credentials.company_id}/properties"
        # Normalize credentials to avoid whitespace issues in HTTP headers
        api_key = (credentials.api_key or "").strip()
        ims_org = (credentials.ims_org or "").strip()

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Try with filter first; fallback to listing all and finding by name
            for use_filter in (True, False):
                params = {"filter[name]": property_name} if use_filter else None
                response = await client.get(url, params=params, headers=headers)
                if response.status_code != 200:
                    logger.warning(f"List properties returned {response.status_code}: {response.text}")
                    continue
                data = response.json()
                items = data.get("data") or []
                for item in items:
                    if item.get("attributes", {}).get("name") == property_name:
                        return {"data": item}
            return None

    async def create_property(self, access_token: str, credentials: AdobeCredentials,
                            property_name: str, domain: str) -> Dict[str, Any]:
        """Create Adobe Launch property, or return existing property if it already exists (409)."""
        url = f"{self.base_url}/companies/{credentials.company_id}/properties"
        
        # Clean the domain using utility method
        clean_domain = self.clean_domain(domain)
        
        api_key = (credentials.api_key or "").strip()
        ims_org = (credentials.ims_org or "").strip()

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": ims_org,
        }
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_name,
                    "domains": [clean_domain],
                    "platform": "web"
                },
                "type": "properties"
            }
        }
        
        # Log the request details for debugging
        logger.info(f"Creating property: {property_name} for domain: {clean_domain} (original: {domain})")
        logger.info(f"Company ID: {credentials.company_id}")
        logger.info(f"IMS Org: {ims_org}")
        logger.info(f"API Key: {api_key[:10]}...")
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                
                logger.info(f"Property creation response status: {response.status_code}")
                
                if response.status_code not in [200, 201]:
                    logger.error(
                        "Property creation failed with status %s: %s",
                        response.status_code,
                        (response.text or "")[:800],
                    )

                    if response.status_code == 401:
                        raise HTTPException(
                            status_code=401,
                            detail="Authentication failed. Please check your credentials.",
                        )
                    if response.status_code == 403:
                        raise HTTPException(
                            status_code=403,
                            detail=_reactor_error_detail(
                                "Adobe Launch property creation was denied", response
                            ),
                        )
                    if response.status_code == 404:
                        raise HTTPException(
                            status_code=404,
                            detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL,
                        )
                    if response.status_code == 409:
                        existing = await self.get_property_by_name(
                            access_token, credentials, property_name
                        )
                        if existing:
                            logger.info(
                                " Using existing property: %s",
                                existing.get("data", {}).get("id", "unknown"),
                            )
                            return existing
                        raise HTTPException(
                            status_code=409,
                            detail=f"Property '{property_name}' already exists.",
                        )
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            "Adobe Launch property creation failed", response
                        ),
                    )
                
                result = response.json()
                logger.info(f" Property created successfully: {result.get('data', {}).get('id', 'unknown')}")
                return result
                
            except httpx.TimeoutException:
                logger.error("Property creation request timed out")
                raise HTTPException(status_code=408, detail="Property creation request timed out")
            except httpx.RequestError as e:
                logger.error(f"Network error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Network error: {str(e)}")
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Unexpected error during property creation: {str(e)}")
                raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")
    
    def _required_launch_extension_configs(
        self,
        credentials: AdobeCredentials,
        report_suite_dev: Optional[str] = None,
        report_suite_staging: Optional[str] = None,
        report_suite_prod: Optional[str] = None,
        *,
        skip_adobe_analytics: bool = False,
        data_layer_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return Launch extension install specs for the current deploy path."""
        dev_suite = (report_suite_dev or "").strip()
        staging_suite = (report_suite_staging or "").strip()
        prod_suite = (report_suite_prod or "").strip()
        partial_report_suites = (
            bool(dev_suite or staging_suite or prod_suite)
            and not (dev_suite and staging_suite and prod_suite)
        )
        if partial_report_suites:
            missing_suites = []
            if not dev_suite:
                missing_suites.append("Development")
            if not staging_suite:
                missing_suites.append("Staging")
            if not prod_suite:
                missing_suites.append("Production")
            error_msg = (
                f"Missing required report suite(s): {', '.join(missing_suites)}. "
                "Provide all three environments or leave all empty for Web SDK."
            )
            logger.error(f"❌ {error_msg}")
            raise ValueError(error_msg)

        common_plugins_and_data_layer = [
            {
                "canonical": "common-analytics-plugins",
                "name": "common-analytics-plugins",
                "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config",
                "extension_package_id": "EP88bc9a95368c457498f7139d263446ba",
                "settings": json.dumps({
                    "ns": {"id": "ns", "obj": "window", "display": True, "version": "1.0", "depricated": True},
                    "pt": {"id": "pt", "obj": "tracker", "display": True, "version": "3.0", "depricated": False},
                    "apl": {"id": "apl", "obj": "tracker", "display": True, "version": "4.0", "depricated": False},
                    "rfl": {"id": "rfl", "obj": "tracker", "display": True, "version": "2.1", "depricated": False},
                    "p_fo": {"id": "fpo", "obj": "tracker", "display": True, "version": "3.0", "depricated": False},
                    "inList": {"id": "il", "obj": "tracker", "display": True, "version": "3.0", "depricated": False},
                }),
            },
            {
                "canonical": "client-data-layer",
                "name": "client-data-layer",
                "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                "extension_package_id": "EP6e4c031a8b7640d7ac3fab013fa28b17",
                "settings": json.dumps({
                    # Watch the site-observed data layer global so datalayer-push
                    # triggers fire for pushes the website actually makes.
                    "dataLayerName": (
                        str(data_layer_name or "").strip()
                        or DEFAULT_ADOBE_CLIENT_DATA_LAYER_NAME
                    ),
                    "injectLibrary": True,
                }),
            },
        ]

        if skip_adobe_analytics:
            logger.info(
                "No report suite IDs provided; skipping Adobe Analytics extension (Web SDK / AEP path)."
            )
            return list(common_plugins_and_data_layer)

        logger.info("Creating extensions with user-provided report suites:")
        logger.info(f"   Development: {dev_suite}")
        logger.info(f"   Staging: {staging_suite}")
        logger.info(f"   Production: {prod_suite}")
        analytics_extension = {
            "canonical": "adobe-analytics",
            "name": "adobe-analytics",
            "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
            "extension_package_id": "EP31dbb9c60e404ba1aa6e746d49be6f29",
            "settings": json.dumps({
                "libraryCode": {
                    "type": "managed",
                    "company": "xerago1",
                    "accounts": {
                        "production": [prod_suite],
                        "development": [dev_suite],
                        "staging": [staging_suite],
                    },
                    "useActivityMap": True,
                    "scopeTrackerGlobally": False,
                },
                "trackerProperties": {
                    "currencyCode": "USD",
                    "trackInlineStats": True,
                    "trackDownloadLinks": True,
                    "trackExternalLinks": True,
                    # Keep tel:/wa.me/mailto out of automatic exit-link (lnk_e) so heal
                    # click rules can send the intended custom link (lnk_o) instead.
                    "linkInternalFilters": LINK_INTERNAL_FILTERS_HEAL,
                    "linkDownloadFileTypes": [
                        "doc", "docx", "eps", "jpg", "png", "svg", "xls", "ppt", "pptx", "pdf",
                        "xlsx", "tab", "csv", "zip", "txt", "vsd", "vxd", "xml", "js", "css",
                        "rar", "exe", "wma", "mov", "avi", "wmv", "mp3", "wav", "m4v",
                    ],
                },
                "orgId": credentials.ims_org,
            }),
        }
        return [analytics_extension] + common_plugins_and_data_layer

    async def _create_launch_extension(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        ext_config: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Install one Launch extension on a property; tolerate already-installed responses."""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {
            "data": {
                "type": "extensions",
                "attributes": {
                    "delegate_descriptor_id": ext_config["delegate_descriptor_id"],
                    "revision": False,
                    "settings": ext_config["settings"],
                },
                "relationships": {
                    "extension_package": {
                        "data": {
                            "id": ext_config["extension_package_id"],
                            "type": "extension_packages",
                        }
                    }
                },
            }
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)

        if response.status_code in (200, 201):
            logger.info("Installed Launch extension: %s", ext_config.get("name"))
            return response.json()

        if response.status_code == 404:
            raise HTTPException(status_code=404, detail=LAUNCH_PROPERTY_NOT_FOUND_DETAIL)

        body_text = response.text or ""
        if response.status_code in (400, 409) and "exist" in body_text.lower():
            logger.info(
                "Launch extension already present for %s; reconciling from property list",
                ext_config.get("name"),
            )
            return None

        logger.warning(
            "Extension creation failed for %s (%s): %s",
            ext_config.get("name"),
            response.status_code,
            body_text,
        )
        return None

    async def ensure_required_launch_extensions(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        report_suite_dev: Optional[str] = None,
        report_suite_staging: Optional[str] = None,
        report_suite_prod: Optional[str] = None,
        *,
        skip_adobe_analytics: bool = False,
        data_layer_name: Optional[str] = None,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> tuple[Dict[str, str], List[Dict[str, Any]]]:
        """Ensure required Launch extensions are installed before later workflow steps.

        When ``deploy_manifest`` is provided (heal deploys), extensions patched here are
        recorded under ``updated.extensions`` so the library publish scope includes them.
        """
        existing_list = await self.list_property_extensions(access_token, credentials, property_id)
        extension_ids = build_extension_ids_from_property(existing_list)

        core_extension = await self.get_core_extension(access_token, credentials, property_id)
        if core_extension:
            merge_launch_extension(extension_ids, core_extension)

        required_configs = self._required_launch_extension_configs(
            credentials,
            report_suite_dev,
            report_suite_staging,
            report_suite_prod,
            skip_adobe_analytics=skip_adobe_analytics,
            data_layer_name=data_layer_name,
        )

        created_extensions: List[Dict[str, Any]] = []
        missing_before_install = missing_required_launch_extension_keys(
            extension_ids,
            skip_adobe_analytics=skip_adobe_analytics,
        )
        if missing_before_install:
            logger.info("Missing required Launch extensions before install: %s", missing_before_install)

        for ext_config in required_configs:
            canonical = str(ext_config.get("canonical") or ext_config.get("name") or "").strip()
            if canonical and extension_ids.get(canonical):
                continue
            result = await self._create_launch_extension(
                access_token, credentials, property_id, ext_config
            )
            if result:
                created_extensions.append(result)
                merge_launch_extension_payload(extension_ids, result)

        refreshed_list = await self.list_property_extensions(access_token, credentials, property_id)
        for ext in refreshed_list:
            merge_launch_extension(extension_ids, ext)

        if core_extension:
            merge_launch_extension(extension_ids, core_extension)

        still_missing = missing_required_launch_extension_keys(
            extension_ids,
            skip_adobe_analytics=skip_adobe_analytics,
        )
        if still_missing:
            logger.warning("Required Launch extensions still missing after install: %s", still_missing)

        extension_rows = refreshed_list if refreshed_list else existing_list

        # Patch whenever the Analytics extension is installed (reused heal properties
        # included) — automatic exit links (lnk_e) otherwise steal tel:/wa.me clicks.
        if extension_ids.get("adobe-analytics"):
            patched_analytics_id = await self._ensure_adobe_analytics_link_internal_filters(
                access_token,
                credentials,
                property_id,
                extension_rows,
            )
            self._record_patched_extension(
                deploy_manifest, patched_analytics_id, "adobe-analytics"
            )

        if data_layer_name and extension_ids.get("client-data-layer"):
            patched_data_layer_id = await self._ensure_client_data_layer_extension_name(
                access_token,
                credentials,
                extension_rows,
                data_layer_name,
            )
            self._record_patched_extension(
                deploy_manifest, patched_data_layer_id, "client-data-layer"
            )

        return extension_ids, created_extensions

    @staticmethod
    def _record_patched_extension(
        deploy_manifest: Optional[Dict[str, Any]],
        extension_id: Optional[str],
        name: str,
    ) -> None:
        """Record a patched extension on the heal manifest so publish scope includes it."""
        if not extension_id or not isinstance(deploy_manifest, dict):
            return
        from core.platform.launch.manifest import record_updated

        record_updated(deploy_manifest, "extensions", extension_id, name, is_global=True)

    @staticmethod
    def _find_property_extension_row(
        extension_rows: List[Dict[str, Any]],
        canonical_key: str,
    ) -> Optional[Dict[str, Any]]:
        for row in extension_rows or []:
            if not isinstance(row, dict):
                continue
            attrs = row.get("attributes") if isinstance(row.get("attributes"), dict) else {}
            if canonical_extension_key_from_attributes(attrs) == canonical_key:
                return row
        return None

    @staticmethod
    def _parse_extension_settings(extension_row: Dict[str, Any]) -> Dict[str, Any]:
        attrs = (
            extension_row.get("attributes")
            if isinstance(extension_row.get("attributes"), dict)
            else {}
        )
        raw_settings = attrs.get("settings")
        if isinstance(raw_settings, dict):
            return dict(raw_settings)
        if isinstance(raw_settings, str) and raw_settings.strip():
            try:
                parsed = json.loads(raw_settings)
                return parsed if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}

    async def _patch_extension_settings(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        ext_id: str,
        settings: Dict[str, Any],
        *,
        log_label: str,
    ) -> bool:
        url = f"{self.base_url}/extensions/{ext_id}"
        headers = self._reactor_request_headers(
            access_token, credentials, include_content_type=True
        )
        payload = {
            "data": {
                "id": ext_id,
                "type": "extensions",
                "attributes": {
                    "settings": json.dumps(settings),
                },
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.patch(url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            logger.warning(
                "Failed to patch %s on extension %s (%s): %s",
                log_label,
                ext_id,
                response.status_code,
                response.text,
            )
            return False
        return True

    async def _ensure_adobe_analytics_link_internal_filters(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        extension_rows: List[Dict[str, Any]],
    ) -> Optional[str]:
        """
        Merge heal linkInternalFilters into an already-installed Adobe Analytics extension.

        Without tel:/wa.me filters, AppMeasurement auto exit-link (lnk_e) steals phone /
        WhatsApp clicks before heal custom-link rules can prove Accurate.
        Returns the patched extension id, or None when nothing was changed.
        """
        target = self._find_property_extension_row(extension_rows, "adobe-analytics")
        if target is None:
            return None

        settings = self._parse_extension_settings(target)
        if not adobe_analytics_settings_need_link_internal_filters(settings):
            return None

        tracker = dict(settings.get("trackerProperties") or {})
        tracker["linkInternalFilters"] = merge_link_internal_filters(
            str(tracker.get("linkInternalFilters") or "")
        )
        if "trackExternalLinks" not in tracker:
            tracker["trackExternalLinks"] = True
        settings["trackerProperties"] = tracker

        ext_id = str(target.get("id") or "").strip()
        if not ext_id:
            return None
        patched = await self._patch_extension_settings(
            access_token,
            credentials,
            ext_id,
            settings,
            log_label="Adobe Analytics linkInternalFilters",
        )
        if not patched:
            return None
        logger.info(
            "Updated Adobe Analytics extension %s linkInternalFilters for heal "
            "(exclude tel:/wa.me from automatic exit links).",
            ext_id,
        )
        return ext_id

    async def _ensure_client_data_layer_extension_name(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_rows: List[Dict[str, Any]],
        data_layer_name: str,
    ) -> Optional[str]:
        """
        Point the Adobe Client Data Layer extension at the site-observed data layer global.

        Rules trigger on gcoe datalayer-push events, which only fire for pushes into the
        extension's configured dataLayerName. When the audited site pushes into a
        different global (e.g. window.dataLayer), heal rules never fire and no beacons
        are sent. Returns the patched extension id, or None when nothing was changed.
        """
        target_name = str(data_layer_name or "").strip()
        if not target_name:
            return None
        target = self._find_property_extension_row(extension_rows, "client-data-layer")
        if target is None:
            return None

        settings = self._parse_extension_settings(target)
        if not client_data_layer_settings_need_data_layer_name(settings, target_name):
            return None

        previous_name = str(
            settings.get("dataLayerName") or DEFAULT_ADOBE_CLIENT_DATA_LAYER_NAME
        )
        settings["dataLayerName"] = target_name
        settings.setdefault("injectLibrary", True)

        ext_id = str(target.get("id") or "").strip()
        if not ext_id:
            return None
        patched = await self._patch_extension_settings(
            access_token,
            credentials,
            ext_id,
            settings,
            log_label="Adobe Client Data Layer dataLayerName",
        )
        if not patched:
            return None
        logger.info(
            "Updated Adobe Client Data Layer extension %s dataLayerName %s -> %s "
            "(match site-observed data layer pushes).",
            ext_id,
            previous_name,
            target_name,
        )
        return ext_id

    async def create_extensions(self, access_token: str, credentials: AdobeCredentials, 
                              property_id: str, report_suite_dev: str = None, 
                              report_suite_staging: str = None, 
                              report_suite_prod: str = None) -> List[Dict[str, Any]]:
        """Create required extensions (legacy entry point; prefer ensure_required_launch_extensions)."""
        skip_adobe_analytics = not (
            (report_suite_dev or "").strip()
            or (report_suite_staging or "").strip()
            or (report_suite_prod or "").strip()
        )
        _, created_extensions = await self.ensure_required_launch_extensions(
            access_token,
            credentials,
            property_id,
            report_suite_dev,
            report_suite_staging,
            report_suite_prod,
            skip_adobe_analytics=skip_adobe_analytics,
        )
        return created_extensions

    def _reactor_request_headers(
        self, access_token: str, credentials: AdobeCredentials, *, include_content_type: bool = False
    ) -> Dict[str, str]:
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": (credentials.api_key or "").strip(),
            "X-Gw-Ims-Org-Id": (credentials.ims_org or "").strip(),
        }
        if include_content_type:
            headers["Content-Type"] = "application/vnd.api+json"
        return headers

    async def _reactor_request(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """Issue a Reactor API request with retry on 429/5xx and network timeouts."""
        from core.platform.launch.reactor_client import reactor_request_with_retry

        return await reactor_request_with_retry(
            client,
            method,
            url,
            headers=headers,
            **kwargs,
        )

    async def list_reactor_companies(
        self, access_token: str, credentials: AdobeCredentials
    ) -> List[Dict[str, Any]]:
        """List Launch companies visible to the configured technical account."""
        url = f"{self.base_url}/companies"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(client, "GET", url, headers=headers)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail("Failed to list Adobe Launch companies", response),
            )
        payload = response.json() if response.text else {}
        rows = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
        if isinstance(rows, dict) and rows.get("id"):
            return [rows]
        return []

    def resolve_company_for_credentials(
        self,
        companies: List[Dict[str, Any]],
        credentials: AdobeCredentials,
    ) -> str:
        """Return the configured company id when it matches the saved IMS organization."""
        configured_company = (credentials.company_id or "").strip()
        configured_org = _normalize_reactor_org_id(credentials.ims_org)
        if not configured_company:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Company ID is required to access Adobe Launch. "
                    "Open Auto-Tag configuration, enter Company ID, save, and retry."
                ),
            )

        company_by_id = {
            str(row.get("id") or "").strip(): row
            for row in companies
            if isinstance(row, dict) and str(row.get("id") or "").strip()
        }
        selected = company_by_id.get(configured_company)
        if selected and (
            not configured_org
            or _company_row_org_id(selected) == configured_org
            or not _company_row_org_id(selected)
        ):
            return configured_company

        org_matches = [
            row
            for row in companies
            if isinstance(row, dict)
            and configured_org
            and _company_row_org_id(row) == configured_org
        ]
        if len(org_matches) == 1:
            matched_id = str(org_matches[0].get("id") or "").strip()
            if matched_id and matched_id != configured_company:
                raise HTTPException(status_code=400, detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL)

        if not companies:
            raise HTTPException(
                status_code=403,
                detail=REACTOR_NO_AVAILABLE_ORGS_DETAIL,
            )
        if configured_company not in company_by_id:
            raise HTTPException(status_code=404, detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL)
        raise HTTPException(status_code=400, detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL)

    async def fetch_launch_property_by_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> Dict[str, Any]:
        """Look up a Launch property directly by Reactor property id."""
        prop_id = normalize_launch_property_id(property_id)
        if not is_usable_launch_property_id(prop_id):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Adobe Launch property is not configured. Select an existing Launch property "
                    "in Auto-Tag configuration and save before deploying."
                ),
            )

        url = f"{self.base_url}/properties/{prop_id}"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail=LAUNCH_PROPERTY_NOT_FOUND_DETAIL)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail("Failed to load Adobe Launch property", response),
            )

        payload = response.json() if response.text else {}
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, dict) and str(data.get("id") or "").strip() == prop_id:
            return {"data": data}
        raise HTTPException(status_code=404, detail=LAUNCH_PROPERTY_NOT_FOUND_DETAIL)

    async def verify_launch_deploy_access(
        self,
        credentials: AdobeCredentials,
        *,
        property_id: Optional[str] = None,
        access_token: Optional[str] = None,
    ) -> str:
        """Authenticate and verify Launch company/property access using the deploy auth path."""
        validate_launch_reactor_credentials(credentials)
        token = (access_token or "").strip() or await self.authenticate(credentials)
        companies = await self.list_reactor_companies(token, credentials)
        company_id = self.resolve_company_for_credentials(companies, credentials)
        if property_id:
            property_result = await self.fetch_launch_property_by_id(
                token, credentials, property_id
            )
            property_row = (
                property_result.get("data")
                if isinstance(property_result.get("data"), dict)
                else {}
            )
            property_company_id = _property_company_id(property_row)
            if property_company_id and property_company_id != company_id:
                raise HTTPException(status_code=400, detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL)
        return token

    async def verify_launch_heal_publish_readiness(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> None:
        from core.heal.launch.deploy.verification import verify_launch_heal_publish_readiness

        await verify_launch_heal_publish_readiness(
            self, access_token, credentials, property_id
        )

    @staticmethod
    def _analytics_api_headers(
        access_token: str,
        credentials: AdobeCredentials,
        *,
        accept: str = MIME_APPLICATION_JSON,
    ) -> Dict[str, str]:
        return {
            "Accept": accept,
            "Authorization": f"Bearer {(access_token or '').strip()}",
            "x-api-key": (credentials.api_key or "").strip(),
            "x-gw-ims-org-id": (credentials.ims_org or "").strip(),
        }

    async def verify_analytics_report_suites_for_heal(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        report_suite_dev: Optional[str],
        report_suite_staging: Optional[str],
        report_suite_prod: Optional[str],
    ) -> None:
        """Verify configured RSIDs against the connected Launch property before Analytics heal deploy."""
        from core.platform.launch.integrity import (
            analytics_extension_present_in_rows,
            extract_launch_analytics_report_suite_accounts,
            validate_configured_report_suites_on_launch_property,
        )

        config_error = validate_report_suites_required_for_analytics_heal(
            report_suite_dev,
            report_suite_staging,
            report_suite_prod,
        )
        if config_error:
            raise HTTPException(status_code=400, detail=config_error)

        prop_id = normalize_launch_property_id(property_id)
        if not is_usable_launch_property_id(prop_id):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Adobe Launch property is not configured. Select an existing Launch property "
                    "in Auto-Tag configuration and save before Auto Heal."
                ),
            )

        extension_rows = await self.list_property_extensions(
            access_token,
            credentials,
            prop_id,
        )
        property_accounts = extract_launch_analytics_report_suite_accounts(extension_rows)
        alignment_error = validate_configured_report_suites_on_launch_property(
            report_suite_dev,
            report_suite_staging,
            report_suite_prod,
            property_accounts,
            analytics_extension_present=analytics_extension_present_in_rows(extension_rows),
        )
        if alignment_error:
            raise HTTPException(status_code=400, detail=alignment_error)

    async def _fetch_accessible_report_suite_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
    ) -> tuple[set[str], Optional[str]]:
        """Return report suite ids accessible to the connected IMS org via Analytics discovery."""
        api_key = (credentials.api_key or "").strip()
        if not api_key:
            return set(), (
                "Adobe Client ID (API key) is missing from Auto-Tag configuration. "
                "Open Auto-Tag Step 1, save credentials, and retry."
            )

        headers = self._analytics_api_headers(access_token, credentials)
        rsids: set[str] = set()
        async with httpx.AsyncClient(timeout=60.0) as client:
            discovery_response = await client.get(
                "https://analytics.adobe.io/discovery/me",
                headers=headers,
            )
            if discovery_response.status_code != 200:
                discovery_error = format_analytics_discovery_error(
                    discovery_response.status_code,
                    discovery_response.text,
                )
                logger.warning(
                    "Analytics discovery/me failed: %s",
                    discovery_response.text,
                )
                return set(), discovery_error

            discovery_payload = discovery_response.json() if discovery_response.text else {}
            companies = discovery_payload.get("companies") or []
            if not companies and isinstance(discovery_payload.get("company"), dict):
                companies = [discovery_payload["company"]]

            for company in companies:
                if not isinstance(company, dict):
                    continue
                global_company_id = str(
                    company.get("globalCompanyId") or company.get("id") or ""
                ).strip()
                if not global_company_id:
                    continue
                suites_response = await client.get(
                    f"https://analytics.adobe.io/api/{global_company_id}/collections/suites",
                    headers=headers,
                )
                if suites_response.status_code != 200:
                    logger.warning(
                        "Analytics suites list failed for company %s: %s",
                        global_company_id,
                        suites_response.text,
                    )
                    continue
                suites_payload = suites_response.json() if suites_response.text else {}
                suite_rows = suites_payload.get("content")
                if suite_rows is None and isinstance(suites_payload, list):
                    suite_rows = suites_payload
                if not isinstance(suite_rows, list):
                    suite_rows = []
                for suite in suite_rows:
                    if not isinstance(suite, dict):
                        continue
                    rsid = str(suite.get("rsid") or suite.get("id") or "").strip()
                    if rsid:
                        rsids.add(rsid)
        return rsids, None

    async def iter_company_properties(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        company_id: str,
    ):
        """Yield Launch property rows from the company-scoped Reactor list (paginated)."""
        cid = (company_id or "").strip()
        if not cid:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Company ID is required to list Adobe Launch properties. "
                    "Open Auto-Tag configuration, enter Company ID, save, and retry."
                ),
            )

        list_url = f"{self.base_url}/companies/{cid}/properties"
        headers = self._reactor_request_headers(access_token, credentials)
        next_url: Optional[str] = None
        page_num = 0

        async with httpx.AsyncClient(timeout=120.0) as client:
            while page_num < 80:
                page_num += 1
                if next_url:
                    response = await client.get(next_url, headers=headers)
                else:
                    response = await client.get(
                        list_url,
                        headers=headers,
                        params={PARAM_PAGE_NUMBER: 1, PARAM_PAGE_SIZE: 100},
                    )

                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            "Failed to list Adobe Launch properties", response
                        ),
                    )

                payload = response.json() if response.text else {}
                chunk = payload.get("data") if isinstance(payload, dict) else None
                if isinstance(chunk, list):
                    for item in chunk:
                        if isinstance(item, dict):
                            yield item
                elif isinstance(chunk, dict) and chunk.get("id"):
                    yield chunk

                links_obj = payload.get("links") if isinstance(payload, dict) else None
                next_url = None
                if isinstance(links_obj, dict):
                    nxt = links_obj.get("next")
                    if isinstance(nxt, str) and nxt.strip():
                        next_url = nxt.strip()
                if not next_url:
                    return

    async def get_launch_property(
        self, access_token: str, credentials: AdobeCredentials, property_id: str
    ) -> Dict[str, Any]:
        """Resolve a connected Launch property by id and validate company/org mapping."""
        companies = await self.list_reactor_companies(access_token, credentials)
        company_id = self.resolve_company_for_credentials(companies, credentials)
        property_result = await self.fetch_launch_property_by_id(
            access_token, credentials, property_id
        )
        property_row = (
            property_result.get("data")
            if isinstance(property_result.get("data"), dict)
            else {}
        )
        property_company_id = _property_company_id(property_row)
        if property_company_id and property_company_id != company_id:
            logger.error(
                "Launch property %s belongs to company %s, configured company is %s",
                normalize_launch_property_id(property_id),
                property_company_id,
                company_id,
            )
            raise HTTPException(status_code=400, detail=REACTOR_COMPANY_ORG_MISMATCH_DETAIL)
        return property_result

    async def list_property_extensions(self, access_token: str, credentials: AdobeCredentials,
                                       property_id: str) -> List[Dict[str, Any]]:
        """List all extensions installed on a property."""
        prop_id = normalize_launch_property_id(property_id)
        if not is_usable_launch_property_id(prop_id):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Adobe Launch property is not configured. Select an existing Launch property "
                    "in Auto-Tag configuration and save before deploying."
                ),
            )
        url = f"{self.base_url}/properties/{prop_id}/extensions"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, headers=headers)
            if response.status_code == 404:
                raise HTTPException(status_code=404, detail=LAUNCH_PROPERTY_NOT_FOUND_DETAIL)
            if response.status_code != 200:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=_reactor_error_detail("Failed to list Launch extensions", response),
                )
            data = response.json()
            return data.get("data") or []
    
    async def get_core_extension(self, access_token: str, credentials: AdobeCredentials, 
                                property_id: str) -> Dict[str, Any]:
        """Get core extension ID (usually pre-installed)"""
        extensions = await self.list_property_extensions(access_token, credentials, property_id)
        for extension in extensions:
            if extension.get("attributes", {}).get("name") == "core":
                return extension
        return await self.create_core_extension(access_token, credentials, property_id)
    
    async def create_core_extension(self, access_token: str, credentials: AdobeCredentials,
                                   property_id: str) -> Dict[str, Any]:
        """Create core extension if not exists"""
        url = f"{self.base_url}/properties/{property_id}/extensions"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        payload = {
            "data": {
                "type": "extensions",
                "attributes": {
                    "delegate_descriptor_id": "core::extensionConfiguration::config",
                    "revision": False,
                    "settings": json.dumps({})
                },
                "relationships": {
                    "extension_package": {
                        "data": {
                            "id": "EP75db2452065b44e2b8c73d8f0b2abfc6",  # Core extension package ID
                            "type": "extension_packages"
                        }
                    }
                }
            }
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            
            if response.status_code in [200, 201]:
                return response.json().get("data", {})  # Return full data object
            
            return {}
    
    async def find_property_resource_by_name(
        self,
        client: httpx.AsyncClient,
        headers: Dict[str, str],
        property_id: str,
        resource_type: str,
        name: str,
    ) -> Optional[Dict[str, Any]]:
        """Look up a Launch rule or data element on a property by exact name."""
        target_name = str(name or "").strip()
        if not target_name:
            return None
        response = await self._reactor_request(
            client,
            "GET",
            f"{self.base_url}/properties/{property_id}/{resource_type}",
            headers=headers,
            params={"filter[name]": target_name},
        )
        if response.status_code != 200:
            return None
        for item in response.json().get("data") or []:
            if not isinstance(item, dict):
                continue
            attrs = item.get("attributes") or {}
            if str(attrs.get("name") or "").strip() == target_name:
                return item
        return None

    async def property_has_global_pageload_rule(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> bool:
        """Return True when the property already has a pageload baseline rule."""
        from core.platform.launch.pageload_baseline import (
            components_include_page_send_beacon,
        )

        headers = self._reactor_request_headers(access_token, credentials)
        rules: List[Dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=60.0) as client:
            page_number = 1
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    f"{self.base_url}/properties/{property_id}/rules",
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code != 200:
                    return False
                payload = response.json()
                batch = payload.get("data") or []
                rules.extend(item for item in batch if isinstance(item, dict))
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break

        # Only a real page Send Beacon counts. Named "global page" rules without
        # a beacon must not skip global creation (that caused Omnibug-empty heals).
        for rule in rules:
            rule_id = str(rule.get("id") or "").strip()
            if not rule_id:
                continue
            components = await self.list_launch_rule_components(
                access_token,
                credentials,
                rule_id,
            )
            if components_include_page_send_beacon(components):
                return True

        return False

    async def create_data_elements(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        client_data_id: str,
        data_elements: List[Dict[str, Any]],
        *,
        reuse_existing: bool = False,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Create or update data elements on a Launch property."""
        from core.heal.launch.deploy.data_elements import create_data_elements as heal_create_data_elements

        return await heal_create_data_elements(
            self,
            access_token,
            credentials,
            property_id,
            client_data_id,
            data_elements,
            reuse_existing=reuse_existing,
            deploy_manifest=deploy_manifest,
        )
    
    async def refresh_rule_components(
        self,
        client: httpx.AsyncClient,
        component_url: str,
        headers: Dict[str, str],
        rule: Dict[str, Any],
        rule_id: str,
        extension_ids: Dict[str, str],
        data_elements_map: Dict[str, str],
        domain: str,
        client_data_layer_key: str = "client-data-layer",
        *,
        global_page_beacon_exists: bool = True,
    ) -> None:
        """Module 9 — replace rule components safely."""
        from core.heal.launch.deploy.rules import refresh_rule_components as heal_refresh_rule_components

        await heal_refresh_rule_components(
            self,
            client,
            component_url,
            headers,
            rule,
            rule_id,
            extension_ids,
            data_elements_map,
            domain,
            client_data_layer_key,
            global_page_beacon_exists=global_page_beacon_exists,
        )

    async def _heal_update_existing_rule(
        self,
        client: httpx.AsyncClient,
        component_url: str,
        headers: Dict[str, str],
        rule: Dict[str, Any],
        existing_rule: Dict[str, Any],
        extension_ids: Dict[str, str],
        data_elements_map: Dict[str, str],
        domain: str,
        *,
        client_data_layer_key: str = "client-data-layer",
        global_page_beacon_exists: bool = True,
        deploy_manifest: Optional[Dict[str, Any]] = None,
        record_rule: Optional[Any] = None,
        record_manifest_components: Optional[Any] = None,
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.rules import heal_update_existing_rule

        return await heal_update_existing_rule(
            self,
            client,
            component_url,
            headers,
            rule,
            existing_rule,
            extension_ids,
            data_elements_map,
            domain,
            client_data_layer_key=client_data_layer_key,
            global_page_beacon_exists=global_page_beacon_exists,
            deploy_manifest=deploy_manifest,
            record_rule=record_rule,
            record_manifest_components=record_manifest_components,
        )

    async def create_rules(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        extension_ids: Dict[str, str],
        rules: List[Dict[str, Any]],
        domain: str,
        data_elements_map: Dict[str, str],
        skip_global_rule_creation: bool = False,
        *,
        global_page_beacon_exists: bool = True,
        reuse_existing: bool = False,
        deploy_manifest: Optional[Dict[str, Any]] = None,
        fail_on_rule_error: bool = False,
    ) -> List[Dict[str, Any]]:
        """Create rules in Adobe Launch"""
        from core.heal.launch.deploy.rules import create_rules as heal_create_rules

        return await heal_create_rules(
            self,
            access_token,
            credentials,
            property_id,
            extension_ids,
            rules,
            domain,
            data_elements_map,
            skip_global_rule_creation=skip_global_rule_creation,
            global_page_beacon_exists=global_page_beacon_exists,
            reuse_existing=reuse_existing,
            deploy_manifest=deploy_manifest,
            fail_on_rule_error=fail_on_rule_error,
        )

    async def create_rule_components(self, client: httpx.AsyncClient, url: str, headers: Dict[str, str],
                                   rule: Dict[str, Any], rule_id: str,
                                   extension_ids: Dict[str, str], data_elements_map: Dict[str, str],
                                   domain: str = "demo.xerago.com", client_data_layer_key: str = "client-data-layer",
                                   *, global_page_beacon_exists: bool = True):
        """Create rule components (events, conditions, actions) with proper order."""
        logger.info(
            "Building rule components for '%s' (trigger_type=%s, beacon_type=%s)",
            rule.get("name"),
            rule.get("trigger_type"),
            rule.get("beacon_type"),
        )

        component_payloads = build_rule_component_payloads(
            rule,
            rule_id,
            extension_ids,
            data_elements_map,
            client_data_layer_key=client_data_layer_key,
            global_page_beacon_exists=global_page_beacon_exists,
        )

        for payload in component_payloads:
            component_name = (
                (payload.get("data") or {}).get("attributes") or {}
            ).get("name", "component")
            response = await self._reactor_request(
                client, "POST", url, json=payload, headers=headers
            )
            if response.status_code not in [200, 201]:
                raise ValueError(
                    f"Failed to create {component_name} for rule {rule['name']}: {response.text}"
                )

        logger.info(f"Successfully created all components for rule: {rule['name']}")

    async def verify_heal_rules_send_beacon_components(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        rule_intents: List[Dict[str, Any]],
        rule_results: List[Dict[str, Any]],
        *,
        global_page_beacon_exists: bool = True,
    ) -> Dict[str, Any]:
        """Module 7 — confirm heal rules include Send Beacon in Reactor when required."""
        from core.heal.launch.deploy.rules import verify_heal_rules_send_beacon_components

        return await verify_heal_rules_send_beacon_components(
            self,
            access_token,
            credentials,
            rule_intents,
            rule_results,
            global_page_beacon_exists=global_page_beacon_exists,
        )

    async def list_property_environments(
        self, access_token: str, credentials: AdobeCredentials, property_id: str
    ) -> List[Dict[str, Any]]:
        """List environments for an existing Launch property."""
        url = f"{self.base_url}/properties/{property_id}/environments"
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
            if response.status_code != 200:
                logger.warning(
                    "Failed to list environments for property %s: %s",
                    property_id,
                    response.text,
                )
                return []
            payload = response.json()
            data = payload.get("data") or []
            environments: List[Dict[str, Any]] = []
            for item in data:
                env_id = item.get("id")
                if not env_id:
                    continue
                detail_response = await client.get(
                    f"{self.base_url}/environments/{env_id}", headers=headers
                )
                if detail_response.status_code == 200:
                    environments.append(detail_response.json())
                else:
                    environments.append({"data": item})
            return environments

    async def create_environments(self, access_token: str, credentials: AdobeCredentials,
                                property_id: str) -> List[Dict[str, Any]]:
        """Create development, staging, and production environments and fetch complete details"""
        # First create host
        host_url = f"{self.base_url}/properties/{property_id}/hosts"
        env_url = f"{self.base_url}/properties/{property_id}/environments"
        
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org
        }
        
        # Create host
        host_payload = {
            "data": {
                "attributes": {
                    "name": "Managed by Adobe",
                    "type_of": "akamai"
                },
                "type": "hosts"
            }
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            host_response = await client.post(host_url, json=host_payload, headers=headers)
            
            if host_response.status_code not in [200, 201]:
                raise HTTPException(status_code=400, detail=f"Host creation failed: {host_response.text}")
            
            host_id = host_response.json()["data"]["id"]
            
            # Create environments
            environments = ["development", "staging", "production"]
            created_envs = []
            
            for env_stage in environments:
                env_payload = {
                    "data": {
                        "attributes": {
                            "name": env_stage.title(),
                            "stage": env_stage
                        },
                        "relationships": {
                            "host": {
                                "data": {
                                    "id": host_id,
                                    "type": "hosts"
                                }
                            }
                        },
                        "type": "environments"
                    }
                }
                
                env_response = await client.post(env_url, json=env_payload, headers=headers)
                
                if env_response.status_code in [200, 201]:
                    env_creation_data = env_response.json()
                    env_id = env_creation_data["data"]["id"]
                    
                    # Fetch complete environment details including meta.script_sources
                    try:
                        detail_response = await client.get(f"{self.base_url}/environments/{env_id}", headers=headers)
                        if detail_response.status_code == 200:
                            complete_env_data = detail_response.json()
                            created_envs.append(complete_env_data)
                            logger.info(f" Environment {env_stage} created and details fetched with ID: {env_id}")
                        else:
                            # Fallback to creation response if details fetch fails
                            created_envs.append(env_creation_data)
                            logger.warning(f"⚠️ Environment {env_stage} created but details fetch failed: {detail_response.text}")
                    except Exception as e:
                        # Fallback to creation response if details fetch fails
                        created_envs.append(env_creation_data)
                        logger.warning(f"⚠️ Environment {env_stage} created but details fetch error: {str(e)}")
                else:
                    logger.error(f"❌ Failed to create {env_stage} environment: {env_response.text}")
            
            return created_envs
    
    async def create_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        library_name: str,
    ) -> Dict[str, Any]:
        """Create an Adobe Launch library in the development publishing state (name only)."""
        url = f"{self.base_url}/properties/{property_id}/libraries"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {
            "data": {
                "attributes": {"name": library_name},
                "type": "libraries",
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(client, "POST", url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            logger.error("Failed to create library %s: %s", library_name, response.text)
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(f"Library creation failed for {library_name}", response),
            )
        library_data = response.json()
        library_id = str((library_data.get("data") or {}).get("id") or "")
        logger.info("Launch library '%s' created with ID %s", library_name, library_id)
        return library_data

    async def list_property_dirty_resource_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> Dict[str, List[str]]:
        """List unpublished Launch resource ids (dirty=true) for a property."""
        headers = self._reactor_request_headers(access_token, credentials)
        collected: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
        async with httpx.AsyncClient(timeout=60.0) as client:
            for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES:
                page_number = 1
                while True:
                    response = await client.get(
                        f"{self.base_url}/properties/{property_id}/{resource_type}",
                        headers=headers,
                        params={
                            "filter[dirty]": "true",
                            PARAM_PAGE_NUMBER: page_number,
                            PARAM_PAGE_SIZE: 100,
                        },
                    )
                    if response.status_code != 200:
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=_reactor_error_detail(
                                f"Failed to list dirty Launch {resource_type}",
                                response,
                            ),
                        )
                    payload = response.json()
                    for item in payload.get("data") or []:
                        if not isinstance(item, dict):
                            continue
                        resource_id = str(item.get("id") or "").strip()
                        if resource_id:
                            collected[resource_type].append(resource_id)
                    pagination = (payload.get("meta") or {}).get("pagination") or {}
                    next_page = pagination.get("next_page")
                    if next_page in (None, ""):
                        break
                    if isinstance(next_page, int):
                        page_number = next_page
                    elif isinstance(next_page, str) and next_page.isdigit():
                        page_number = int(next_page)
                    else:
                        break
        return collected

    async def get_launch_resource(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> Dict[str, Any]:
        """Fetch a Launch rule, data element, or extension by id."""
        resource_id = str(resource_id or "").strip()
        if not resource_id:
            raise HTTPException(status_code=400, detail=f"Launch {resource_type} id is required.")
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(client, "GET", url, headers=headers)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail(
                    f"Failed to look up Launch {resource_type} {resource_id}",
                    response,
                ),
            )
        return response.json()

    async def list_launch_resource_revisions(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> List[Dict[str, Any]]:
        """List revision snapshots for a Launch resource working copy."""
        resource_id = str(resource_id or "").strip()
        if not resource_id:
            return []
        url = f"{self.base_url}/{resource_type}/{resource_id}/revisions"
        headers = self._reactor_request_headers(access_token, credentials)
        revisions: List[Dict[str, Any]] = []
        page_number = 1
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    url,
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            f"Failed to list revisions for Launch {resource_type} {resource_id}",
                            response,
                        ),
                    )
                payload = response.json()
                for item in payload.get("data") or []:
                    if isinstance(item, dict):
                        revisions.append(item)
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break
        return revisions

    async def _wait_for_library_ready_revision_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        head_id: str,
        *,
        patched_revision_id: str = "",
        prior_revision_id: str = "",
        min_revision_number: int = -1,
    ) -> str:
        """Poll Reactor until a revise snapshot is visible and library-ready."""
        head_id = str(head_id or "").strip()
        if not head_id:
            return ""
        return await wait_for_launch_library_ready_revision(
            lambda: self.list_launch_resource_revisions(
                access_token,
                credentials,
                resource_type,
                head_id,
            ),
            patched_revision_id=patched_revision_id,
            prior_revision_id=prior_revision_id,
            min_revision_number=min_revision_number,
        )

    async def _patch_launch_resource_revision(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
        attributes: Dict[str, Any],
        resource_name: str,
        *,
        force_enabled: bool = True,
    ) -> str:
        """Create a new Launch revision snapshot from the working copy."""
        revise_attributes = revision_attributes_for_launch_resource(resource_type, attributes)
        if resource_type == "rules":
            if "name" not in revise_attributes and resource_name:
                revise_attributes["name"] = resource_name
            # Heal publish always forces enabled=True so dirty-toggle / Adobe defaults
            # cannot bake a disabled rule into the library. Rollback co-publish passes
            # force_enabled=False so the disabled revision is preserved.
            revise_attributes["enabled"] = bool(force_enabled)
        elif resource_type == "data_elements":
            if "name" not in revise_attributes and resource_name:
                revise_attributes["name"] = resource_name
            revise_attributes["enabled"] = bool(force_enabled)

        if not revise_attributes:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch {resource_type} '{resource_name or resource_id}' has unpublished changes "
                    "but no revisable attributes were returned by Reactor."
                ),
            )

        url = f"{self.base_url}/{resource_type}/{resource_id}"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        patch_payload = {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": revise_attributes,
                "meta": {"action": "revise"},
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(
                client,
                "PATCH",
                url,
                json=patch_payload,
                headers=headers,
            )
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to revise Launch {resource_type} '{resource_name or resource_id}'",
                    response,
                ),
            )
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        revised_id = str((payload.get("data") or {}).get("id") or "").strip()
        return revised_id

    async def _patch_launch_resource_attributes(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
        attributes: Dict[str, Any],
        *,
        resource_name: str = "",
    ) -> None:
        """PATCH Launch resource attributes without creating a revision snapshot."""
        if not attributes:
            return
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        patch_payload = {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": attributes,
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(
                client,
                "PATCH",
                url,
                json=patch_payload,
                headers=headers,
            )
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to update Launch {resource_type} '{resource_name or resource_id}'",
                    response,
                ),
            )

    async def _ensure_launch_extension_dirty_for_bump(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        head_id: str,
        head_attrs: Dict[str, Any],
        *,
        resource_name: str = "",
    ) -> None:
        """
        Mark a clean extension working copy dirty so Reactor can allocate a revision snapshot.

        Reactor ignores revise requests on clean extension heads that already have revision
        history, which breaks co-publish when a new rule revision depends on an extension
        revision that is already environment-upstream.
        """
        if head_attrs.get("dirty") is True:
            return
        enabled = bool(head_attrs.get("enabled", True))
        await self._patch_launch_resource_attributes(
            access_token,
            credentials,
            "extensions",
            head_id,
            {"enabled": not enabled},
            resource_name=resource_name,
        )
        await self._patch_launch_resource_attributes(
            access_token,
            credentials,
            "extensions",
            head_id,
            {"enabled": enabled},
            resource_name=resource_name,
        )

    async def _ensure_launch_resource_dirty_for_revision(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        head_id: str,
        head_attrs: Dict[str, Any],
        *,
        resource_name: str = "",
        force_enabled: bool = True,
    ) -> None:
        """
        Mark a clean rule or data element working copy dirty so Reactor allocates a fresh
        revision snapshot for library co-publish.

        Reusing an existing revision id leaves data elements bound to an older extension
        revision graph, which fails builds with "relies on a revision of the extension".
        """
        if resource_type not in {"rules", "data_elements"}:
            return
        if head_attrs.get("dirty") is True:
            return
        # Flip enabled so the working copy is dirty, then land on the desired
        # enabled state. Heal defaults to enabled=True; rollback co-publish uses
        # force_enabled=False so disable-and-publish stays disabled.
        desired_enabled = bool(force_enabled)
        await self._patch_launch_resource_attributes(
            access_token,
            credentials,
            resource_type,
            head_id,
            {"enabled": not desired_enabled},
            resource_name=resource_name,
        )
        await self._patch_launch_resource_attributes(
            access_token,
            credentials,
            resource_type,
            head_id,
            {"enabled": desired_enabled},
            resource_name=resource_name,
        )

    async def revise_launch_resource(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> str:
        """Return the library-ready revision id for a Launch resource."""
        resource_payload = await self.get_launch_resource(
            access_token, credentials, resource_type, resource_id
        )
        resource_data = resource_payload.get("data") or {}
        current_id = str(resource_data.get("id") or "").strip()
        head_id = launch_resource_origin_id(resource_data)
        if is_launch_resource_library_ready(resource_data) and current_id == head_id:
            head_attrs = resource_data.get("attributes") or {}
            if head_attrs.get("dirty") is not True:
                revisions = await self.list_launch_resource_revisions(
                    access_token, credentials, resource_type, head_id
                )
                latest_revision_id = select_latest_launch_revision_id(revisions)
                if latest_revision_id:
                    return latest_revision_id
            return current_id

        if current_id != head_id:
            head_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, head_id
            )
        else:
            head_payload = resource_payload
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()

        revisions = await self.list_launch_resource_revisions(
            access_token, credentials, resource_type, head_id
        )
        head_is_dirty = head_attrs.get("dirty") is True
        latest_revision_id = select_latest_launch_revision_id(revisions)
        if not head_is_dirty and latest_revision_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch {resource_type} '{resource_name or head_id}' has no unpublished "
                    "changes to include in a library."
                ),
            )

        prior_revision_id = latest_revision_id or ""
        prior_revision_number = (
            launch_revision_number_for_id(revisions, prior_revision_id)
            if prior_revision_id
            else -1
        )
        patched_revision_id = await self._patch_launch_resource_revision(
            access_token,
            credentials,
            resource_type,
            head_id,
            head_attrs,
            resource_name,
        )
        library_revision_id = await self._wait_for_library_ready_revision_id(
            access_token,
            credentials,
            resource_type,
            head_id,
            patched_revision_id=patched_revision_id,
            prior_revision_id=prior_revision_id,
            min_revision_number=prior_revision_number,
        )
        if not library_revision_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch {resource_type} '{resource_name or head_id}' was revised but Reactor "
                    "did not return a library-ready revision snapshot."
                ),
            )
        logger.info(
            "Resolved Launch %s '%s' revision %s for library publish (head %s)",
            resource_type,
            resource_name or head_id,
            library_revision_id,
            head_id,
        )
        return library_revision_id

    async def revise_launch_resource_for_co_publish(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
        *,
        force_enabled: bool = True,
    ) -> str:
        """
        Always allocate a fresh library-ready revision for co-publish.

        Unlike revise_launch_resource(), never reuses an existing revision snapshot on a
        clean working copy — required so data elements bind to the extension revision
        scheduled in the same library build.

        ``force_enabled=False`` is for rollback: keep the disabled revision after
        extension co-publish reconcile instead of re-enabling heal rules.
        """
        resource_type = str(resource_type or "").strip()
        resource_id = str(resource_id or "").strip()
        if resource_type not in {"rules", "data_elements"}:
            return await self.revise_launch_resource(
                access_token, credentials, resource_type, resource_id
            )

        resource_payload = await self.get_launch_resource(
            access_token, credentials, resource_type, resource_id
        )
        resource_data = resource_payload.get("data") or {}
        head_id = launch_resource_origin_id(resource_data)
        head_payload = resource_payload
        if head_id != str(resource_data.get("id") or "").strip():
            head_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, head_id
            )
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()

        revisions = await self.list_launch_resource_revisions(
            access_token, credentials, resource_type, head_id
        )
        prior_revision_id = select_latest_launch_revision_id(revisions) or ""
        prior_revision_number = (
            launch_revision_number_for_id(revisions, prior_revision_id)
            if prior_revision_id
            else -1
        )
        if not head_attrs.get("dirty") and revisions:
            await self._ensure_launch_resource_dirty_for_revision(
                access_token,
                credentials,
                resource_type,
                head_id,
                head_attrs,
                resource_name=resource_name,
                force_enabled=force_enabled,
            )
            head_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, head_id
            )
            head_data = head_payload.get("data") or {}
            head_attrs = head_data.get("attributes") or {}

        patched_revision_id = await self._patch_launch_resource_revision(
            access_token,
            credentials,
            resource_type,
            head_id,
            head_attrs,
            resource_name,
            force_enabled=force_enabled,
        )
        library_revision_id = await self._wait_for_library_ready_revision_id(
            access_token,
            credentials,
            resource_type,
            head_id,
            patched_revision_id=patched_revision_id,
            prior_revision_id=prior_revision_id,
            min_revision_number=prior_revision_number,
        )
        if not library_revision_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch {resource_type} '{resource_name or head_id}' was revised for "
                    "co-publish but Reactor did not return a library-ready revision snapshot."
                ),
            )
        logger.info(
            "Resolved fresh co-publish Launch %s '%s' revision %s (head %s)",
            resource_type,
            resource_name or head_id,
            library_revision_id,
            head_id,
        )
        return library_revision_id

    async def _schedule_extension_revision_for_co_publish(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        head_id: str,
        revision_id: str,
        *,
        resource_name: str = "",
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
    ) -> str:
        """
        Return a non-empty extension revision id for library co-publish.

        Always bumps when the latest snapshot is inherited upstream so dependent rule and
        data element revisions are built against an explicit extension revision in the
        same library graph.
        """
        head_id = str(head_id or "").strip()
        revision_id = str(revision_id or "").strip()
        if not head_id or not revision_id:
            return ""
        upstream_revision_ids = environment_upstream_extension_revision_ids or set()
        if revision_id in upstream_revision_ids:
            logger.info(
                "Launch extension co-publish bump (captured environment baseline): "
                "head=%s revision=%s name='%s' environment=%s",
                head_id,
                revision_id,
                resource_name or head_id,
                target_build_environment_id,
            )
        else:
            logger.info(
                "Launch extension co-publish bump: head=%s revision=%s name='%s'",
                head_id,
                revision_id,
                resource_name or head_id,
            )
        return await self._bump_launch_extension_revision_snapshot(
            access_token,
            credentials,
            head_id,
            prior_revision_id=revision_id,
        )

    async def _reconcile_co_publish_dependent_resource_revisions(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        prepared: Dict[str, List[str]],
        *,
        bumped_extension_heads: AbstractSet[str],
        copublish_session: Optional[LaunchCoPublishSession] = None,
        force_enabled: bool = True,
    ) -> Dict[str, List[str]]:
        """Re-revise rules and data elements after extension bumps so dependencies align."""
        if not bumped_extension_heads:
            return prepared

        async def _resource_needs_reconcile(resource_type: str, resource_id: str) -> bool:
            resource_id = str(resource_id or "").strip()
            if not resource_id:
                return False
            resource_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, resource_id
            )
            extension_ref = launch_resource_extension_id(
                resource_payload.get("data") or {}
            )
            if extension_ref and extension_ref in bumped_extension_heads:
                return True
            if resource_type != "rules":
                return False
            for component in await self.list_launch_rule_components(
                access_token, credentials, resource_id
            ):
                component_extension = launch_resource_extension_id(component)
                if component_extension in bumped_extension_heads:
                    return True
            return False

        async def _reconcile_one(resource_type: str, resource_id: str) -> tuple[str, str]:
            resource_id = str(resource_id or "").strip()
            needs_refresh = await _resource_needs_reconcile(resource_type, resource_id)
            if not needs_refresh:
                return resource_type, resource_id
            refreshed_id = await self.revise_launch_resource_for_co_publish(
                access_token,
                credentials,
                resource_type,
                resource_id,
                force_enabled=force_enabled,
            )
            if copublish_session is not None:
                head_payload = await self.get_launch_resource(
                    access_token, credentials, resource_type, resource_id
                )
                head_id = launch_resource_origin_id(
                    (head_payload.get("data") or {})
                )
                copublish_session.record_resource_revision(
                    resource_type, head_id, refreshed_id
                )
            return resource_type, refreshed_id

        reconcile_tasks: List[Awaitable[tuple[str, str]]] = []
        for resource_type in ("rules", "data_elements"):
            for resource_id in prepared.get(resource_type) or []:
                if str(resource_id or "").strip():
                    reconcile_tasks.append(_reconcile_one(resource_type, str(resource_id)))

        reconciled: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
        if reconcile_tasks:
            reconcile_results = await gather_with_concurrency_limit(reconcile_tasks)
            for resource_type, revision_id in reconcile_results:
                reconciled[resource_type].append(revision_id)
        reconciled["extensions"] = list(prepared.get("extensions") or [])
        return reconciled

    async def _launch_resource_existing_revisions_if_needed(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        head_id: str,
        head_attrs: Dict[str, Any],
    ) -> Optional[List[Dict[str, Any]]]:
        """Load revision snapshots when a clean working copy may already be published."""
        if head_attrs.get("dirty") is True:
            return None
        try:
            head_revision_number = int(head_attrs.get("revision_number") or 0)
        except (TypeError, ValueError):
            head_revision_number = 0
        if head_revision_number != 0:
            return None
        return await self.list_launch_resource_revisions(
            access_token,
            credentials,
            resource_type,
            head_id,
        )

    async def resolve_launch_library_revision_id(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> str:
        """
        Return the revision id to add to a Launch library.

        Always resolves through the resource working copy and selects the highest
        non-dirty revision_number from Reactor. Creates a new revision snapshot
        first when the working copy still has unpublished changes.
        """
        resource_payload = await self.get_launch_resource(
            access_token, credentials, resource_type, resource_id
        )
        resource_data = resource_payload.get("data") or {}

        head_id = launch_resource_origin_id(resource_data)
        if str(resource_data.get("id") or "").strip() != head_id:
            head_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, head_id
            )
            head_data = head_payload.get("data") or {}
        else:
            head_data = resource_data
        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()
        existing_revisions = await self._launch_resource_existing_revisions_if_needed(
            access_token,
            credentials,
            resource_type,
            head_id,
            head_attrs,
        )

        publish_state = describe_launch_resource_publish_state(
            head_data,
            existing_revisions=existing_revisions,
        )
        prior_revision_id = str(publish_state.get("latest_revision_id") or "").strip()
        prior_revision_number = (
            launch_revision_number_for_id(existing_revisions or [], prior_revision_id)
            if prior_revision_id
            else -1
        )
        patched_revision_id = ""
        if publish_state["pending_publish_changes"]:
            logger.info(
                "Launch %s '%s' (%s) needs a new revision before library publish: %s",
                resource_type,
                resource_name or head_id,
                head_id,
                publish_state,
            )
            patched_revision_id = await self._patch_launch_resource_revision(
                access_token,
                credentials,
                resource_type,
                head_id,
                head_attrs,
                resource_name,
            )
            library_revision_id = await self._wait_for_library_ready_revision_id(
                access_token,
                credentials,
                resource_type,
                head_id,
                patched_revision_id=patched_revision_id,
                prior_revision_id=prior_revision_id,
                min_revision_number=prior_revision_number,
            )
        else:
            logger.info(
                "Launch %s '%s' (%s) reusing latest published revision for library publish: %s",
                resource_type,
                resource_name or head_id,
                head_id,
                publish_state,
            )
            revisions = await self.list_launch_resource_revisions(
                access_token,
                credentials,
                resource_type,
                head_id,
            )
            library_revision_id = select_latest_launch_revision_id(revisions)
        if not library_revision_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch {resource_type} '{resource_name or head_id}' has no revision "
                    "snapshot available for library publish."
                ),
            )
        logger.info(
            "Resolved Launch %s '%s' revision %s for library publish (head %s, state=%s)",
            resource_type,
            resource_name or head_id,
            library_revision_id,
            head_id,
            publish_state,
        )
        return library_revision_id

    async def collect_required_property_extension_head_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        *,
        include_adobe_analytics: bool = True,
    ) -> List[str]:
        """Return installed required Launch extension head ids for library co-publish."""
        extension_rows = await self.list_property_extensions(
            access_token, credentials, property_id
        )
        extension_map = build_extension_ids_from_property(extension_rows)
        required_keys = ["core", "client-data-layer", "common-analytics-plugins"]
        if include_adobe_analytics:
            required_keys.insert(0, "adobe-analytics")
        head_ids: List[str] = []
        for key in required_keys:
            extension_id = str(extension_map.get(key) or "").strip()
            if extension_id and extension_id not in head_ids:
                head_ids.append(extension_id)
        return head_ids

    async def collect_launch_resource_extension_dependency_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        rule_ids: List[str],
        data_element_ids: List[str],
    ) -> List[str]:
        """Return extension ids required by the given Launch rules and data elements."""
        extension_ids: set[str] = set()
        for resource_type, resource_ids in (
            ("data_elements", data_element_ids),
            ("rules", rule_ids),
        ):
            for resource_id in resource_ids:
                resource_payload = await self.get_launch_resource(
                    access_token,
                    credentials,
                    resource_type,
                    resource_id,
                )
                extension_id = launch_resource_extension_id(resource_payload.get("data") or {})
                if extension_id:
                    extension_ids.add(extension_id)

        for rule_id in rule_ids:
            for component in await self.list_launch_rule_components(
                access_token, credentials, rule_id
            ):
                extension_id = launch_resource_extension_id(component)
                if extension_id:
                    extension_ids.add(extension_id)

        return sorted(extension_ids)

    async def _resolve_latest_launch_extension_revision(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_ref_id: str,
    ) -> Tuple[str, str, Dict[str, Any], Dict[str, Any]]:
        """
        Resolve an extension reference to (head_id, latest_revision_id, head_data, revision_data).

        Creates a new revision snapshot first when the working copy has unpublished changes.
        """
        extension_ref_id = str(extension_ref_id or "").strip()
        if not extension_ref_id:
            return "", "", {}, {}

        resource_payload = await self.get_launch_resource(
            access_token, credentials, "extensions", extension_ref_id
        )
        resource_data = resource_payload.get("data") or {}
        head_id = launch_resource_origin_id(resource_data)
        head_payload = resource_payload
        if head_id != str(resource_data.get("id") or "").strip():
            head_payload = await self.get_launch_resource(
                access_token, credentials, "extensions", head_id
            )
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()
        existing_revisions = await self._launch_resource_existing_revisions_if_needed(
            access_token,
            credentials,
            "extensions",
            head_id,
            head_attrs,
        )

        if launch_resource_has_pending_publish_changes(
            head_data,
            existing_revisions=existing_revisions,
        ):
            revision_id = await self.resolve_launch_library_revision_id(
                access_token,
                credentials,
                "extensions",
                head_id,
            )
        else:
            revisions = await self.list_launch_resource_revisions(
                access_token,
                credentials,
                "extensions",
                head_id,
            )
            revision_id = select_latest_launch_revision_id(revisions)
            if not revision_id and is_launch_resource_library_ready(head_data):
                revision_id = str(head_data.get("id") or "").strip()
            if not revision_id:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Launch extension '{resource_name or head_id}' ({head_id}) has no revision "
                        "snapshot available for library publish."
                    ),
                )

        revision_payload = await self.get_launch_resource(
            access_token, credentials, "extensions", revision_id
        )
        revision_data = revision_payload.get("data") or {}
        return head_id, revision_id, head_data, revision_data

    async def _bump_launch_extension_revision_snapshot(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        head_id: str,
        *,
        prior_revision_id: str = "",
    ) -> str:
        """
        Create a new extension revision snapshot for library co-publish.

        Used when the latest revision is already environment-upstream but new rule or
        data element revisions in the same library require an explicit extension revision
        in the build dependency graph.
        """
        head_id = str(head_id or "").strip()
        if not head_id:
            raise HTTPException(status_code=400, detail="Launch extension head id is required.")

        head_payload = await self.get_launch_resource(
            access_token, credentials, "extensions", head_id
        )
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()
        prior_revision_id = str(prior_revision_id or "").strip()
        prior_revision_number = 0
        if prior_revision_id:
            prior_payload = await self.get_launch_resource(
                access_token, credentials, "extensions", prior_revision_id
            )
            prior_attrs = (prior_payload.get("data") or {}).get("attributes") or {}
            try:
                prior_revision_number = int(prior_attrs.get("revision_number") or 0)
            except (TypeError, ValueError):
                prior_revision_number = 0

        await self._ensure_launch_extension_dirty_for_bump(
            access_token,
            credentials,
            head_id,
            head_attrs,
            resource_name=resource_name,
        )
        head_payload = await self.get_launch_resource(
            access_token, credentials, "extensions", head_id
        )
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}

        patched_revision_id = await self._patch_launch_resource_revision(
            access_token,
            credentials,
            "extensions",
            head_id,
            head_attrs,
            resource_name,
        )
        bumped_revision_id = await self._wait_for_library_ready_revision_id(
            access_token,
            credentials,
            "extensions",
            head_id,
            patched_revision_id=patched_revision_id,
            prior_revision_id=prior_revision_id,
            min_revision_number=prior_revision_number,
        )
        if not bumped_revision_id or bumped_revision_id == prior_revision_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch extension '{resource_name or head_id}' ({head_id}) could not create "
                    "a new revision snapshot for library co-publish."
                ),
            )
        logger.info(
            "Bumped Launch extension '%s' (%s) from revision %s to %s for library co-publish.",
            resource_name or head_id,
            head_id,
            prior_revision_id or "(none)",
            bumped_revision_id,
        )
        return bumped_revision_id

    async def launch_extension_revision_is_environment_upstream(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        revision_id: str,
        target_build_environment_id: str,
        *,
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
    ) -> bool:
        """True when a revision is in the target environment baseline (not property-published)."""
        revision_id = str(revision_id or "").strip()
        if not revision_id:
            return False
        if (
            environment_upstream_extension_revision_ids
            and revision_id in environment_upstream_extension_revision_ids
        ):
            return True
        if not str(target_build_environment_id or "").strip():
            return False
        return await self.extension_revision_delivered_to_environment(
            access_token,
            credentials,
            revision_id,
            target_build_environment_id,
            environment_upstream_extension_revision_ids=None,
        )

    async def schedule_launch_extension_revision_for_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_ref_id: str,
        *,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        co_publish_with_dependent_revisions: bool = False,
    ) -> str:
        """
        Return the extension revision id to add to a library, or empty when Reactor can
        inherit the dependency without an explicit library resource.

        When the latest revision is environment-upstream and this library also publishes
        new rule or data element revisions that depend on the extension, Reactor requires
        a fresh extension revision snapshot in the library graph — omitting the upstream
        revision fails the build, and re-adding it fails with "already upstream".
        """
        extension_ref_id = str(extension_ref_id or "").strip()
        if not extension_ref_id:
            return ""

        head_id, revision_id, head_data, revision_data = (
            await self._resolve_latest_launch_extension_revision(
                access_token,
                credentials,
                extension_ref_id,
            )
        )
        if not revision_id:
            return ""

        head_attrs = head_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()
        published_upstream = launch_extension_revision_snapshot_is_upstream_baseline(
            revision_data
        )
        environment_upstream = await self.launch_extension_revision_is_environment_upstream(
            access_token,
            credentials,
            revision_id,
            target_build_environment_id,
            environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
        )

        if published_upstream:
            if co_publish_with_dependent_revisions:
                return await self._schedule_extension_revision_for_co_publish(
                    access_token,
                    credentials,
                    head_id,
                    revision_id,
                    resource_name=resource_name,
                    target_build_environment_id=target_build_environment_id,
                    environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                )
            logger.info(
                "Launch extension dependency omit (published upstream): head=%s revision=%s name='%s'",
                head_id,
                revision_id,
                resource_name or head_id,
            )
            return ""

        if environment_upstream:
            if co_publish_with_dependent_revisions:
                return await self._schedule_extension_revision_for_co_publish(
                    access_token,
                    credentials,
                    head_id,
                    revision_id,
                    resource_name=resource_name,
                    target_build_environment_id=target_build_environment_id,
                    environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                )
            logger.info(
                "Launch extension dependency omit (environment upstream): head=%s revision=%s "
                "name='%s' environment=%s",
                head_id,
                revision_id,
                resource_name or head_id,
                target_build_environment_id,
            )
            return ""

        logger.info(
            "Launch extension dependency schedule: head=%s revision=%s name='%s'",
            head_id,
            revision_id,
            resource_name or head_id,
        )
        return revision_id

    async def resolve_launch_extension_revision_for_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_ref_id: str,
        *,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        co_publish_with_dependent_revisions: bool = False,
    ) -> str:
        """Return the extension revision id to add to a library, or empty when inherit-only is safe."""
        return await self.schedule_launch_extension_revision_for_library(
            access_token,
            credentials,
            extension_ref_id,
            target_build_environment_id=target_build_environment_id,
            environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
            co_publish_with_dependent_revisions=co_publish_with_dependent_revisions,
        )

    async def collect_launch_resource_extension_revision_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        rule_ids: List[str],
        data_element_ids: List[str],
        *,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        co_publish_with_dependent_revisions: bool = True,
    ) -> set[str]:
        """Return exact extension revision ids required by rules and data elements."""
        extension_refs: set[str] = set()
        for resource_type, resource_ids in (
            ("data_elements", data_element_ids),
            ("rules", rule_ids),
        ):
            for resource_id in resource_ids:
                resource_payload = await self.get_launch_resource(
                    access_token,
                    credentials,
                    resource_type,
                    resource_id,
                )
                extension_ref = launch_resource_extension_id(
                    resource_payload.get("data") or {}
                )
                if extension_ref:
                    extension_refs.add(extension_ref)

        for rule_id in rule_ids:
            for component in await self.list_launch_rule_components(
                access_token, credentials, rule_id
            ):
                extension_ref = launch_resource_extension_id(component)
                if extension_ref:
                    extension_refs.add(extension_ref)

        revision_ids: set[str] = set()
        for extension_ref in sorted(extension_refs):
            revision_id = await self.schedule_launch_extension_revision_for_library(
                access_token,
                credentials,
                extension_ref,
                target_build_environment_id=target_build_environment_id,
                environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                co_publish_with_dependent_revisions=co_publish_with_dependent_revisions,
            )
            if revision_id:
                revision_ids.add(revision_id)
        return revision_ids

    async def list_launch_resource_library_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> List[str]:
        """Return library ids that include a Launch resource revision."""
        resource_type = str(resource_type or "").strip()
        resource_id = str(resource_id or "").strip()
        if not resource_id or resource_type not in LAUNCH_LIBRARY_RESOURCE_TYPES:
            return []
        url = f"{self.base_url}/{resource_type}/{resource_id}/libraries"
        headers = self._reactor_request_headers(access_token, credentials)
        library_ids: List[str] = []
        page_number = 1
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    url,
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code == 404:
                    return library_ids
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            f"Failed to list libraries for Launch {resource_type} {resource_id}",
                            response,
                        ),
                    )
                payload = response.json()
                for item in payload.get("data") or []:
                    if not isinstance(item, dict):
                        continue
                    library_id = str(item.get("id") or "").strip()
                    if library_id:
                        library_ids.append(library_id)
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break
        return library_ids

    async def library_succeeded_on_environment(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        environment_id: str,
    ) -> bool:
        """True when a library has a succeeded build assigned to the given environment."""
        library_id = str(library_id or "").strip()
        environment_id = str(environment_id or "").strip()
        if not library_id or not environment_id:
            return False
        url = f"{self.base_url}/libraries/{library_id}/builds"
        headers = self._reactor_request_headers(access_token, credentials)
        page_number = 1
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    url,
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code == 404:
                    return False
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            f"Failed to list builds for Launch library {library_id}",
                            response,
                        ),
                    )
                payload = response.json()
                for item in payload.get("data") or []:
                    if not isinstance(item, dict):
                        continue
                    attrs = item.get("attributes") or {}
                    if str(attrs.get("status") or "").strip().lower() != "succeeded":
                        continue
                    rel = (item.get("relationships") or {}).get("environment") or {}
                    env_data = rel.get("data") if isinstance(rel.get("data"), dict) else {}
                    if str(env_data.get("id") or "").strip() == environment_id:
                        return True
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break
        return False

    async def extension_revision_delivered_to_environment(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        revision_id: str,
        environment_id: str,
        *,
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
    ) -> bool:
        """
        True when an extension revision is already in the environment publishing baseline.

        Reactor rejects re-adding these with "revision N is already upstream".
        """
        revision_id = str(revision_id or "").strip()
        environment_id = str(environment_id or "").strip()
        if not revision_id:
            return False
        if (
            environment_upstream_extension_revision_ids
            and revision_id in environment_upstream_extension_revision_ids
        ):
            return True
        if not environment_id:
            return False
        for library_id in await self.list_launch_resource_library_ids(
            access_token,
            credentials,
            "extensions",
            revision_id,
        ):
            if not await self.library_succeeded_on_environment(
                access_token,
                credentials,
                library_id,
                environment_id,
            ):
                continue
            extension_ids = await self.list_launch_library_resource_ids(
                access_token,
                credentials,
                library_id,
                "extensions",
            )
            if revision_id in extension_ids:
                return True
        return False

    async def capture_environment_upstream_extension_revision_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        environment_id: str,
    ) -> set[str]:
        """Return extension revision ids from the library currently assigned to an environment."""
        environment_id = str(environment_id or "").strip()
        if not environment_id:
            return set()
        occupying_payload = await self.get_launch_environment_library(
            access_token, credentials, environment_id
        )
        occupying_library_id = extract_reactor_data_resource_id(occupying_payload)
        if not occupying_library_id:
            return set()
        extension_ids = await self.list_launch_library_resource_ids(
            access_token,
            credentials,
            occupying_library_id,
            "extensions",
        )
        if extension_ids:
            logger.info(
                "Captured %d upstream Launch extension revision(s) from library %s "
                "on environment %s: %s",
                len(extension_ids),
                occupying_library_id,
                environment_id,
                sorted(extension_ids),
            )
        return extension_ids

    async def launch_extension_revision_omit_from_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        revision_id: str,
        *,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        co_publish_with_dependent_revisions: bool = False,
    ) -> bool:
        """
        True when a revision snapshot is inherited upstream and must not be re-added.

        When co-publishing with dependent revisions, schedule_launch_extension_revision_for_library()
        attempts a bump first; if Reactor cannot allocate a new snapshot, the revision is omitted.
        """
        revision_id = str(revision_id or "").strip()
        if not revision_id:
            return True
        payload = await self.get_launch_resource(
            access_token, credentials, "extensions", revision_id
        )
        revision_data = payload.get("data") or {}
        if launch_extension_revision_snapshot_is_upstream_baseline(revision_data):
            attrs = revision_data.get("attributes") or {}
            logger.info(
                "Skipping published upstream Launch extension revision %s ('%s') "
                "for library publish.",
                revision_id,
                str(attrs.get("name") or "").strip() or revision_id,
            )
            return True

        upstream_revision_ids = environment_upstream_extension_revision_ids or set()
        if revision_id in upstream_revision_ids:
            attrs = revision_data.get("attributes") or {}
            logger.info(
                "Skipping target-environment upstream Launch extension revision %s ('%s') "
                "for library publish (environment=%s).",
                revision_id,
                str(attrs.get("name") or "").strip() or revision_id,
                target_build_environment_id,
            )
            return True

        if co_publish_with_dependent_revisions:
            return False

        if await self.launch_extension_revision_is_environment_upstream(
            access_token,
            credentials,
            revision_id,
            target_build_environment_id,
            environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
        ):
            attrs = revision_data.get("attributes") or {}
            logger.info(
                "Skipping environment-upstream Launch extension revision %s ('%s') "
                "for library publish (environment=%s).",
                revision_id,
                str(attrs.get("name") or "").strip() or revision_id,
                target_build_environment_id,
            )
            return True
        return False

    async def validate_prepared_launch_library_resources(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        prepared: Dict[str, List[str]],
        *,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        copublish_session: Optional[LaunchCoPublishSession] = None,
    ) -> None:
        """Fail early when revised rules/data elements lack scheduled extension revisions."""
        rule_ids = [
            str(rule_id).strip()
            for rule_id in (prepared.get("rules") or [])
            if str(rule_id).strip()
        ]
        data_element_ids = [
            str(data_element_id).strip()
            for data_element_id in (prepared.get("data_elements") or [])
            if str(data_element_id).strip()
        ]
        if not rule_ids and not data_element_ids:
            return

        co_publish = bool(rule_ids or data_element_ids)

        async def _required_extension_revision(extension_ref: str) -> str:
            extension_ref = str(extension_ref or "").strip()
            if not extension_ref:
                return ""
            if copublish_session is not None:
                if copublish_session.has_extension_schedule_cache(extension_ref):
                    return copublish_session.get_cached_extension_schedule(extension_ref) or ""
                head_id, prior_revision_id, head_data, _revision_data = (
                    await self._resolve_latest_launch_extension_revision(
                        access_token,
                        credentials,
                        extension_ref,
                    )
                )
                extension_head = head_id or launch_resource_origin_id(head_data)
                return await copublish_session.resolve_extension_schedule(
                    self.schedule_launch_extension_revision_for_library,
                    access_token,
                    credentials,
                    extension_ref,
                    target_build_environment_id=target_build_environment_id,
                    environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                    co_publish_with_dependent_revisions=co_publish,
                    extension_ref=extension_ref,
                    extension_head=extension_head or extension_ref,
                    prior_revision_id=prior_revision_id,
                )
            return await self.schedule_launch_extension_revision_for_library(
                access_token,
                credentials,
                extension_ref,
                target_build_environment_id=target_build_environment_id,
                environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                co_publish_with_dependent_revisions=co_publish,
            )

        scheduled_extensions = {
            str(extension_id).strip()
            for extension_id in (prepared.get("extensions") or [])
            if str(extension_id).strip()
        }
        issues: List[str] = []
        for rule_id in rule_ids:
            rule_payload = await self.get_launch_resource(
                access_token, credentials, "rules", rule_id
            )
            rule_data = rule_payload.get("data") or {}
            rule_name = str((rule_data.get("attributes") or {}).get("name") or "").strip()
            for component in await self.list_launch_rule_components(
                access_token, credentials, rule_id
            ):
                extension_ref = launch_resource_extension_id(component)
                if not extension_ref:
                    continue
                component_id = str(component.get("id") or "").strip()
                required_revision_id = await _required_extension_revision(extension_ref)
                if required_revision_id and required_revision_id not in scheduled_extensions:
                    issues.append(
                        f"Rule '{rule_name or rule_id}' ({rule_id}) component {component_id} "
                        f"depends on extension revision {required_revision_id} "
                        f"but it is not scheduled for library publish"
                    )

        for data_element_id in data_element_ids:
            data_element_payload = await self.get_launch_resource(
                access_token, credentials, "data_elements", data_element_id
            )
            data_element_data = data_element_payload.get("data") or {}
            data_element_name = str(
                (data_element_data.get("attributes") or {}).get("name") or ""
            ).strip()
            extension_ref = launch_resource_extension_id(data_element_data)
            if not extension_ref:
                continue
            required_revision_id = await _required_extension_revision(extension_ref)
            if required_revision_id and required_revision_id not in scheduled_extensions:
                issues.append(
                    f"Data element '{data_element_name or data_element_id}' "
                    f"({data_element_id}) depends on extension revision "
                    f"{required_revision_id} but it is not scheduled for library publish"
                )

        if issues:
            raise HTTPException(
                status_code=400,
                detail=format_launch_library_extension_coverage_error(issues),
            )

    async def _launch_resource_working_copy(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> Dict[str, Any]:
        """Return the working-copy payload for a Launch resource revision chain."""
        resource_payload = await self.get_launch_resource(
            access_token, credentials, resource_type, resource_id
        )
        resource_data = resource_payload.get("data") or {}
        head_id = launch_resource_origin_id(resource_data)
        current_id = str(resource_data.get("id") or "").strip()
        if head_id and head_id != current_id:
            head_payload = await self.get_launch_resource(
                access_token, credentials, resource_type, head_id
            )
            return head_payload.get("data") or {}
        return resource_data

    async def _pre_revise_launch_extension_candidate_for_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_id: str,
    ) -> None:
        """Ensure a dirty extension working copy has a revision snapshot before co-publish."""
        extension_id = str(extension_id or "").strip()
        if not extension_id:
            return
        head_data = await self._launch_resource_working_copy(
            access_token,
            credentials,
            "extensions",
            extension_id,
        )
        head_id = launch_resource_origin_id(head_data)
        head_attrs = head_data.get("attributes") or {}
        existing_revisions = await self._launch_resource_existing_revisions_if_needed(
            access_token,
            credentials,
            "extensions",
            head_id,
            head_attrs,
        )
        publish_state = describe_launch_resource_publish_state(
            head_data,
            existing_revisions=existing_revisions,
        )
        upstream_revision_id = launch_extension_upstream_revision_id(
            head_data,
            existing_revisions=existing_revisions,
        )
        extension_name = str(head_attrs.get("name") or "").strip() or extension_id
        if upstream_revision_id:
            logger.info(
                "Launch extension '%s' (%s) already in publishing baseline; "
                "reusing revision %s: %s",
                extension_name,
                head_id,
                upstream_revision_id,
                publish_state,
            )
            return
        if publish_state["pending_publish_changes"]:
            logger.info(
                "Pre-revising Launch extension '%s' (%s) before library publish: %s",
                extension_name,
                head_id,
                publish_state,
            )
            await self.resolve_launch_library_revision_id(
                access_token,
                credentials,
                "extensions",
                extension_id,
            )
            return
        logger.info(
            "Launch extension '%s' (%s) has no unpublished changes before library publish: %s",
            extension_name,
            head_id,
            publish_state,
        )

    async def _collect_extension_refs_for_library_publish(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        *,
        rule_ids: List[str],
        data_element_ids: List[str],
        extension_candidate_ids: AbstractSet[str],
        co_publish: bool,
    ) -> set[str]:
        """Resolve extension head refs required for the given rule/data-element scope."""
        extension_refs: set[str] = set()
        if rule_ids or data_element_ids:
            extension_refs.update(
                await self.collect_launch_resource_extension_dependency_ids(
                    access_token,
                    credentials,
                    list(rule_ids),
                    list(data_element_ids),
                )
            )
        if not extension_candidate_ids:
            return extension_refs

        async def _pending_candidate_head(extension_id: str) -> str:
            extension_id = str(extension_id or "").strip()
            if not extension_id:
                return ""
            head_data = await self._launch_resource_working_copy(
                access_token,
                credentials,
                "extensions",
                extension_id,
            )
            head_id = launch_resource_origin_id(head_data)
            if not head_id or head_id in extension_refs:
                return ""
            head_attrs = head_data.get("attributes") or {}
            existing_revisions = await self._launch_resource_existing_revisions_if_needed(
                access_token,
                credentials,
                "extensions",
                head_id,
                head_attrs,
            )
            if launch_resource_has_pending_publish_changes(
                head_data,
                existing_revisions=existing_revisions,
            ):
                return head_id
            return ""

        candidate_ids = sorted(extension_candidate_ids)
        pending_heads = await gather_with_concurrency_limit(
            [_pending_candidate_head(extension_id) for extension_id in candidate_ids]
        )
        extension_refs.update(head_id for head_id in pending_heads if head_id)
        return extension_refs

    async def _schedule_extension_refs_for_library_publish(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        extension_refs: AbstractSet[str],
        *,
        copublish_session: LaunchCoPublishSession,
        target_build_environment_id: str,
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]],
        co_publish_with_dependent_revisions: bool,
    ) -> set[str]:
        """Schedule extension revisions for library publish (parallel, session-cached)."""
        if not extension_refs:
            return set()

        async def _schedule_one(extension_ref: str) -> str:
            extension_ref = str(extension_ref or "").strip()
            if not extension_ref:
                return ""
            head_id, prior_revision_id, head_data, _revision_data = (
                await self._resolve_latest_launch_extension_revision(
                    access_token,
                    credentials,
                    extension_ref,
                )
            )
            extension_head = head_id or launch_resource_origin_id(head_data)
            revision_id = await copublish_session.resolve_extension_schedule(
                self.schedule_launch_extension_revision_for_library,
                access_token,
                credentials,
                extension_ref,
                target_build_environment_id=target_build_environment_id,
                environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                co_publish_with_dependent_revisions=co_publish_with_dependent_revisions,
                extension_ref=extension_ref,
                extension_head=extension_head,
                prior_revision_id=prior_revision_id,
            )
            if revision_id:
                head_attrs = head_data.get("attributes") or {}
                logger.info(
                    "Scheduled Launch extension '%s' revision %s for library publish.",
                    str(head_attrs.get("name") or "").strip() or extension_ref,
                    revision_id,
                )
            return revision_id or ""

        scheduled = await gather_with_concurrency_limit(
            [_schedule_one(extension_ref) for extension_ref in sorted(extension_refs)]
        )
        return {revision_id for revision_id in scheduled if revision_id}

    async def prepare_launch_resources_for_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resources: Dict[str, List[str]],
        *,
        resources_already_revised: bool = False,
        target_build_environment_id: str = "",
        environment_upstream_extension_revision_ids: Optional[AbstractSet[str]] = None,
        force_enabled: bool = True,
    ) -> Dict[str, List[str]]:
        """Revise deploy-scoped Launch resources and include required extension revisions.

        ``force_enabled=False`` preserves disabled rule/data-element revisions during
        rollback co-publish reconcile (heal publish keeps the default True).
        """
        prepared: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
        copublish_session = LaunchCoPublishSession()
        logger.info(
            "Preparing Launch resources for library publish (input=%s, resources_already_revised=%s, session=%s)",
            {
                resource_type: len(resources.get(resource_type) or [])
                for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
            },
            resources_already_revised,
            copublish_session.session_id,
        )

        extension_candidate_ids: set[str] = {
            str(extension_id).strip()
            for extension_id in (resources.get("extensions") or [])
            if str(extension_id).strip()
        }
        extension_candidate_ids.update(
            await self.collect_launch_resource_extension_dependency_ids(
                access_token,
                credentials,
                list(resources.get("rules") or []),
                list(resources.get("data_elements") or []),
            )
        )

        if extension_candidate_ids:
            await gather_with_concurrency_limit(
                [
                    self._pre_revise_launch_extension_candidate_for_library(
                        access_token,
                        credentials,
                        extension_id,
                    )
                    for extension_id in sorted(extension_candidate_ids)
                ]
            )

        co_publish = bool(
            (resources.get("rules") or []) or (resources.get("data_elements") or [])
        )
        extension_first_copublish = co_publish and not resources_already_revised
        required_extension_revisions: set[str] = set()
        if extension_first_copublish:
            input_rule_ids = [
                str(resource_id).strip()
                for resource_id in (resources.get("rules") or [])
                if str(resource_id).strip()
            ]
            input_data_element_ids = [
                str(resource_id).strip()
                for resource_id in (resources.get("data_elements") or [])
                if str(resource_id).strip()
            ]
            extension_refs = await self._collect_extension_refs_for_library_publish(
                access_token,
                credentials,
                rule_ids=input_rule_ids,
                data_element_ids=input_data_element_ids,
                extension_candidate_ids=extension_candidate_ids,
                co_publish=True,
            )
            logger.info(
                "Launch co-publish [%s] extension-first scheduling %d extension ref(s) "
                "before dependent revisions",
                copublish_session.session_id,
                len(extension_refs),
            )
            required_extension_revisions.update(
                await self._schedule_extension_refs_for_library_publish(
                    access_token,
                    credentials,
                    extension_refs,
                    copublish_session=copublish_session,
                    target_build_environment_id=target_build_environment_id,
                    environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                    co_publish_with_dependent_revisions=True,
                )
            )

        if resources_already_revised:
            prepared["rules"] = [
                str(resource_id).strip()
                for resource_id in (resources.get("rules") or [])
                if str(resource_id).strip()
            ]
            prepared["data_elements"] = [
                str(resource_id).strip()
                for resource_id in (resources.get("data_elements") or [])
                if str(resource_id).strip()
            ]
        else:
            async def _allocate_co_publish_revision(
                resource_type: str,
                resource_id: str,
            ) -> tuple[str, str]:
                resource_id = str(resource_id or "").strip()
                head_data = await self._launch_resource_working_copy(
                    access_token,
                    credentials,
                    resource_type,
                    resource_id,
                )
                head_id = launch_resource_origin_id(head_data)
                head_attrs = head_data.get("attributes") or {}
                resource_name = str(head_attrs.get("name") or "").strip()
                if co_publish:
                    logger.info(
                        "Allocating fresh co-publish revision for Launch %s '%s' (%s).",
                        resource_type,
                        resource_name or head_id,
                        head_id,
                    )
                    revised_id = await self.revise_launch_resource_for_co_publish(
                        access_token,
                        credentials,
                        resource_type,
                        resource_id,
                        force_enabled=force_enabled,
                    )
                    copublish_session.record_resource_revision(
                        resource_type,
                        head_id,
                        revised_id,
                    )
                    return resource_type, revised_id

                existing_revisions = await self._launch_resource_existing_revisions_if_needed(
                    access_token,
                    credentials,
                    resource_type,
                    head_id,
                    head_attrs,
                )
                if not launch_resource_has_pending_publish_changes(
                    head_data,
                    existing_revisions=existing_revisions,
                ):
                    logger.info(
                        "Skipping upstream Launch %s '%s' (%s); "
                        "no unpublished changes to publish (state=%s).",
                        resource_type,
                        resource_name or head_id,
                        head_id,
                        describe_launch_resource_publish_state(
                            head_data,
                            existing_revisions=existing_revisions,
                        ),
                    )
                    return resource_type, ""

                logger.info(
                    "Revising Launch %s '%s' (%s) for library publish (state=%s).",
                    resource_type,
                    resource_name or head_id,
                    head_id,
                    describe_launch_resource_publish_state(
                        head_data,
                        existing_revisions=existing_revisions,
                    ),
                )
                revised_id = await self.revise_launch_resource(
                    access_token,
                    credentials,
                    resource_type,
                    resource_id,
                )
                copublish_session.record_resource_revision(
                    resource_type,
                    head_id,
                    revised_id,
                )
                return resource_type, revised_id

            co_publish_tasks: List[Awaitable[tuple[str, str]]] = []
            for resource_type in ("rules", "data_elements"):
                for resource_id in resources.get(resource_type) or []:
                    if str(resource_id or "").strip():
                        co_publish_tasks.append(
                            _allocate_co_publish_revision(resource_type, str(resource_id))
                        )
            if co_publish_tasks:
                co_publish_results = await gather_with_concurrency_limit(co_publish_tasks)
                for resource_type, revised_id in co_publish_results:
                    if revised_id:
                        prepared[resource_type].append(revised_id)

        if not extension_first_copublish:
            extension_refs = await self._collect_extension_refs_for_library_publish(
                access_token,
                credentials,
                rule_ids=list(prepared.get("rules") or []),
                data_element_ids=list(prepared.get("data_elements") or []),
                extension_candidate_ids=extension_candidate_ids,
                co_publish=co_publish,
            )
            required_extension_revisions.update(
                await self._schedule_extension_refs_for_library_publish(
                    access_token,
                    credentials,
                    extension_refs,
                    copublish_session=copublish_session,
                    target_build_environment_id=target_build_environment_id,
                    environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
                    co_publish_with_dependent_revisions=bool(
                        prepared["rules"] or prepared["data_elements"]
                    ),
                )
            )

        prepared["rules"] = list(prepared.get("rules") or [])
        prepared["data_elements"] = list(prepared.get("data_elements") or [])
        prepared["extensions"] = sorted(required_extension_revisions)
        if copublish_session.bumped_extension_heads and not extension_first_copublish:
            prepared = await self._reconcile_co_publish_dependent_resource_revisions(
                access_token,
                credentials,
                prepared,
                bumped_extension_heads=copublish_session.bumped_extension_heads,
                copublish_session=copublish_session,
                force_enabled=force_enabled,
            )
        elif extension_first_copublish and copublish_session.bumped_extension_heads:
            logger.info(
                "Launch co-publish [%s] reconcile skipped reason=extension_first_copublish",
                copublish_session.session_id,
            )
        else:
            logger.info(
                "Launch co-publish [%s] reconcile skipped reason=no_bumped_extension_heads",
                copublish_session.session_id,
            )

        logger.info(
            "Resolved %d Launch extension revisions for library publish: %s",
            len(prepared.get("extensions") or []),
            sorted(prepared.get("extensions") or []),
        )

        await self.validate_prepared_launch_library_resources(
            access_token,
            credentials,
            prepared,
            target_build_environment_id=target_build_environment_id,
            environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
            copublish_session=copublish_session,
        )

        logger.info(
            "Prepared Launch resources for library publish (output=%s)",
            {
                resource_type: len(prepared.get(resource_type) or [])
                for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
            },
        )
        return dedupe_launch_prepared_resources(prepared)

    async def disable_launch_resource_for_rollback(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> str:
        """Disable a Launch resource and return a library-ready revision id."""
        resource_payload = await self.get_launch_resource(
            access_token, credentials, resource_type, resource_id
        )
        resource_data = resource_payload.get("data") or {}
        head_id = launch_resource_origin_id(resource_data)
        head_attrs = resource_data.get("attributes") or {}
        resource_name = str(head_attrs.get("name") or "").strip()

        disable_attributes: Dict[str, Any] = {"enabled": False}
        if resource_type == "rules" and resource_name:
            disable_attributes["name"] = resource_name
        elif resource_type == "data_elements" and resource_name:
            disable_attributes["name"] = resource_name

        url = f"{self.base_url}/{resource_type}/{head_id}"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        patch_payload = {
            "data": {
                "id": head_id,
                "type": resource_type,
                "attributes": disable_attributes,
                "meta": {"action": "revise"},
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.patch(url, json=patch_payload, headers=headers)
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to disable Launch {resource_type} '{resource_name or head_id}' for rollback",
                    response,
                ),
            )
        # ``meta.action=revise`` commits the disable into a NEW revision and the
        # PATCH response returns it — that revision id is library-ready. Do NOT
        # route through revise_launch_resource here: after the revise the head
        # is clean again, which that helper misreads as "no unpublished changes
        # to include in a library" (live 400 on the AEP rollback, 2026-07-12).
        try:
            patched_data = (response.json() or {}).get("data") or {}
        except ValueError:
            patched_data = {}
        patched_id = str(patched_data.get("id") or "").strip()
        if patched_id and patched_id != head_id:
            return patched_id
        revisions = await self.list_launch_resource_revisions(
            access_token, credentials, resource_type, head_id
        )
        return select_latest_launch_revision_id(revisions) or head_id

    async def prepare_launch_rollback_resources(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resources: Dict[str, List[str]],
    ) -> Dict[str, List[str]]:
        from core.heal.launch.deploy.rollback import prepare_launch_rollback_resources

        return await prepare_launch_rollback_resources(
            self, access_token, credentials, resources
        )

    async def publish_launch_rollback(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        environments_result: List[Dict[str, Any]],
        library_name: str,
        rollback_resource_ids: Dict[str, List[str]],
        *,
        restored_resource_ids: Optional[Dict[str, List[str]]] = None,
        target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
        allow_empty_library: bool = False,
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.rollback import publish_launch_rollback as heal_publish_launch_rollback

        return await heal_publish_launch_rollback(
            self,
            access_token,
            credentials,
            property_id,
            environments_result,
            library_name,
            rollback_resource_ids,
            restored_resource_ids=restored_resource_ids,
            target_environment=target_environment,
            allow_empty_library=allow_empty_library,
        )

    async def republish_launch_pre_snapshot(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        environments_result: List[Dict[str, Any]],
        *,
        library_id: str,
        target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
        library_revision: str = "",
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.rollback import republish_launch_pre_snapshot as heal_republish

        return await heal_republish(
            self,
            access_token,
            credentials,
            environments_result,
            library_id=library_id,
            target_environment=target_environment,
            library_revision=library_revision,
        )

    async def publish_launch_rollback_to_staging(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        environments_result: List[Dict[str, Any]],
        library_name: str,
        rollback_resource_ids: Dict[str, List[str]],
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.rollback import publish_launch_rollback_to_staging

        return await publish_launch_rollback_to_staging(
            self,
            access_token,
            credentials,
            property_id,
            environments_result,
            library_name,
            rollback_resource_ids,
        )

    async def list_launch_rule_components(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        rule_id: str,
    ) -> List[Dict[str, Any]]:
        """List rule components for a Launch rule."""
        rule_id = str(rule_id or "").strip()
        if not rule_id:
            return []
        url = f"{self.base_url}/rules/{rule_id}/rule_components"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(client, "GET", url, headers=headers)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail(
                    f"Failed to list rule components for Launch rule {rule_id}",
                    response,
                ),
            )
        payload = response.json()
        rows = payload.get("data") or []
        if isinstance(rows, dict):
            return [rows]
        return [row for row in rows if isinstance(row, dict)]

    async def resolve_launch_library_extension_dependencies(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resources: Dict[str, List[str]],
    ) -> Dict[str, List[str]]:
        """Collect extension head ids required by library rules and data elements."""
        extension_ids: set[str] = {
            str(extension_id).strip()
            for extension_id in (resources.get("extensions") or [])
            if str(extension_id).strip()
        }
        extension_ids.update(
            await self.collect_launch_resource_extension_dependency_ids(
                access_token,
                credentials,
                list(resources.get("rules") or []),
                list(resources.get("data_elements") or []),
            )
        )

        if not extension_ids:
            return resources

        return merge_launch_library_resource_ids(
            resources,
            {"extensions": sorted(extension_ids)},
        )

    async def list_launch_library_resource_ids(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        resource_type: str,
    ) -> set[str]:
        """Return resource ids already attached to a Launch library."""
        library_id = str(library_id or "").strip()
        resource_type = str(resource_type or "").strip()
        if not library_id or resource_type not in LAUNCH_LIBRARY_RESOURCE_TYPES:
            return set()
        url = f"{self.base_url}/libraries/{library_id}/{resource_type}"
        headers = self._reactor_request_headers(access_token, credentials)
        resource_ids: set[str] = set()
        page_number = 1
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    url,
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code == 404:
                    return set()
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(
                            f"Failed to list {resource_type} for Launch library {library_id}",
                            response,
                        ),
                    )
                payload = response.json()
                for item in payload.get("data") or []:
                    if not isinstance(item, dict):
                        continue
                    resource_id = str(item.get("id") or "").strip()
                    if resource_id:
                        resource_ids.add(resource_id)
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break
        return resource_ids

    async def add_resources_to_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        resource_type: str,
        resource_ids: List[str],
    ) -> None:
        """Attach rules, data elements, or extensions to a development library."""
        ids = [str(resource_id).strip() for resource_id in resource_ids if str(resource_id).strip()]
        if not ids:
            return
        existing_ids = await self.list_launch_library_resource_ids(
            access_token,
            credentials,
            library_id,
            resource_type,
        )
        ids_to_add = [resource_id for resource_id in ids if resource_id not in existing_ids]
        skipped = [resource_id for resource_id in ids if resource_id in existing_ids]
        for resource_id in skipped:
            logger.info(
                "Reusing existing Launch %s %s already present in library %s.",
                resource_type,
                resource_id,
                library_id,
            )
        if not ids_to_add:
            return
        logger.info(
            "Adding %d Launch %s to library %s: %s",
            len(ids_to_add),
            resource_type,
            library_id,
            ids_to_add,
        )
        url = f"{self.base_url}/libraries/{library_id}/relationships/{resource_type}"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {
            "data": [{"id": resource_id, "type": resource_type} for resource_id in ids_to_add],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await self._reactor_request(client, "POST", url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to add {resource_type} to library {library_id}",
                    response,
                ),
            )

    async def get_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
    ) -> Dict[str, Any]:
        """Fetch a Launch library by id."""
        library_id = str(library_id or "").strip()
        if not library_id:
            raise HTTPException(status_code=400, detail="Launch library id is required.")
        url = f"{self.base_url}/libraries/{library_id}"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail(f"Failed to look up Launch library {library_id}", response),
            )
        return response.json()

    async def get_launch_environment_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        environment_id: str,
    ) -> Dict[str, Any]:
        """Return the library currently assigned to a Launch environment, if any."""
        environment_id = str(environment_id or "").strip()
        if not environment_id:
            raise HTTPException(status_code=400, detail=MSG_LAUNCH_ENVIRONMENT_ID_IS_REQUIRED)
        url = f"{self.base_url}/environments/{environment_id}/library"
        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(url, headers=headers)
        if response.status_code == 404:
            return {}
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=_reactor_error_detail(
                    f"Failed to look up library for environment {environment_id}",
                    response,
                ),
            )
        payload = response.json()
        if not extract_reactor_data_resource_id(payload):
            return {}
        return payload

    async def remove_launch_library_environment_relationship(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        environment_id: str,
    ) -> None:
        """Remove a Launch environment assignment from a library."""
        library_id = str(library_id or "").strip()
        environment_id = str(environment_id or "").strip()
        if not library_id:
            raise HTTPException(status_code=400, detail="Launch library id is required.")
        if not environment_id:
            raise HTTPException(status_code=400, detail=MSG_LAUNCH_ENVIRONMENT_ID_IS_REQUIRED)
        url = f"{self.base_url}/libraries/{library_id}/relationships/environment"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {"data": {"id": environment_id, "type": "environments"}}
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.request("DELETE", url, json=payload, headers=headers)
        if response.status_code not in (200, 201, 204):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to release environment {environment_id} from library {library_id}",
                    response,
                ),
            )

    async def _unwind_launch_library_for_environment_release(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
    ) -> None:
        """Move a blocking library back to development so its environment can be released."""
        library_id = str(library_id or "").strip()
        if not library_id:
            return
        for attempt in range(LAUNCH_LIBRARY_UNWIND_MAX_ATTEMPTS):
            library_payload = await self.get_launch_library(access_token, credentials, library_id)
            state = launch_library_publishing_state(library_payload)
            if state in ("", "development"):
                return
            action = LAUNCH_LIBRARY_UNWIND_TRANSITIONS.get(state)
            if not action:
                library_name = launch_library_display_name(library_payload) or library_id
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Launch library '{library_name}' ({library_id}) is in state "
                        f"'{state}' and cannot be released from its environment automatically."
                    ),
                )
            await self.transition_launch_library(access_token, credentials, library_id, action)
        else:
            library_payload = await self.get_launch_library(access_token, credentials, library_id)
            state = launch_library_publishing_state(library_payload)
            library_name = launch_library_display_name(library_payload) or library_id
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Launch library '{library_name}' ({library_id}) did not return to "
                    f"development after {LAUNCH_LIBRARY_UNWIND_MAX_ATTEMPTS} unwind attempts "
                    f"(last state: '{state}')."
                ),
            )

    async def release_launch_environment(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        environment_id: str,
        *,
        reserved_for_library_id: str = "",
    ) -> str:
        """
        Free a Launch environment currently assigned to another library.

        Adobe allows one active library per environment. Returns the displaced
        library id, or an empty string when the environment is already free.
        """
        environment_id = str(environment_id or "").strip()
        if not environment_id:
            raise HTTPException(status_code=400, detail=MSG_LAUNCH_ENVIRONMENT_ID_IS_REQUIRED)

        occupying_payload = await self.get_launch_environment_library(
            access_token, credentials, environment_id
        )
        occupying_library_id = extract_reactor_data_resource_id(occupying_payload)
        if not occupying_library_id:
            return ""
        if reserved_for_library_id and occupying_library_id == reserved_for_library_id:
            return occupying_library_id

        if is_launch_library_currently_live(occupying_payload):
            occupying_name = launch_library_display_name(occupying_payload) or occupying_library_id
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Launch environment {environment_id} is assigned to the live library "
                    f"'{occupying_name}' ({occupying_library_id}). "
                    "Move or publish that library before running auto-heal."
                ),
            )

        await self._unwind_launch_library_for_environment_release(
            access_token, credentials, occupying_library_id
        )
        await self.remove_launch_library_environment_relationship(
            access_token,
            credentials,
            occupying_library_id,
            environment_id,
        )

        remaining_library_id = extract_reactor_data_resource_id(
            await self.get_launch_environment_library(access_token, credentials, environment_id)
        )
        if remaining_library_id and remaining_library_id != reserved_for_library_id:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Launch environment {environment_id} is still assigned to library "
                    f"{remaining_library_id} after release."
                ),
            )
        logger.info(
            "Released Launch environment %s from library %s",
            environment_id,
            occupying_library_id,
        )
        return occupying_library_id

    async def assign_launch_library_environment(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        environment_id: str,
    ) -> None:
        """Assign a library to a Launch environment."""
        environment_id = str(environment_id or "").strip()
        if not environment_id:
            raise HTTPException(status_code=400, detail=MSG_LAUNCH_ENVIRONMENT_ID_IS_REQUIRED)
        await self.release_launch_environment(
            access_token,
            credentials,
            environment_id,
            reserved_for_library_id=library_id,
        )
        url = f"{self.base_url}/libraries/{library_id}/relationships/environment"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {"data": {"id": environment_id, "type": "environments"}}
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to assign environment {environment_id} to library {library_id}",
                    response,
                ),
            )

    async def transition_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        action: str,
    ) -> Dict[str, Any]:
        """Transition a library through the publishing flow (submit, approve, reject, develop)."""
        action = str(action or "").strip().lower()
        if not action:
            raise HTTPException(status_code=400, detail="Launch library transition action is required.")
        url = f"{self.base_url}/libraries/{library_id}"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {
            "data": {
                "id": library_id,
                "type": "libraries",
                "meta": {"action": action},
            }
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.patch(url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(
                    f"Failed to transition library {library_id} with action '{action}'",
                    response,
                ),
            )
        return response.json()

    async def create_launch_library_build(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
    ) -> Dict[str, Any]:
        """Start a Launch library build and return the build payload."""
        url = f"{self.base_url}/libraries/{library_id}/builds"
        headers = self._reactor_request_headers(access_token, credentials, include_content_type=True)
        payload = {"data": {"type": "builds", "attributes": {}}}
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await self._reactor_request(client, "POST", url, json=payload, headers=headers)
        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=400,
                detail=_reactor_error_detail(f"Failed to build library {library_id}", response),
            )
        return response.json()

    async def wait_for_launch_build(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        build_id: str,
        *,
        max_wait_sec: float = LAUNCH_LIBRARY_BUILD_MAX_WAIT_SEC,
        poll_interval_sec: float = LAUNCH_LIBRARY_BUILD_POLL_INTERVAL_SEC,
    ) -> Dict[str, Any]:
        """Poll a Launch build until it succeeds or fails."""
        build_id = str(build_id or "").strip()
        if not build_id:
            raise HTTPException(status_code=400, detail="Launch build id is required.")
        url = f"{self.base_url}/builds/{build_id}"
        headers = self._reactor_request_headers(access_token, credentials)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_wait_sec
        terminal_statuses = {"succeeded", "failed"}
        poll_count = 0
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                response = await self._reactor_request(client, "GET", url, headers=headers)
                if response.status_code != 200:
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=_reactor_error_detail(f"Failed to look up build {build_id}", response),
                    )
                build_payload = response.json()
                build_data = build_payload.get("data") or {}
                build_attrs = build_data.get("attributes") or {}
                status = str(build_attrs.get("status") or "").strip().lower()
                poll_count += 1
                if status not in terminal_statuses and (
                    poll_count in (1, 5, 10) or poll_count % 20 == 0
                ):
                    logger.info(
                        "Launch build %s poll #%d status=%s",
                        build_id,
                        poll_count,
                        status or "unknown",
                    )
                if status in terminal_statuses:
                    if status != "succeeded":
                        failure_details = extract_launch_build_failure_details(build_payload)
                        detail = f"Launch build {build_id} failed with status '{status}'."
                        if failure_details:
                            detail = f"{detail} {'; '.join(failure_details)}"
                        logger.error(
                            "Launch build %s failed after %d polls: status=%s details=%s "
                            "build_attributes=%s",
                            build_id,
                            poll_count,
                            status,
                            failure_details,
                            {
                                key: build_attrs.get(key)
                                for key in ("status", "created_at", "updated_at")
                                if key in build_attrs
                            },
                        )
                        raise HTTPException(status_code=400, detail=detail)
                    logger.info(
                        "Launch build %s succeeded after %d polls",
                        build_id,
                        poll_count,
                    )
                    return build_payload
                if loop.time() >= deadline:
                    raise HTTPException(
                        status_code=408,
                        detail=f"Timed out waiting for Launch build {build_id} to complete.",
                    )
                await asyncio.sleep(poll_interval_sec)

    async def build_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
    ) -> str:
        """Build a library that already has an environment assigned; return the artifact URL."""
        build_payload = await self.create_launch_library_build(access_token, credentials, library_id)
        build_id = str((build_payload.get("data") or {}).get("id") or "")
        completed_build = await self.wait_for_launch_build(access_token, credentials, build_id)
        artifact_url = extract_launch_build_artifact_url(completed_build)
        if not artifact_url:
            raise HTTPException(
                status_code=500,
                detail=f"Launch build {build_id} succeeded but no artifact URL was returned.",
            )
        logger.info("Launch library %s built successfully: %s", library_id, artifact_url)
        return artifact_url

    async def resolve_launch_library_resources(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        *,
        deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, List[str]]:
        from core.heal.launch.deploy.library_publish import resolve_launch_library_resources

        return await resolve_launch_library_resources(
            self,
            access_token,
            credentials,
            property_id,
            deploy_resource_ids=deploy_resource_ids,
            deploy_manifest=deploy_manifest,
        )

    async def _build_launch_library_in_environment(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        library_id: str,
        environment_id: str,
        *,
        transition_before: Optional[str] = None,
        log_label: str = "",
    ) -> Tuple[str, Dict[str, Any]]:
        from core.heal.launch.deploy.library_publish import build_launch_library_in_environment

        return await build_launch_library_in_environment(
            self,
            access_token,
            credentials,
            library_id,
            environment_id,
            transition_before=transition_before,
            log_label=log_label,
        )

    async def publish_launch_library(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        environments_result: List[Dict[str, Any]],
        library_name: str,
        *,
        target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
        deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.library_publish import publish_launch_library as heal_publish_launch_library

        return await heal_publish_launch_library(
            self,
            access_token,
            credentials,
            property_id,
            environments_result,
            library_name,
            target_environment=target_environment,
            deploy_resource_ids=deploy_resource_ids,
            deploy_manifest=deploy_manifest,
        )

    async def publish_launch_library_to_staging(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        environments_result: List[Dict[str, Any]],
        library_name: str,
        *,
        deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from core.heal.launch.deploy.library_publish import publish_launch_library_to_staging

        return await publish_launch_library_to_staging(
            self,
            access_token,
            credentials,
            property_id,
            environments_result,
            library_name,
            deploy_resource_ids=deploy_resource_ids,
            deploy_manifest=deploy_manifest,
        )

    async def delete_launch_resource(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        resource_type: str,
        resource_id: str,
    ) -> bool:
        """Delete a Launch rule or data element by id.

        Treats 404 as success so rollback stays idempotent when a created rule
        was already removed (next Auto Heal can recreate it cleanly).
        """
        resource_id = str(resource_id or "").strip()
        if not resource_id:
            return False
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": credentials.api_key,
            "X-Gw-Ims-Org-Id": credentials.ims_org,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.delete(url, headers=headers)
            if response.status_code in (200, 204, 404):
                if response.status_code == 404:
                    logger.info(
                        "Launch %s %s already absent during rollback delete",
                        resource_type,
                        resource_id,
                    )
                return True
            logger.warning(
                "Failed to delete Launch %s %s: %s",
                resource_type,
                resource_id,
                response.text,
            )
            return False

    def generate_environment_details(self, environments_result: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate environment details including head tag scripts and script sources"""
        environment_details = {
            "environments": [],
            "head_tag_scripts": {},
            "script_sources": {}
        }
        
        for env in environments_result:
            env_data = env["data"]
            env_id = env_data["id"]
            env_name = env_data["attributes"]["name"]
            env_stage = env_data["attributes"]["stage"]
            
            # Extract script sources from meta field (this is the key data we need!)
            meta_script_sources = []
            
            if "meta" in env and "script_sources" in env["meta"]:
                meta_script_sources = env["meta"]["script_sources"]
                logger.info(f" Found meta.script_sources for {env_stage}: {len(meta_script_sources)} sources")
            
            # Extract library information from attributes
            library_path = env_data["attributes"].get("library_path", "")
            library_name = env_data["attributes"].get("library_name", "")
            base_path = env_data["attributes"].get("path", "https://assets.adobedtm.com")
            
            # Extract library download URL if available from the environment response
            library_download_url = ""
            if "links" in env_data and "library_download" in env_data["links"]:
                library_download_url = env_data["links"]["library_download"]
            elif meta_script_sources:
                # Use the minified URL from meta.script_sources as the primary source
                library_download_url = meta_script_sources[0].get("minified", "")
            elif library_path and library_name and base_path:
                # Construct URL from library attributes
                library_download_url = f"{base_path}/{library_path}/{library_name}"
            
            environment_info = {
                "environment_id": env_id,
                "environment_name": env_name,
                "environment_stage": env_stage,
                "library_url": library_download_url,
                "library_path": library_path,
                "library_name": library_name,
                "base_path": base_path
            }
            
            environment_details["environments"].append(environment_info)
            
            # Store script sources by stage
            if meta_script_sources:
                environment_details["script_sources"][env_stage] = meta_script_sources
            
            # Generate head tag script for each environment
            if library_download_url:
                head_tag_script = f'<script src="{library_download_url}" async></script>'
            else:
                # Fallback head tag script pattern
                head_tag_script = f'<!-- Adobe Launch - {env_name} Environment -->\n<script src="https://assets.adobedtm.com/launch-{env_id}.min.js" async></script>'
            
            environment_details["head_tag_scripts"][env_stage] = head_tag_script
            
            logger.info(f" Environment {env_stage} details: URL={library_download_url}, Script Sources={len(meta_script_sources)}")
        
        return environment_details

    async def sync_global_page_view_rule_event(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
        global_page_event_name: str,
    ) -> bool:
        """Update an existing global page-view rule to use the pageload event contract."""
        from core.platform.launch.pageload_baseline import rule_name_indicates_global_pageload

        event_name = str(global_page_event_name or "").strip()
        if not event_name:
            return False

        headers = self._reactor_request_headers(access_token, credentials)
        global_rule: Optional[Dict[str, Any]] = None
        async with httpx.AsyncClient(timeout=60.0) as client:
            page_number = 1
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    f"{self.base_url}/properties/{property_id}/rules",
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code != 200:
                    return False
                payload = response.json()
                for item in payload.get("data") or []:
                    if not isinstance(item, dict):
                        continue
                    attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
                    rule_name = str(attrs.get("name") or "").strip()
                    if rule_name == LABEL_PAGE_VIEW_RULE_USING_API or rule_name_indicates_global_pageload(
                        rule_name
                    ):
                        global_rule = item
                        break
                if global_rule is not None:
                    break
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                page_number = int(next_page) if str(next_page).isdigit() else page_number + 1

            if global_rule is None:
                return False

            rule_id = str(global_rule.get("id") or "").strip()
            if not rule_id:
                return False

            components = await self.list_launch_rule_components(
                access_token,
                credentials,
                rule_id,
            )
            for component in components:
                if not isinstance(component, dict):
                    continue
                attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
                if attrs.get("delegate_descriptor_id") != DELEGATE_DATALAYER_PUSH:
                    continue
                settings_raw = attrs.get("settings") or "{}"
                try:
                    settings = (
                        json.loads(settings_raw)
                        if isinstance(settings_raw, str)
                        else dict(settings_raw)
                    )
                except (TypeError, ValueError, json.JSONDecodeError):
                    settings = {}
                current_key = str(settings.get("eventKey") or "").strip()
                if current_key == event_name:
                    logger.info(
                        "Global page-view rule already uses eventKey '%s' — no sync needed.",
                        event_name,
                    )
                    return False
                settings["eventKey"] = event_name
                settings.setdefault("method", "specificEvent")
                settings.setdefault("scope", "all")
                component_id = str(component.get("id") or "").strip()
                if not component_id:
                    continue
                patch_payload = {
                    "data": {
                        "attributes": {"settings": json.dumps(settings)},
                        "type": "rule_components",
                        "id": component_id,
                    }
                }
                patch_response = await self._reactor_request(
                    client,
                    "PATCH",
                    f"{self.base_url}/rule_components/{component_id}",
                    headers=headers,
                    json=patch_payload,
                )
                if patch_response.status_code not in (200, 201):
                    logger.error(
                        "Failed to sync global page-view eventKey to '%s': %s",
                        event_name,
                        patch_response.text,
                    )
                    return False
                logger.info(
                    "Synced global page-view rule eventKey from '%s' to '%s'.",
                    current_key or "(empty)",
                    event_name,
                )
                return True
        return False

    async def find_page_send_beacon_rule(
        self,
        access_token: str,
        credentials: AdobeCredentials,
        property_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Return the first Launch rule that already has Send Beacon type=page."""
        from core.platform.launch.pageload_baseline import (
            components_include_page_send_beacon,
        )

        headers = self._reactor_request_headers(access_token, credentials)
        async with httpx.AsyncClient(timeout=60.0) as client:
            page_number = 1
            while True:
                response = await self._reactor_request(
                    client,
                    "GET",
                    f"{self.base_url}/properties/{property_id}/rules",
                    headers=headers,
                    params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
                )
                if response.status_code != 200:
                    return None
                payload = response.json()
                for item in payload.get("data") or []:
                    if not isinstance(item, dict):
                        continue
                    rule_id = str(item.get("id") or "").strip()
                    if not rule_id:
                        continue
                    components = await self.list_launch_rule_components(
                        access_token,
                        credentials,
                        rule_id,
                    )
                    if components_include_page_send_beacon(components):
                        return item
                pagination = (payload.get("meta") or {}).get("pagination") or {}
                next_page = pagination.get("next_page")
                if next_page in (None, ""):
                    break
                if isinstance(next_page, int):
                    page_number = next_page
                elif isinstance(next_page, str) and next_page.isdigit():
                    page_number = int(next_page)
                else:
                    break
        return None

    async def ensure_core_page_info_title_data_element(
        self,
        client: httpx.AsyncClient,
        headers: Dict[str, str],
        property_id: str,
        extension_ids: Dict[str, str],
        *,
        deploy_manifest: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """
        Find or create Core ``Page Info - Title`` and record it for library publish.

        The global page-view rule sets pageName from this DE so proof sees RSID+PageName.
        """
        core_id = str(extension_ids.get("core") or "").strip()
        if not core_id:
            logger.error(
                "Cannot ensure %s: missing core extension on property %s",
                GLOBAL_PAGE_INFO_TITLE_DE_NAME,
                property_id,
            )
            return None

        existing = await self.find_property_resource_by_name(
            client, headers, property_id, "data_elements", GLOBAL_PAGE_INFO_TITLE_DE_NAME
        )
        if existing:
            from core.heal.launch.deploy.manifest import ensure_launch_resource_enabled_for_heal
            from core.platform.launch.manifest import record_required as record_adobe_required

            existing, _ = await ensure_launch_resource_enabled_for_heal(
                self,
                client,
                headers,
                "data_elements",
                existing,
            )
            element_id = str(existing.get("id") or "").strip()
            if deploy_manifest is not None and element_id:
                record_adobe_required(
                    deploy_manifest,
                    "data_elements",
                    element_id,
                    GLOBAL_PAGE_INFO_TITLE_DE_NAME,
                    is_global=True,
                )
            return GLOBAL_PAGE_INFO_TITLE_DE_NAME

        payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": CORE_PAGE_INFO_DELEGATE,
                    "name": GLOBAL_PAGE_INFO_TITLE_DE_NAME,
                    "settings": json.dumps({"attribute": "title"}),
                    "enabled": True,
                },
                "relationships": {
                    "extension": {
                        "data": {"id": core_id, "type": "extensions"}
                    }
                },
                "type": "data_elements",
            }
        }
        response = await self._reactor_request(
            client,
            "POST",
            f"{self.base_url}/properties/{property_id}/data_elements",
            json=payload,
            headers=headers,
        )
        if response.status_code not in (200, 201):
            logger.error(
                "Failed to create %s: %s",
                GLOBAL_PAGE_INFO_TITLE_DE_NAME,
                response.text,
            )
            return None

        body = response.json()
        element_data = (body or {}).get("data") or {}
        from core.heal.launch.deploy.manifest import ensure_launch_resource_enabled_for_heal
        from core.platform.launch.manifest import record_created as record_adobe_created

        element_data, _ = await ensure_launch_resource_enabled_for_heal(
            self,
            client,
            headers,
            "data_elements",
            element_data,
        )
        element_id = str(element_data.get("id") or "").strip()
        if deploy_manifest is not None and element_id:
            record_adobe_created(
                deploy_manifest,
                "data_elements",
                element_id,
                GLOBAL_PAGE_INFO_TITLE_DE_NAME,
                is_global=True,
            )
        logger.info(
            "Created Core data element %s (%s) for global pageName",
            GLOBAL_PAGE_INFO_TITLE_DE_NAME,
            element_id,
        )
        return GLOBAL_PAGE_INFO_TITLE_DE_NAME

    async def _ensure_global_page_set_variables_component(
        self,
        client: httpx.AsyncClient,
        component_url: str,
        headers: Dict[str, str],
        *,
        rule_id: str,
        analytics_id: str,
        components: List[Dict[str, Any]],
        data_elements_map: Optional[Dict[str, str]] = None,
        pageload_rules: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """Ensure global page Set Variables has pageName + merged pageload eVars/events/props."""
        desired_settings = build_global_page_set_variables_settings(
            data_elements_map,
            pageload_rules=pageload_rules,
        )

        existing_set_vars: Optional[Dict[str, Any]] = None
        for component in components or []:
            if not isinstance(component, dict):
                continue
            attrs = (
                component.get("attributes")
                if isinstance(component.get("attributes"), dict)
                else {}
            )
            if attrs.get("delegate_descriptor_id") != DELEGATE_SET_VARIABLES:
                continue
            existing_set_vars = component
            break

        if existing_set_vars is not None:
            attrs = (
                existing_set_vars.get("attributes")
                if isinstance(existing_set_vars.get("attributes"), dict)
                else {}
            )
            if global_page_tracker_covers_desired(attrs.get("settings"), desired_settings):
                return True
            component_id = str(existing_set_vars.get("id") or "").strip()
            if not component_id:
                logger.error(
                    "Global page Set Variables component missing id on rule %s",
                    rule_id,
                )
                return False
            patch_payload = {
                "data": {
                    "id": component_id,
                    "type": "rule_components",
                    "attributes": {
                        "settings": json.dumps(desired_settings),
                        "order": 0,
                    },
                }
            }
            patch_response = await self._reactor_request(
                client,
                "PATCH",
                f"{self.base_url}/rule_components/{component_id}",
                json=patch_payload,
                headers=headers,
            )
            if patch_response.status_code not in (200, 201):
                logger.error(
                    "Failed to merge pageload metrics into global page Set Variables %s: %s",
                    component_id,
                    patch_response.text,
                )
                return False
            logger.info(
                "Merged pageload eVars/events/props into global page Set Variables on rule %s",
                rule_id,
            )
            return True

        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
                    "name": "set-variables",
                    "order": 0,
                    "settings": json.dumps(desired_settings),
                },
                "relationships": {
                    "extension": {
                        "data": {"id": analytics_id, "type": "extensions"}
                    },
                    "rules": {"data": [{"id": rule_id, "type": "rules"}]},
                },
                "type": "rule_components",
            }
        }
        set_response = await client.post(
            component_url, json=set_vars_payload, headers=headers
        )
        if set_response.status_code not in (200, 201):
            logger.error(
                "Failed to add Set Variables (pageName + metrics) on global page-view rule %s: %s",
                rule_id,
                set_response.text,
            )
            return False

        # Keep execution order: Set Variables → Send Beacon → Clear Variables.
        for component in components:
            if not isinstance(component, dict):
                continue
            attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
            delegate = str(attrs.get("delegate_descriptor_id") or "")
            component_id = str(component.get("id") or "").strip()
            if not component_id:
                continue
            new_order: Optional[int] = None
            if delegate == AA_ACTION_SEND_BEACON:
                new_order = 1
            elif delegate == AA_ACTION_CLEAR_VARIABLES:
                new_order = 2
            if new_order is None:
                continue
            patch_payload = {
                "data": {
                    "id": component_id,
                    "type": "rule_components",
                    "attributes": {"order": new_order},
                }
            }
            patch_response = await self._reactor_request(
                client,
                "PATCH",
                f"{self.base_url}/rule_components/{component_id}",
                json=patch_payload,
                headers=headers,
            )
            if patch_response.status_code not in (200, 201):
                logger.warning(
                    "Added pageName Set Variables but failed to reorder %s: %s",
                    delegate,
                    patch_response.text,
                )

        logger.info(
            "Added Set Variables with pageName + merged pageload metrics on global page-view rule %s",
            rule_id,
        )
        return True

    async def ensure_global_page_view_send_beacon(
        self,
        client: httpx.AsyncClient,
        component_url: str,
        headers: Dict[str, str],
        extension_ids: Dict[str, str],
        property_id: str,
        client_data_layer_key: str,
        global_page_event_name: str = "pageLoad",
        *,
        access_token: Optional[str] = None,
        credentials: Optional[AdobeCredentials] = None,
        data_elements_map: Optional[Dict[str, str]] = None,
        deploy_manifest: Optional[Dict[str, Any]] = None,
        pageload_rules: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Repair an existing named global page-view rule that is missing Send Beacon
        and/or Set Variables pageName (+ merged pageload eVars/events/props).

        Used when create_global_page_view_rule fails because the rule name already
        exists, but the rule has no type=page Send Beacon (append-only / empty).
        """
        from core.platform.launch.pageload_baseline import (
            components_include_page_send_beacon,
            rule_name_indicates_global_pageload,
        )

        event_name = str(global_page_event_name or "pageLoad").strip() or "pageLoad"
        analytics_id = extension_ids.get("adobe-analytics")
        client_data_id = extension_ids.get(client_data_layer_key)
        if not analytics_id or not client_data_id:
            logger.error(
                "Cannot repair global page-view Send Beacon: missing adobe-analytics "
                "or client-data-layer extension."
            )
            return None

        await self.ensure_core_page_info_title_data_element(
            client,
            headers,
            property_id,
            extension_ids,
            deploy_manifest=deploy_manifest,
        )

        global_rule: Optional[Dict[str, Any]] = None
        page_number = 1
        while True:
            response = await self._reactor_request(
                client,
                "GET",
                f"{self.base_url}/properties/{property_id}/rules",
                headers=headers,
                params={PARAM_PAGE_NUMBER: page_number, PARAM_PAGE_SIZE: 100},
            )
            if response.status_code != 200:
                return None
            payload = response.json()
            for item in payload.get("data") or []:
                if not isinstance(item, dict):
                    continue
                attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
                rule_name = str(attrs.get("name") or "").strip()
                if rule_name == LABEL_PAGE_VIEW_RULE_USING_API or rule_name_indicates_global_pageload(
                    rule_name
                ):
                    global_rule = item
                    break
            if global_rule is not None:
                break
            pagination = (payload.get("meta") or {}).get("pagination") or {}
            next_page = pagination.get("next_page")
            if next_page in (None, ""):
                break
            page_number = int(next_page) if str(next_page).isdigit() else page_number + 1

        if global_rule is None:
            return None

        rule_id = str(global_rule.get("id") or "").strip()
        if not rule_id:
            return None

        if access_token and credentials is not None:
            components = await self.list_launch_rule_components(
                access_token,
                credentials,
                rule_id,
            )
        else:
            components = []

        from core.heal.launch.deploy.manifest import ensure_launch_resource_enabled_for_heal

        if components_include_page_send_beacon(components):
            await self._ensure_global_page_set_variables_component(
                client,
                component_url,
                headers,
                rule_id=rule_id,
                analytics_id=str(analytics_id),
                components=components,
                data_elements_map=data_elements_map,
                pageload_rules=pageload_rules,
            )
            logger.info(
                "Global page-view rule %s already has page Send Beacon — ensured pageName + metrics.",
                rule_id,
            )
            enabled_rule, _ = await ensure_launch_resource_enabled_for_heal(
                self,
                client,
                headers,
                "rules",
                global_rule,
            )
            return enabled_rule

        has_event = False
        for component in components:
            if not isinstance(component, dict):
                continue
            attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
            if attrs.get("delegate_descriptor_id") == DELEGATE_DATALAYER_PUSH:
                has_event = True
                break

        if not has_event:
            event_payload = {
                "data": {
                    "attributes": {
                        "delegate_descriptor_id": DELEGATE_DATALAYER_PUSH,
                        "name": event_name,
                        "settings": json.dumps(
                            {
                                "scope": "all",
                                "method": "specificEvent",
                                "eventKey": event_name,
                            }
                        ),
                    },
                    "relationships": {
                        "extension": {
                            "data": {"id": client_data_id, "type": "extensions"}
                        },
                        "rules": {"data": [{"id": rule_id, "type": "rules"}]},
                    },
                    "type": "rule_components",
                }
            }
            event_response = await client.post(
                component_url, json=event_payload, headers=headers
            )
            if event_response.status_code not in (200, 201):
                logger.error(
                    "Failed to add datalayer event on global page-view rule: %s",
                    event_response.text,
                )
                return None

        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
                    "name": "set-variables",
                    "order": 0,
                    "settings": json.dumps(
                        build_global_page_set_variables_settings(
                            data_elements_map,
                            pageload_rules=pageload_rules,
                        )
                    ),
                },
                "relationships": {
                    "extension": {
                        "data": {"id": analytics_id, "type": "extensions"}
                    },
                    "rules": {"data": [{"id": rule_id, "type": "rules"}]},
                },
                "type": "rule_components",
            }
        }
        set_response = await client.post(
            component_url, json=set_vars_payload, headers=headers
        )
        if set_response.status_code not in (200, 201):
            logger.error(
                "Failed to add Set Variables on global page-view rule: %s",
                set_response.text,
            )
            return None

        send_beacon_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": AA_ACTION_SEND_BEACON,
                    "name": "send-beacon",
                    "order": 1,
                    "settings": json.dumps(build_global_page_send_beacon_settings()),
                },
                "relationships": {
                    "extension": {
                        "data": {"id": analytics_id, "type": "extensions"}
                    },
                    "rules": {"data": [{"id": rule_id, "type": "rules"}]},
                },
                "type": "rule_components",
            }
        }
        beacon_response = await client.post(
            component_url, json=send_beacon_payload, headers=headers
        )
        if beacon_response.status_code not in (200, 201):
            logger.error(
                "Failed to add page Send Beacon on global page-view rule: %s",
                beacon_response.text,
            )
            return None

        clear_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": AA_ACTION_CLEAR_VARIABLES,
                    "name": "clear-variables",
                    "order": 2,
                    "settings": json.dumps({}),
                },
                "relationships": {
                    "extension": {
                        "data": {"id": analytics_id, "type": "extensions"}
                    },
                    "rules": {"data": [{"id": rule_id, "type": "rules"}]},
                },
                "type": "rule_components",
            }
        }
        clear_response = await client.post(
            component_url, json=clear_vars_payload, headers=headers
        )
        if clear_response.status_code not in (200, 201):
            logger.warning(
                "Added page Send Beacon but failed to add clear-variables on global "
                "page-view rule: %s",
                clear_response.text,
            )

        logger.info(
            "Repaired global page-view rule %s with Set Variables pageName + Send Beacon type=page.",
            rule_id,
        )

        enabled_rule, _ = await ensure_launch_resource_enabled_for_heal(
            self,
            client,
            headers,
            "rules",
            global_rule,
        )
        return enabled_rule

    async def create_global_page_view_rule(self, client: httpx.AsyncClient, rule_url: str,
                                         component_url: str, headers: Dict[str, str],
                                         extension_ids: Dict[str, str], property_id: str,
                                         client_data_layer_key: str,
                                         global_page_event_name: str = "pageLoad",
                                         *,
                                         data_elements_map: Optional[Dict[str, str]] = None,
                                         deploy_manifest: Optional[Dict[str, Any]] = None,
                                         pageload_rules: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Create global Page View Rule Using API based on Postman collection"""
        logger.info("Creating global Page View Rule Using API")

        await self.ensure_core_page_info_title_data_element(
            client,
            headers,
            property_id,
            extension_ids,
            deploy_manifest=deploy_manifest,
        )
        
        # Create the global rule
        global_rule_payload = {
            "data": {
                "attributes": {
                    "name": LABEL_PAGE_VIEW_RULE_USING_API,
                    "enabled": True
                },
                "relationships": {
                    "property": {
                        "data": {
                            "id": property_id,
                            "type": "properties"
                        }
                    }
                },
                "type": "rules"
            }
        }
        
        logger.info(f"Sending global rule payload: {json.dumps(global_rule_payload, indent=2)}")
        rule_response = await client.post(rule_url, json=global_rule_payload, headers=headers)
        
        if rule_response.status_code not in [200, 201]:
            logger.error(f"Global rule creation failed with status {rule_response.status_code}: {rule_response.text}")
            return None
        
        rule_data = rule_response.json()["data"]
        global_rule_id = rule_data["id"]
        logger.info(f"Global rule created with ID: {global_rule_id}")
        
        # Create rule components for global rule
        
        # 1. Create Event Component - Data Layer Push
        event_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
                    "name": global_page_event_name, # Use dynamic event name
                    "settings": json.dumps({
                        "scope": "all",
                        "method": "specificEvent",
                        "eventKey": global_page_event_name # Use dynamic event key
                    })
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids[client_data_layer_key],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        logger.info(f"Sending global rule event payload: {json.dumps(event_payload, indent=2)}")
        event_response = await client.post(component_url, json=event_payload, headers=headers)
        if event_response.status_code not in [200, 201]:
            logger.error(f"Global rule event creation failed with status {event_response.status_code}: {event_response.text}")
            return None # Return None if event creation fails
        else:
            logger.info("Global rule event component created successfully")

        # 2. Set Variables — pageName + merged pageload eVars/events/props
        set_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
                    "name": "set-variables",
                    "order": 0,
                    "settings": json.dumps(
                        build_global_page_set_variables_settings(
                            data_elements_map,
                            pageload_rules=pageload_rules,
                        )
                    ),
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions",
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules",
                            }
                        ]
                    },
                },
                "type": "rule_components",
            }
        }
        set_response = await client.post(component_url, json=set_vars_payload, headers=headers)
        if set_response.status_code not in [200, 201]:
            logger.error(
                "Global rule Set Variables creation failed with status %s: %s",
                set_response.status_code,
                set_response.text,
            )
            return None
        logger.info(
            "Global rule Set Variables (pageName + merged pageload metrics) component created successfully"
        )
        
        # 3. Create Send Beacon Action
        send_beacon_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": AA_ACTION_SEND_BEACON,
                    "name": "send-beacon",
                    "order": 1,
                    "settings": json.dumps(build_global_page_send_beacon_settings())
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        logger.info(f"Sending global rule send beacon payload: {json.dumps(send_beacon_payload, indent=2)}")
        beacon_response = await client.post(component_url, json=send_beacon_payload, headers=headers)
        if beacon_response.status_code not in [200, 201]:
            logger.error(f"Global rule send beacon creation failed with status {beacon_response.status_code}: {beacon_response.text}")
            return None # Return None if beacon creation fails
        else:
            logger.info("Global rule send beacon component created successfully")
        
        # 4. Create Clear Variables Action
        clear_vars_payload = {
            "data": {
                "attributes": {
                    "delegate_descriptor_id": AA_ACTION_CLEAR_VARIABLES,
                    "name": "clear-variables",
                    "order": 2
                },
                "relationships": {
                    "extension": {
                        "data": {
                            "id": extension_ids["adobe-analytics"],
                            "type": "extensions"
                        }
                    },
                    "rules": {
                        "data": [
                            {
                                "id": global_rule_id,
                                "type": "rules"
                            }
                        ]
                    }
                },
                "type": "rule_components"
            }
        }
        
        logger.info(f"Sending global rule clear variables payload: {json.dumps(clear_vars_payload, indent=2)}")
        clear_response = await client.post(component_url, json=clear_vars_payload, headers=headers)
        if clear_response.status_code not in [200, 201]:
            logger.error(f"Global rule clear variables creation failed with status {clear_response.status_code}: {clear_response.text}")
            return None # Return None if clear variables creation fails
        else:
            logger.info("Global rule clear variables component created successfully")
        
        logger.info("Global Page View Rule Using API created successfully with all components")
        return rule_data

# Service instance
autotag_service = AutotagService()

# ===========================
# VALIDATION FUNCTIONS
# ===========================

def validate_xdr_structure(xdr_config: Dict[str, Any]) -> List[str]:
    """Validate XDR structure and return issues"""
    issues = []
    
    config_data = autotag_service._get_config_data(xdr_config)
    
    # Check required fields
    if not config_data.get('project_title'):
        issues.append("Missing project_title")
    
    if not config_data.get('project_domain'):
        issues.append("Missing project_domain")
    
    if not config_data.get('project_platform'):
        issues.append("Missing project_platform")
    
    if not config_data.get('goals'):
        issues.append("Missing goals array")
        return issues
    
    # Check goals structure
    for goal_idx, goal in enumerate(config_data.get('goals', [])):
        if not goal.get('kpi_categories'):
            issues.append(f"Goal {goal_idx + 1}: Missing kpi_categories")
            continue
        
        for category_idx, category in enumerate(goal.get('kpi_categories', [])):
            if not category.get('kpis'):
                issues.append(f"Goal {goal_idx + 1}, Category {category_idx + 1}: Missing kpis")
                continue
            
            for kpi_idx, kpi in enumerate(category.get('kpis', [])):
                # Check if KPI has either metrics or dimensions
                has_metrics = bool(kpi.get('metrics'))
                has_dimensions = bool(kpi.get('dimensions'))
                
                if not has_metrics and not has_dimensions:
                    issues.append(f"Goal {goal_idx + 1}, Category {category_idx + 1}, KPI {kpi_idx + 1}: Missing both metrics and dimensions")
                
                # Validate metrics structure
                for metric_idx, metric in enumerate(kpi.get('metrics', [])):
                    if not metric.get('events'):
                        issues.append(f"Metric {metric_idx + 1} in KPI {kpi_idx + 1}: Missing events")
                    
                    for event_idx, event in enumerate(metric.get('events', [])):
                        if not event.get('event_name'):
                            issues.append(f"Event {event_idx + 1} in Metric {metric_idx + 1}: Missing event_name")
                
                # Validate dimensions structure
                for dim_idx, dimension in enumerate(kpi.get('dimensions', [])):
                    if not dimension.get('dimension_name'):
                        issues.append(f"Dimension {dim_idx + 1} in KPI {kpi_idx + 1}: Missing dimension_name")
                    
                    if not dimension.get('evars'):
                        issues.append(f"Dimension {dim_idx + 1} in KPI {kpi_idx + 1}: Missing evars")
                    
                    for evar_idx, evar in enumerate(dimension.get('evars', [])):
                        if not evar.get('evar_name'):
                            issues.append(f"eVar {evar_idx + 1} in Dimension {dim_idx + 1}: Missing evar_name")
                        
                        if not evar.get('data_layer_path'):
                            issues.append(f"eVar {evar_idx + 1} in Dimension {dim_idx + 1}: Missing data_layer_path")
    
    return issues


def _iter_nested_values(value: Any):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _iter_nested_values(v)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_nested_values(item)
    else:
        yield value


def _is_aep_websdk_flow(request: ImplementationRequest) -> bool:
    report_suites_provided = bool(
        (request.report_suite_dev or "").strip()
        or (request.report_suite_staging or "").strip()
        or (request.report_suite_prod or "").strip()
    )
    if report_suites_provided:
        return False

    flattened = " ".join(
        str(v).lower() for v in _iter_nested_values(request.xdr_config) if v is not None
    )
    if "aep_xdm_path" in flattened:
        return True
    return any(
        hint in flattened
        for hint in ["aep", "experience platform", "web sdk", "xdm", "websdk"]
    )


def _detect_aep_modules_from_goals(xdr_config: Dict[str, Any]) -> Dict[str, bool]:
    text = " ".join(
        str(v).lower() for v in _iter_nested_values(xdr_config.get("goals", [])) if v is not None
    )
    has_form = any(k in text for k in ["form", "filloutform", "abandonment", "validation"])
    has_search = any(k in text for k in ["search", "keyword", "withresult", "withoutresult", "resultclick"])
    has_web_interaction = any(k in text for k in ["internal campaign", "webinteraction", "slot", "cta", "region"])

    # Fallback to all modules if no clear hint is detected.
    if not (has_form or has_search or has_web_interaction):
        return {"form": True, "search": True, "webInteraction": True}
    return {"form": has_form, "search": has_search, "webInteraction": has_web_interaction}

# ===========================
# IMPLEMENTATION HELPERS
# ===========================

async def update_step_status(
    config_id: int,
    implementation_id: str,
    step_index: int,
    status: StepStatus,
    result: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
    initial_steps: Optional[List[ImplementationStep]] = None,
):
    """Update implementation step status using a fresh DB session (safe after long API calls)."""
    cancellation_requested = False
    try:
        with DatabaseSessionManager() as db:
            from core.deploy.cancellation import (
                load_implementation_results,
                mark_implementation_cancelled,
            )

            config = db.exec(
                select(AutotagConfigureDB)
                .where(AutotagConfigureDB.id == config_id)
                .with_for_update()
            ).first()
            if not config:
                logger.error(f"❌ Configuration {config_id} not found")
                return

            implementation_results = load_implementation_results(config)

            implementation_results["implementation_id"] = implementation_id

            if initial_steps:
                implementation_results["steps"] = [step.dict() for step in initial_steps]
                implementation_results["total_steps"] = len(initial_steps)
                implementation_results["current_step"] = 0
                implementation_results["status"] = StepStatus.PENDING.value
                implementation_results["implementation_finalized"] = False
                implementation_results.setdefault("cancellable", True)
                implementation_results.setdefault("publish_started", False)
                if not config.implementation_logs:
                    config.implementation_logs = json.dumps([])

            if step_index >= 0 and "steps" in implementation_results:
                steps = implementation_results["steps"]
                if step_index < len(steps):
                    step = steps[step_index]
                    step_id = str(step.get("id") or "")

                    if status == StepStatus.RUNNING and implementation_results.get(
                        "cancel_requested"
                    ):
                        mark_implementation_cancelled(config, implementation_results)
                        db.add(config)
                        cancellation_requested = True
                    elif status == StepStatus.RUNNING and step_id in {
                        "library_build",
                        "publish_version",
                    }:
                        # This row lock is the cancellation-vs-publish safety gate.
                        implementation_results["publish_started"] = True
                        implementation_results["cancellable"] = False

                    if cancellation_requested:
                        config.implementation_results = json.dumps(
                            implementation_results, default=str
                        )
                        config.updated_at = datetime.now(timezone.utc)
                        db.add(config)
                        # Skip the requested step; the worker raises after this transaction commits.
                        step = None

                    if step is None:
                        pass
                    else:
                        step["status"] = status.value

                        if status == StepStatus.RUNNING:
                            step["started_at"] = datetime.now(timezone.utc).isoformat()
                        elif status in [StepStatus.COMPLETED, StepStatus.ERROR]:
                            step["completed_at"] = datetime.now(timezone.utc).isoformat()

                        if result:
                            step["result"] = result
                        if error:
                            step["error"] = error

                        implementation_results["current_step"] = step_index + 1
                        if status == StepStatus.ERROR:
                            implementation_results["status"] = StepStatus.ERROR.value
                            implementation_results["implementation_finalized"] = False
                        elif status == StepStatus.RUNNING:
                            implementation_results["status"] = StepStatus.RUNNING.value
                            implementation_results["implementation_finalized"] = False
                        elif status == StepStatus.COMPLETED:
                            # Keep the overall deploy running until heal history is persisted.
                            if implementation_results.get("status") != StepStatus.ERROR.value:
                                implementation_results["status"] = StepStatus.RUNNING.value
                                implementation_results["implementation_finalized"] = False

                        log_entry = {
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "level": "ERROR" if error else "INFO",
                            "message": (
                                f"{step['name']}: {error if error else ('Started' if status == StepStatus.RUNNING else 'Completed')}"
                            ),
                        }

                        try:
                            current_logs = json.loads(config.implementation_logs)
                            current_logs.append(log_entry)
                            config.implementation_logs = json.dumps(current_logs)
                        except (json.JSONDecodeError, TypeError):
                            config.implementation_logs = json.dumps([log_entry])

            config.implementation_results = json.dumps(implementation_results)
            config.updated_at = datetime.now(timezone.utc)
            db.add(config)

        if cancellation_requested:
            from core.deploy.cancellation import ImplementationCancellationRequested

            raise ImplementationCancellationRequested(
                f"Auto Heal {implementation_id} was cancelled."
            )
        logger.info(
            " Updated step %s status to %s for implementation %s",
            step_index,
            status.value,
            implementation_id,
        )
    except Exception as e:
        logger.error(f"Error updating step status: {str(e)}")
        raise


def persist_implementation_failure(
    config_id: int,
    implementation_id: str,
    error_message: str,
) -> None:
    """Persist implementation failure using a fresh DB session."""
    with DatabaseSessionManager() as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return

        config.auto_tag_status = StepStatus.ERROR.value
        config.error_details = json.dumps({"error": error_message}, default=str)

        try:
            impl_results = (
                json.loads(config.implementation_results)
                if config.implementation_results
                else {}
            )
        except (json.JSONDecodeError, TypeError):
            impl_results = {}

        impl_results["status"] = StepStatus.ERROR.value
        impl_results["implementation_finalized"] = False
        impl_results["error"] = error_message
        impl_results["progress"] = 0
        impl_results["implementation_id"] = implementation_id

        # Early gates (e.g. contract provenance) can fail before any step is
        # written — seed a prepare row so the progress UI exits "Preparing…"
        # and surfaces the real error instead of polling forever at 0%.
        if not impl_results.get("steps"):
            impl_results["steps"] = [
                {
                    "id": "prepare",
                    "name": "Prepare Deploy",
                    "description": "Validate contracts and build the heal deploy plan.",
                    "status": StepStatus.ERROR.value,
                    "error": error_message,
                    "started_at": datetime.now(timezone.utc).isoformat(),
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "result": {},
                }
            ]

        impl_results["current_step"] = len(impl_results.get("steps", []))
        impl_results["total_steps"] = max(1, len(impl_results.get("steps", [])))

        if "steps" in impl_results and impl_results["steps"]:
            failed_step_index = -1
            for i, step in enumerate(impl_results["steps"]):
                if step.get("status") == StepStatus.RUNNING.value:
                    failed_step_index = i
                    break
            if failed_step_index == -1:
                failed_step_index = len(impl_results["steps"]) - 1
            if failed_step_index != -1:
                impl_results["steps"][failed_step_index]["status"] = StepStatus.ERROR.value
                impl_results["steps"][failed_step_index]["error"] = error_message
                impl_results["steps"][failed_step_index]["completed_at"] = (
                    datetime.now(timezone.utc).isoformat()
                )

        config.implementation_results = json.dumps(impl_results, default=str)
        config.updated_at = datetime.now(timezone.utc)
        db.add(config)

        try:
            from core.heal.launch.core.history import (
                load_adobe_manifest_from_config,
                mark_adobe_heal_deploy_failed,
            )

            if load_adobe_manifest_from_config(config, implementation_id):
                mark_adobe_heal_deploy_failed(config, implementation_id, error_message)
                db.add(config)
        except (json.JSONDecodeError, TypeError, AttributeError) as marker_error:
            logger.warning(
                "Adobe heal deploy failure marker skipped for %s: %s",
                implementation_id,
                marker_error,
                exc_info=True,
            )


@instrument("deploy.execute")
async def execute_implementation(
    implementation_id: str,
    request: ImplementationRequest,
    config_id: int,
):
    """Main execution flow for an implementation request, using the database for state."""

    autotag_service = AutotagService()

    # Initialize extension_ids here to ensure it's always defined
    extension_ids = {}

    use_aep_websdk_flow = _is_aep_websdk_flow(request)
    heal_context = request.heal_context or {}
    is_heal_deploy = bool(heal_context)
    heal_plan: Optional[Dict[str, Any]] = None
    deploy_xdr_config = request.xdr_config
    deploy_manifest: Optional[Dict[str, Any]] = None

    heal_deploy_ctx = None
    launch_heal_run_logger = None
    # prepare_heal_deploy_context runs inside the try below so provenance /
    # trigger-mode 409s persist via persist_implementation_failure (otherwise the
    # UI polls forever at 0% / "Preparing deploy…").

    launch_steps = [
        ImplementationStep(id="auth", name="Authentication", description=MSG_AUTHENTICATE_WITH_ADOBE_IMS_TO_GET_ACCESS_TOKEN),
        ImplementationStep(id="property", name="Property Creation", description="Create a new Adobe Launch property for the project."),
        ImplementationStep(id="extensions", name="Extension Installation", description="Install required Adobe Launch extensions (Analytics, Plugins, Data Layer)."),
        ImplementationStep(id="data_elements", name="Data Element Creation", description="Create data elements based on the XDR configuration."),
        ImplementationStep(id="rules", name="Rule Creation", description="Create tracking rules and components from XDR business goals."),
        ImplementationStep(id="environments", name="Environment Setup", description="Set up development, staging, and production environments."),
    ]
    if is_heal_deploy and not use_aep_websdk_flow:
        launch_steps.append(
            ImplementationStep(
                id="library_build",
                name="Library Build & Publish",
                description=(
                    "Build and publish the "
                    f"{normalize_launch_publish_environment(heal_context.get('publish_environment'))} "
                    "library so healed rules go live."
                ),
            )
        )
        launch_steps[1] = ImplementationStep(
            id="property",
            name="Use Existing Property",
            description="Deploy to the connected Adobe Launch property.",
        )

    # An AEP heal touches an EXISTING setup (attach extension → DE → rule → publish); showing
    # the from-scratch cloud list froze the progress dialog at 8% — the heal never reports
    # tenant_id/datatypes/…, so the bar could not advance. Step ids match run_aep_heal_fix.
    aep_heal_steps = [
        ImplementationStep(id="auth", name="Authentication", description=MSG_AUTHENTICATE_WITH_ADOBE_IMS_TO_GET_ACCESS_TOKEN),
        ImplementationStep(id="datastream_bind", name="Bind Property Datastream", description="Bind the property's Edge datastream to the saved Web Event dataset and schema."),
        ImplementationStep(id="extension", name="Find Web SDK Extension", description="Attach to the existing AEP Web SDK (alloy) extension on the connected property."),
        ImplementationStep(id="data_element", name="Create XDM Data Element", description="Create the XDM data element carrying the healed interaction (with the heal correlation id)."),
        ImplementationStep(id="rule", name="Create Send-Event Rule", description="Create the Web SDK send-event rule that fires the healed tracking."),
        # The old single "Build & Publish Library" row hid ~3 minutes of work behind one
        # frozen spinner; it is split into visible sub-steps. The LAST id must stay
        # "library_build" — rollback/history/completion consumers read the publish
        # result under that step id.
        ImplementationStep(id="library_prepare", name="Prepare Publish Library", description="Pick the target Launch environment and create or join the library that will carry the heal."),
        ImplementationStep(id="library_revisions", name="Prepare Resource Revisions", description="Snapshot point-in-time revisions of the new rule, data element, and the Web SDK / Core extension dependencies."),
        ImplementationStep(id="library_attach", name="Attach Resources to Library", description="Attach the revisions to the library and record exactly which rows are ours so Rollback removes only the heal."),
        ImplementationStep(id="library_build", name="Build & Publish in Adobe", description="Ask Adobe to compile the library and wait until Adobe reports Succeeded."),
    ]

    implementation_steps = (
        (
            aep_heal_steps
            if is_heal_deploy
            else [
                ImplementationStep(id="auth", name="Authentication", description=MSG_AUTHENTICATE_WITH_ADOBE_IMS_TO_GET_ACCESS_TOKEN),
                ImplementationStep(id="tenant_id", name="Retrieve Tenant ID", description="Retrieve AEP tenant ID from schema registry stats."),
                ImplementationStep(id="datatypes", name="Create Datatypes", description="Create AEP datatypes based on selected Define Goals modules."),
                ImplementationStep(id="fieldgroup", name="Create Field Group", description="Create a tenant field group using selected datatype references."),
                ImplementationStep(id="schema", name="Create Web Event Schema", description="Create Web Event Schema with standard and custom field group refs."),
                ImplementationStep(id="dataset", name="Create Web Event Dataset", description="Create dataset bound to the created Web Event Schema."),
                ImplementationStep(id="datastream", name="Create Data Link (Datastream)", description="Create the AEP datastream, enable the Experience Platform service, and bind the Web Event dataset."),
                ImplementationStep(id="property", name="Create Launch Property", description="Create or reuse the Adobe Launch property for the Web SDK tags."),
                ImplementationStep(id="websdk_extension", name="Install Web SDK Extension", description="Install the Adobe Experience Platform Web SDK (alloy) extension and bind the datastream."),
                ImplementationStep(id="xdm_data_elements", name="Create XDM Data Elements", description="Create XDM data elements for the Web SDK rules."),
                ImplementationStep(id="websdk_rules", name="Create Web SDK Rules", description="Create Web SDK send-event rules from the saved goals."),
                ImplementationStep(id="library_prepare", name="Prepare Publish Library", description="Pick the target Launch environment and create or join the library that will carry the changes."),
                ImplementationStep(id="library_revisions", name="Prepare Resource Revisions", description="Snapshot point-in-time revisions of the new rules, data elements, and the Web SDK / Core extension dependencies."),
                ImplementationStep(id="library_attach", name="Attach Resources to Library", description="Attach the revisions to the library and record exactly which rows were added for precise rollback."),
                ImplementationStep(id="library_build", name="Build & Publish in Adobe", description="Ask Adobe to compile the library and wait until Adobe reports Succeeded."),
            ]
        )
        if use_aep_websdk_flow
        else launch_steps
    )

    try:
        if is_heal_deploy and not use_aep_websdk_flow:
            from core.heal.launch.deploy.deploy_orchestrator import prepare_heal_deploy_context

            heal_deploy_ctx = prepare_heal_deploy_context(request, autotag_service)
            heal_plan = heal_deploy_ctx.heal_plan
            deploy_xdr_config = heal_deploy_ctx.deploy_xdr_config
            deploy_manifest = heal_deploy_ctx.deploy_manifest
            heal_context = heal_deploy_ctx.heal_context
            try:
                from core.heal.run_logger import HealRunLogger

                launch_heal_run_logger = HealRunLogger(
                    "deploy",
                    platform="launch",
                    property_id=str(request.existing_property_id or "").strip(),
                    correlation_id=str(
                        heal_context.get("correlation_id")
                        or heal_context.get("heal_id")
                        or implementation_id
                        or ""
                    ),
                    environment=normalize_launch_publish_environment(
                        heal_context.get("publish_environment")
                    ),
                    environment_id=str(heal_context.get("publish_environment_id") or "").strip(),
                    config_id=config_id,
                    implementation_id=implementation_id,
                )
                if heal_plan:
                    launch_heal_run_logger.log_plan(
                        heal_plan if isinstance(heal_plan, dict) else {"plan": heal_plan}
                    )
                else:
                    launch_heal_run_logger.log_plan(
                        {
                            "scenario_ids": list(heal_context.get("scenario_ids") or []),
                            "categories": list(heal_context.get("categories") or []),
                            "issue_types": list(heal_context.get("issue_types") or []),
                            "row_keys": list(heal_context.get("row_keys") or []),
                        }
                    )
                _heal_rows_ctx = [
                    r for r in (heal_context.get("heal_rows") or []) if isinstance(r, dict)
                ]
                launch_heal_run_logger.note(
                    f"heal rows received: {len(_heal_rows_ctx)}; "
                    f"scenarios={list(heal_context.get('scenario_ids') or [])}"
                )
            except Exception as heal_log_exc:  # noqa: BLE001
                logger.warning("Launch heal run logger unavailable: %s", heal_log_exc)
                launch_heal_run_logger = None

        skip_adobe_analytics = not (
            (request.report_suite_dev or "").strip()
            or (request.report_suite_staging or "").strip()
            or (request.report_suite_prod or "").strip()
        )

        if is_heal_deploy and not use_aep_websdk_flow:
            from core.heal.launch.core.deploy_plan import (
                heal_selection_requires_tracking_rules,
                infrastructure_heal_requires_pageload_metric,
            )

            if heal_selection_requires_tracking_rules(heal_context) or infrastructure_heal_requires_pageload_metric(
                heal_context
            ):
                rsid_config_error = validate_report_suites_required_for_analytics_heal(
                    request.report_suite_dev,
                    request.report_suite_staging,
                    request.report_suite_prod,
                )
                if rsid_config_error:
                    raise HTTPException(status_code=400, detail=rsid_config_error)
                skip_adobe_analytics = False

        # Initialize the progress in the database with all step definitions
        await update_step_status(config_id, implementation_id, -1, StepStatus.PENDING, initial_steps=implementation_steps)

        # Step 1: Authentication
        await update_step_status(config_id, implementation_id, 0, StepStatus.RUNNING)
        if not use_aep_websdk_flow:
            validate_launch_reactor_credentials(request.credentials)
        access_token = await autotag_service.authenticate(request.credentials)
        await update_step_status(config_id, implementation_id, 0, StepStatus.COMPLETED, {"access_token_retrieved": True})
        if launch_heal_run_logger is not None:
            launch_heal_run_logger.log_step("auth", "completed")

        if (
            is_heal_deploy
            and not use_aep_websdk_flow
            and not skip_adobe_analytics
        ):
            from core.heal.launch.core.deploy_plan import (
                heal_selection_requires_tracking_rules,
                infrastructure_heal_requires_pageload_metric,
            )

            if heal_selection_requires_tracking_rules(heal_context) or infrastructure_heal_requires_pageload_metric(
                heal_context
            ):
                await autotag_service.verify_analytics_report_suites_for_heal(
                    access_token,
                    request.credentials,
                    str(request.existing_property_id or "").strip(),
                    request.report_suite_dev,
                    request.report_suite_staging,
                    request.report_suite_prod,
                )

        if use_aep_websdk_flow:
            if is_heal_deploy:
                # AEP Web SDK targeted auto-heal (parallel branch — leaves the from-scratch
                # setup below untouched). Maps detected aep_* scenarios -> Web SDK fixes and
                # applies them to the connected property via the live RealTagsClient.
                from core.platform.launch.manifest import new_adobe_deploy_manifest
                from core.heal.aep.plan import build_aep_heal_plan
                from core.heal.aep.setup import merge_aep_heal_manifest, run_aep_heal_fix
                from core.platform.aep_websdk.tags_client import get_tags_client
                from core.heal.gap_resolver import new_correlation_id

                heal_config_data = autotag_service._get_config_data(request.xdr_config)
                # Phase 4 preview-then-apply: when the trigger verified a preview fingerprint it
                # threads the verified plan object here — apply THAT verbatim (the plan shown IS
                # the plan run). Without a preview the plan is built exactly as before.
                _preview_plan = (
                    heal_context.pop("preview_plan", None)
                    if isinstance(heal_context, dict)
                    else None
                )
                if isinstance(_preview_plan, dict) and _preview_plan.get("fixes") is not None:
                    aep_heal_plan = _preview_plan
                else:
                    from core.heal.aep.tier2_policy import apply_aep_tier2_gate

                    aep_heal_plan = apply_aep_tier2_gate(
                        build_aep_heal_plan(heal_config_data, heal_context)
                    )
                # Mint a heal correlation id (stamped into the deployed XDM via run_aep_heal_fix)
                # and remember the target URL, so a later read-only /aep/heal-runtime-proof (and the
                # scheduled re-check) can prove THIS heal fired. Both are persisted below.
                heal_correlation_id = new_correlation_id()
                from core.heal.aep.heal_url import resolve_aep_heal_url

                heal_target_url = resolve_aep_heal_url(
                    heal_context if isinstance(heal_context, dict) else {},
                    heal_config_data if isinstance(heal_config_data, dict) else {},
                )
                aep_manifest = new_adobe_deploy_manifest(
                    issue_types=list(heal_context.get("issue_types") or []),
                    categories=list(heal_context.get("categories") or []),
                    scenario_ids=list(heal_context.get("scenario_ids") or []),
                    row_keys=list(heal_context.get("row_keys") or []),
                    property_id=str(request.existing_property_id or "").strip() or None,
                    # Actor + run id: without these every other browser renders
                    # AEP heals as "Unknown user" (live viewer pass, 2026-07-12),
                    # and the UI falls back to the config's LATEST stamp — which
                    # can belong to a killed run that never deployed.
                    healed_by_email=str(request.healed_by_email or "").strip() or None,
                    healed_by_user_id=request.healed_by_user_id,
                )
                aep_manifest["implementation_id"] = implementation_id
                # Notebook, not sticky note: seed the fresh manifest with the previous
                # heal's entries, otherwise a second Auto Heal Now erases the record of
                # the first — its rule keeps firing but can never be rolled back
                # (5 orphaned click rules observed live 2026-07-06).
                previous_heal_manifest = None
                with DatabaseSessionManager() as db:
                    prior_config = db.get(AutotagConfigureDB, config_id)
                    if prior_config and isinstance(prior_config.completion_details, dict):
                        previous_heal_manifest = prior_config.completion_details.get(
                            "aep_heal_manifest"
                        )
                aep_manifest = merge_aep_heal_manifest(previous_heal_manifest, aep_manifest)
                from core.heal.aep.run_logger import AepHealRunLogger, LoggingTagsClient

                heal_run_logger = AepHealRunLogger(
                    "deploy",
                    property_id=str(request.existing_property_id or "").strip(),
                    correlation_id=heal_correlation_id,
                    environment=normalize_launch_publish_environment(
                        heal_context.get("publish_environment")
                    ),
                    environment_id=str(heal_context.get("publish_environment_id") or "").strip(),
                    config_id=config_id,
                    implementation_id=implementation_id,
                )
                heal_run_logger.log_plan(aep_heal_plan)
                from core.heal.manifest import as_nested_buckets

                carried_active_rules = [
                    r
                    for r in as_nested_buckets(
                        aep_manifest, field="created", platform="aep_websdk"
                    ).get("rules")
                    or []
                    if not r.get("rolled_back")
                ]
                if carried_active_rules:
                    heal_run_logger.note(
                        f"carried forward {len(carried_active_rules)} active rule(s) "
                        "from previous heals: "
                        + ", ".join(
                            str(r.get("name") or r.get("id")) for r in carried_active_rules
                        )
                    )
                # Selector coverage diagnostic (Phase 3): a low "with selector" count means
                # the frontend sent address-less rows -> the plan degrades to grouped rules.
                _heal_rows_ctx = [
                    r for r in (heal_context.get("heal_rows") or []) if isinstance(r, dict)
                ]
                _rows_with_selector = sum(
                    1 for r in _heal_rows_ctx
                    if str(((r.get("element_metadata") or {}) or {}).get("selector") or "").strip()
                )
                heal_run_logger.note(
                    f"heal rows received: {len(_heal_rows_ctx)}; "
                    f"with element selector: {_rows_with_selector}"
                )

                heal_tags_client = LoggingTagsClient(
                    get_tags_client(
                        service=autotag_service,
                        access_token=access_token,
                        credentials=request.credentials,
                    ),
                    heal_run_logger,
                )
                from env_defaults import env_aep_tenant

                # Advance the short heal step list as the engine reports; auth (index 0)
                # was already reported above. Ids match aep_heal_steps + run_aep_heal_fix.
                _aep_heal_step_index = {
                    "datastream_bind": 1,
                    "extension": 2,
                    "data_element": 3,
                    "rule": 4,
                    "library_prepare": 5,
                    "library_revisions": 6,
                    "library_attach": 7,
                    "library_build": 8,
                }

                async def _report_aep_heal_step(step_id, status, result=None):
                    heal_run_logger.log_step(str(step_id), str(status), result)
                    index = _aep_heal_step_index.get(str(step_id))
                    if index is None:
                        return
                    if status == "failed":
                        await update_step_status(
                            config_id, implementation_id, index, StepStatus.ERROR,
                            error=str((result or {}).get("error") or "Step failed"),
                        )
                        return
                    step_status = (
                        StepStatus.RUNNING if status == "running" else StepStatus.COMPLETED
                    )
                    await update_step_status(
                        config_id, implementation_id, index, step_status, result
                    )

                schema_id = str(heal_context.get("aep_schema_id") or "").strip()
                schema_version = str(heal_context.get("aep_schema_version") or "1.0").strip() or "1.0"
                sandbox_name = str(heal_context.get("aep_sandbox_name") or "").strip()
                datastream_id = str(heal_context.get("datastream_id") or "").strip()
                dataset_id = str(heal_context.get("aep_dataset_id") or "").strip()

                from core.platform.aep_websdk.aep_client import resolve_aep_client

                # App Integrations ensure may seed IMS/Launch credentials without an XDM
                # schema/dataset. Provision the same Web Events stack Configure creates
                # (datatypes → field group → schema → dataset) when either id is missing.
                if not schema_id or not dataset_id:
                    if not sandbox_name:
                        raise HTTPException(
                            status_code=400,
                            detail=(
                                "AEP sandbox name is required to provision the Web Event "
                                "schema/dataset during auto-heal. Connect AEP under "
                                "Configuration → App Integrations with a sandbox, then retry."
                            ),
                        )
                    from core.deploy.orchestrator import _detect_aep_modules_from_goals
                    from core.platform.aep_websdk.cloud_setup import ensure_aep_web_event_schema_for_connect
                    from core.platform.aep_websdk.config import resolve_aep_cloud_binding

                    heal_aep_client_for_stack = await resolve_aep_client(
                        request.credentials,
                        sandbox_name,
                        service=autotag_service,
                        access_token=access_token,
                        mock_datastream_id=datastream_id or None,
                    )
                    project_title = str(
                        (heal_config_data or {}).get("project_title")
                        or (heal_config_data or {}).get("project_name")
                        or "Project"
                    ).strip()
                    logger.info(
                        "AEP heal: provisioning Web Event schema/dataset "
                        "(schema_id=%s dataset_id=%s config_id=%s)",
                        schema_id or "(missing)",
                        dataset_id or "(missing)",
                        config_id,
                    )
                    try:
                        stack_result = await ensure_aep_web_event_schema_for_connect(
                            aep_client=heal_aep_client_for_stack,
                            autotag_service=autotag_service,
                            access_token=access_token,
                            launch_credentials=request.credentials,
                            property_id=str(request.existing_property_id or "").strip(),
                            project_title=project_title,
                            selected_modules=_detect_aep_modules_from_goals(heal_config_data or {}),
                            existing_binding=resolve_aep_cloud_binding(
                                {
                                    "aep_schema_id": schema_id,
                                    "aep_schema_version": schema_version,
                                    "aep_dataset_id": dataset_id,
                                    "aep_tenant": str(heal_context.get("aep_tenant") or "").strip(),
                                }
                            ),
                        )
                    except HTTPException:
                        raise
                    except Exception as exc:
                        logger.error(
                            "AEP heal schema/dataset provisioning failed: %s",
                            exc,
                            exc_info=True,
                        )
                        raise HTTPException(
                            status_code=502,
                            detail=(
                                "Could not create or reuse the Web Events XDM schema/dataset "
                                f"during Auto Heal. {exc}"
                            ),
                        ) from exc
                    schema_id = str(stack_result.get("schema_id") or schema_id).strip()
                    dataset_id = str(stack_result.get("dataset_id") or dataset_id).strip()
                    if stack_result.get("schema_version"):
                        schema_version = (
                            str(stack_result.get("schema_version") or schema_version).strip()
                            or schema_version
                        )
                    tenant_id = str(stack_result.get("tenant_id") or "").strip()
                    if tenant_id:
                        heal_context["aep_tenant"] = tenant_id
                    if not schema_id:
                        raise HTTPException(
                            status_code=502,
                            detail=(
                                "AEP Auto Heal could not resolve an XDM schema id after "
                                "provisioning. Check App Integrations credentials and sandbox, then retry."
                            ),
                        )
                    if not dataset_id:
                        raise HTTPException(
                            status_code=502,
                            detail=(
                                "AEP Auto Heal could not resolve a Web Event dataset id after "
                                "provisioning. Check App Integrations credentials and sandbox, then retry."
                            ),
                        )
                    heal_context["aep_dataset_id"] = dataset_id
                    heal_context["aep_schema_id"] = schema_id
                    heal_context["aep_schema_version"] = schema_version
                    with DatabaseSessionManager() as db:
                        cfg = db.get(AutotagConfigureDB, config_id)
                        if cfg:
                            try:
                                stored_schema = json.loads(cfg.auto_tag_schema_details or "{}")
                            except json.JSONDecodeError:
                                stored_schema = {}
                            stored_schema["aep_schema_id"] = schema_id
                            stored_schema["aep_schema_version"] = schema_version
                            stored_schema["aep_dataset_id"] = dataset_id
                            if stack_result.get("dataset_name"):
                                stored_schema["aep_dataset_name"] = stack_result["dataset_name"]
                            if stack_result.get("schema_title"):
                                stored_schema["aep_schema_title"] = stack_result["schema_title"]
                            if tenant_id:
                                stored_schema["aep_tenant"] = tenant_id
                            cfg.auto_tag_schema_details = json.dumps(stored_schema)
                            cfg.updated_at = datetime.now(timezone.utc)
                            db.add(cfg)
                            db.commit()
                    logger.info(
                        "AEP heal: schema/dataset ready schema_id=%s… dataset_id=%s… source=%s",
                        schema_id[:24] if len(schema_id) > 24 else schema_id,
                        dataset_id[:12] if len(dataset_id) > 12 else dataset_id,
                        stack_result.get("source"),
                    )

                heal_aep_client = await resolve_aep_client(
                    request.credentials,
                    sandbox_name,
                    service=autotag_service,
                    access_token=access_token,
                    mock_datastream_id=datastream_id or None,
                )

                try:
                    aep_heal_result = await run_aep_heal_fix(
                        heal_tags_client,
                        heal_plan=aep_heal_plan,
                        manifest=aep_manifest,
                        property_id=str(request.existing_property_id or "").strip(),
                        datastream_id=datastream_id,
                        dataset_id=dataset_id,
                        aep_client=heal_aep_client,
                        environment=normalize_launch_publish_environment(
                            heal_context.get("publish_environment")
                        ),
                        environment_id=str(heal_context.get("publish_environment_id") or "").strip(),
                        correlation_id=heal_correlation_id,
                        tenant=str(heal_context.get("aep_tenant") or "").strip() or env_aep_tenant(),
                        schema_id=schema_id,
                        schema_version=schema_version,
                        sandbox_name=sandbox_name,
                        on_step=_report_aep_heal_step,
                    )
                except Exception as heal_exc:
                    heal_run_logger.log_error(f"deploy failed: {heal_exc}")
                    heal_run_logger.log_manifest(aep_manifest, label="manifest at failure")
                    heal_run_logger.finish({"error": str(heal_exc)}, success=False)
                    raise
                heal_run_logger.log_manifest(aep_manifest)
                heal_run_logger.finish(aep_heal_result)
                with DatabaseSessionManager() as db:
                    config = db.get(AutotagConfigureDB, config_id)
                    if config:
                        config.auto_tag_status = StepStatus.COMPLETED.value
                        # Count only ACTIVE entries — the merged manifest also carries
                        # rolled-back history rows.
                        from core.heal.manifest import as_nested_buckets, finalize_manifest_for_storage

                        _created_bucket = as_nested_buckets(
                            aep_manifest, field="created", platform="aep_websdk"
                        )
                        config.rules_count = len([
                            r for r in _created_bucket.get("rules") or []
                            if not r.get("rolled_back")
                        ])
                        config.data_elements_count = len([
                            d for d in _created_bucket.get("data_elements") or []
                            if not d.get("rolled_back")
                        ])
                        heal_mode = str(
                            aep_heal_result.get("execution_mode")
                            or aep_heal_result.get("mode")
                            or aep_manifest.get("execution_mode")
                            or "live"
                        ).strip().lower()
                        # This implementation branch performs only the heal APPLY + publish.
                        # Proof (runtime tracking verification) is deferred/handled elsewhere,
                        # so we must never store "verified" here without evidence.
                        manifest_status = "published_unverified"
                        aep_manifest = finalize_manifest_for_storage(
                            aep_manifest,
                            platform="aep_websdk",
                            heal_id=aep_manifest.get("heal_id") or implementation_id,
                            project_id=getattr(config, "project_id", None),
                            status=manifest_status,
                        )
                        config.completion_details = {
                            "flow": "aep_websdk_heal",
                            "heal_plan": aep_heal_plan,
                            "heal_result": aep_heal_result,
                            "aep_heal_manifest": aep_manifest,
                            "correlation_id": heal_correlation_id,
                            "heal_url": heal_target_url,
                            "implementation_completed_at": datetime.now(timezone.utc).isoformat(),
                        }
                        # Finalize the step progress (mirrors the Launch-path finalize) — without
                        # this the progress dialog polls forever even though the heal is done.
                        # Steps a given plan never runs (e.g. no data_element on a Tier-2-only
                        # heal) are completed here so the dialog can reach 100%.
                        try:
                            heal_impl_results = (
                                json.loads(config.implementation_results)
                                if config.implementation_results
                                else {}
                            )
                        except (json.JSONDecodeError, TypeError):
                            heal_impl_results = {}
                        heal_impl_results["implementation_id"] = implementation_id
                        for heal_step in heal_impl_results.get("steps", []) or []:
                            if (
                                isinstance(heal_step, dict)
                                and heal_step.get("status") != StepStatus.COMPLETED.value
                            ):
                                heal_step["status"] = StepStatus.COMPLETED.value
                                heal_step.setdefault(
                                    "completed_at", datetime.now(timezone.utc).isoformat()
                                )
                        heal_impl_results["status"] = StepStatus.COMPLETED.value
                        heal_impl_results["implementation_finalized"] = True
                        heal_impl_results["current_step"] = heal_impl_results.get(
                            "total_steps", len(heal_impl_results.get("steps", []))
                        )
                        config.implementation_results = json.dumps(heal_impl_results)
                        config.updated_at = datetime.now(timezone.utc)
                        db.add(config)
                        from core.heal.aep.setup import record_aep_project_history

                        _heal_ctx = heal_context if isinstance(heal_context, dict) else {}
                        record_aep_project_history(
                            config,
                            action="heal",
                            status="completed",
                            implementation_id=implementation_id,
                            actor_user_id=request.healed_by_user_id,
                            actor_email=str(request.healed_by_email or "").strip() or None,
                            row_keys=list(_heal_ctx.get("row_keys") or []),
                            scenario_ids=list(_heal_ctx.get("scenario_ids") or []),
                            execution_details={
                                "status": manifest_status,
                                "created": aep_manifest.get("created"),
                                "updated": aep_manifest.get("updated"),
                                "rolled_back": aep_manifest.get("rolled_back"),
                            },
                        )
                logger.info(
                    "AEP Web SDK heal implementation %s completed (mock=%s, fixes=%s).",
                    implementation_id,
                    aep_heal_result.get("mock"),
                    len(aep_heal_result.get("applied") or []),
                )
                return

            # WBS 1.4: route AEP cloud calls through the AEPClient (mock vs live per
            # AEP_MODE / preflight). With the current key (AEP Platform 403) `auto`
            # resolves to MockAEPClient, so these steps are *simulated* and the deploy
            # no longer dead-ends at the tenant step; AEP entitlement flips them live
            # with no code change here. The cloud sequence itself lives in the
            # unit-tested services.aep_cloud_setup helper.
            from core.platform.aep_websdk.aep_client import resolve_aep_client
            from core.platform.aep_websdk.cloud_setup import run_aep_cloud_setup
            from core.platform.aep_websdk.config import resolve_sandbox_name

            config_data = autotag_service._get_config_data(request.xdr_config)
            sandbox_name = resolve_sandbox_name(config_data)
            project_title = str(config_data.get("project_title") or "Project").strip()
            selected_modules = _detect_aep_modules_from_goals(config_data)

            aep_client = await resolve_aep_client(
                request.credentials,
                sandbox_name,
                service=autotag_service,
                access_token=access_token,
            )

            _aep_step_index = {
                "tenant_id": 1,
                "datatypes": 2,
                "fieldgroup": 3,
                "schema": 4,
                "dataset": 5,
                "datastream": 6,
            }

            async def _report_aep_step(step_id, status, result=None):
                index = _aep_step_index[step_id]
                step_status = (
                    StepStatus.RUNNING if status == "running" else StepStatus.COMPLETED
                )
                await update_step_status(
                    config_id, implementation_id, index, step_status, result
                )

            cloud = await run_aep_cloud_setup(
                aep_client,
                project_title=project_title,
                selected_modules=selected_modules,
                sandbox_name=sandbox_name,
                on_step=_report_aep_step,
            )

            # WBS 2.0: unified path — after the AEP cloud setup, run the Tags sub-flow
            # (Web SDK extension + XDM rules + build/publish) on the SAME deploy, through
            # the live RealTagsClient. Use a designated throwaway test property only.
            from core.platform.aep_websdk.tags_client import get_tags_client
            from core.platform.aep_websdk.tags_setup import run_websdk_tags_setup

            tags_client = get_tags_client(
                service=autotag_service,
                access_token=access_token,
                credentials=request.credentials,
            )

            _tags_step_index = {
                "property": 7,
                "websdk_extension": 8,
                "xdm_data_elements": 9,
                "websdk_rules": 10,
                "library_prepare": 11,
                "library_revisions": 12,
                "library_attach": 13,
                "library_build": 14,
            }

            async def _report_tags_step(step_id, status, result=None):
                index = _tags_step_index[step_id]
                step_status = (
                    StepStatus.RUNNING if status == "running" else StepStatus.COMPLETED
                )
                await update_step_status(
                    config_id, implementation_id, index, step_status, result
                )

            tags_domain = str(config_data.get("project_domain") or "").strip() or "example.com"
            configured_property_id = normalize_launch_property_id(request.existing_property_id)
            if not configured_property_id:
                configured_property_id = resolve_configured_launch_property_id(config_data)
            configured_datastream_id = str(
                cloud.get("datastream_id") or config_data.get("datastream_id") or ""
            ).strip()
            tags = await run_websdk_tags_setup(
                tags_client,
                project_title=project_title,
                domain=tags_domain,
                datastream_id=configured_datastream_id,
                property_id=configured_property_id,
                selected_modules=selected_modules,
                on_step=_report_tags_step,
            )

            with DatabaseSessionManager() as db:
                config = db.get(AutotagConfigureDB, config_id)
                if config:
                    config.auto_tag_status = StepStatus.COMPLETED.value
                    config.data_elements_count = len(tags.get("data_element_ids") or {})
                    config.rules_count = len(tags.get("rule_ids") or {})
                    config.extensions_count = 1 if tags.get("extension_id") else 0
                    config.environments_created = 0
                    config.completion_details = {
                        **cloud,
                        "tags": tags,
                        "property_id": tags.get("property_id"),
                        "extension_id": tags.get("extension_id"),
                        "data_element_ids": tags.get("data_element_ids"),
                        "rule_ids": tags.get("rule_ids"),
                        "library_id": tags.get("library_id"),
                        "implementation_completed_at": datetime.now(timezone.utc).isoformat(),
                    }
                    config.updated_at = datetime.now(timezone.utc)
                    db.add(config)
            logger.info(
                f"AEP Web SDK (unified cloud + tags) implementation {implementation_id} completed successfully."
            )
            return

        # Step 2: Property Creation (or reuse connected property for Auto-Heal)
        await update_step_status(config_id, implementation_id, 1, StepStatus.RUNNING)
        domain = autotag_service._get_config_data(deploy_xdr_config).get("project_domain", "example.com")
        existing_property_id = normalize_launch_property_id(request.existing_property_id)
        if is_heal_deploy and existing_property_id:
            if not is_usable_launch_property_id(existing_property_id):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Adobe Launch property is not configured. Select an existing Launch property "
                        "in Auto-Tag configuration and save before Auto-Heal."
                    ),
                )
            await autotag_service.get_launch_property(
                access_token, request.credentials, existing_property_id
            )
            property_id = existing_property_id
            logger.info(
                "Adobe heal deploy using existing property_id=%s for implementation %s",
                property_id,
                implementation_id,
            )
            if launch_heal_run_logger is not None:
                launch_heal_run_logger.note(f"reusing existing property_id={property_id}")
                launch_heal_run_logger.log_step("property", "completed", {"property_id": property_id})
        else:
            property_name = autotag_service.generate_property_name(deploy_xdr_config)
            property_result = await autotag_service.create_property(
                access_token, request.credentials, property_name, domain
            )
            property_id = property_result["data"]["id"]
        await update_step_status(
            config_id,
            implementation_id,
            1,
            StepStatus.COMPLETED,
            {"property_id": property_id, "reused_existing_property": bool(is_heal_deploy and existing_property_id)},
        )
        
        # Step 3: Extension Creation — install any missing required extensions before continuing
        await update_step_status(config_id, implementation_id, 2, StepStatus.RUNNING)
        logger.info(f"Starting Extension Creation for implementation {implementation_id}")
        observed_data_layer_name = resolve_observed_data_layer_name(
            autotag_service._get_config_data(deploy_xdr_config)
        )
        if observed_data_layer_name:
            logger.info(
                "Site-observed data layer global from contract provenance: %s",
                observed_data_layer_name,
            )
        extension_ids, extensions_result = await autotag_service.ensure_required_launch_extensions(
            access_token,
            request.credentials,
            property_id,
            request.report_suite_dev,
            request.report_suite_staging,
            request.report_suite_prod,
            skip_adobe_analytics=skip_adobe_analytics,
            data_layer_name=observed_data_layer_name,
            deploy_manifest=deploy_manifest,
        )
        if launch_heal_run_logger is not None and isinstance(deploy_manifest, dict):
            updated_extensions = (deploy_manifest.get("updated") or {}).get("extensions") or []
            if updated_extensions:
                launch_heal_run_logger.note(
                    "extensions patched for heal: "
                    f"{[str(item.get('name') or item.get('id')) for item in updated_extensions]}"
                )

        logger.info(f"🔧 Extensions created/verified: {len(extensions_result)} newly installed")
        logger.info(f"🔧 Extension IDs mapping: {extension_ids}")

        core_extension = extension_ids.get("core")
        missing = missing_required_launch_extension_keys(
            extension_ids,
            skip_adobe_analytics=skip_adobe_analytics,
        )
        if missing:
            logger.warning(f"🔧 Required extensions still missing after install: {missing}")
        logger.info(f"🔧 Extension IDs after reconcile: {extension_ids}")

        if not extension_ids.get("client-data-layer"):
            logger.error(
                "Could not resolve client-data-layer extension ID. "
                f"Installed extension names: {[k for k in extension_ids if k not in EXTENSION_NAME_TO_CANONICAL.values()]}"
            )
            raise HTTPException(
                status_code=500,
                detail=(
                    "Adobe Client Data Layer extension is required but could not be installed on this Launch property. "
                    "Confirm the Adobe Client Data Layer package is available in your Launch company, "
                    "then retry deploy."
                ),
            )

        await update_step_status(
            config_id,
            implementation_id,
            2,
            StepStatus.COMPLETED,
            {
                "extensions_created": len(extensions_result),
                "core_found": bool(core_extension),
                "extension_ids": extension_ids,
            },
        )

        # Step 4: Data Element Creation
        await update_step_status(config_id, implementation_id, 3, StepStatus.RUNNING)
        logger.info(f"Starting Data Element Creation for implementation {implementation_id}")
        data_elements_to_create = autotag_service.extract_data_elements(deploy_xdr_config)
        logger.info(f"Extracted {len(data_elements_to_create)} data elements for implementation {implementation_id}")

        # Create a map for quick lookup: eVar/prop name -> full_data_element_name
        # The 'name' field in data_elements_to_create contains the full name like "01|Global|FormName"
        # The 'evar_name' / 'prop_name' is the friendly name like "eVar41" / "prop1"
        from core.platform.launch.rule_components import data_element_map_key

        data_elements_map: Dict[str, str] = {}
        for de in data_elements_to_create:
            de_name = de.get("name")
            if not de_name:
                continue
            kpi_name = str(de.get("kpi_name") or "").strip()
            for key_field in ("evar_name", "prop_name"):
                var_name = de.get(key_field)
                if not var_name:
                    continue
                composite_key = data_element_map_key(kpi_name, str(var_name))
                data_elements_map[composite_key] = de_name
                if composite_key != str(var_name):
                    data_elements_map.setdefault(str(var_name), de_name)
        logger.info(f"Generated data elements map: {data_elements_map}")

        if not data_elements_to_create:
            logger.warning(f"No data elements to create for implementation {implementation_id}. Skipping data element creation.")
        
        # Use the canonical 'client-data-layer' key to get the ID
        client_data_layer_id_for_data_elements = extension_ids.get('client-data-layer')
        if not client_data_layer_id_for_data_elements:
            logger.error("Cannot create data elements: client-data-layer extension ID not found.")
            raise HTTPException(status_code=500, detail="Client data layer extension not found for data element creation.")

        reuse_launch_entities = heal_deploy_ctx.reuse_launch_entities if heal_deploy_ctx else False
        skip_global_rule_creation = False
        if existing_property_id:
            skip_global_rule_creation = await autotag_service.property_has_global_pageload_rule(
                access_token,
                request.credentials,
                property_id,
            )
            if heal_deploy_ctx is not None:
                heal_deploy_ctx.heal_skip_global_rule = skip_global_rule_creation
        from core.platform.launch.rule_components import resolve_global_page_beacon_exists

        # When skip is False this batch creates/repairs Global Page View + Send Beacon.
        # Pageload metrics stay append-to-list and must not double-send.
        global_page_beacon_exists = resolve_global_page_beacon_exists(
            skip_global_rule_creation=skip_global_rule_creation,
        )
        logger.info(
            "Pageload baseline: skip_global_rule=%s global_page_beacon_exists=%s "
            "(metric rules use append-to-list when True)",
            skip_global_rule_creation,
            global_page_beacon_exists,
        )
        data_element_results = await autotag_service.create_data_elements(
            access_token,
            request.credentials,
            property_id,
            client_data_layer_id_for_data_elements,
            data_elements_to_create,
            reuse_existing=reuse_launch_entities,
            deploy_manifest=deploy_manifest,
        )
        logger.info(f"Finished Data Element Creation for implementation {implementation_id}. Created {len(data_element_results)} data elements.")
        await update_step_status(config_id, implementation_id, 3, StepStatus.COMPLETED, {"data_elements_created": len(data_element_results)})

        # Step 5: Rule Creation (Adobe Analytics actions require the Analytics extension)
        await update_step_status(config_id, implementation_id, 4, StepStatus.RUNNING)
        logger.info(f"Starting Rule Creation for implementation {implementation_id}")
        rules_to_create = autotag_service.extract_rules(deploy_xdr_config)
        logger.info(f"Extracted {len(rules_to_create)} rules for implementation {implementation_id}")
        if is_heal_deploy and not use_aep_websdk_flow:
            from core.heal.launch.core.deploy_plan import (
                filter_rules_for_heal_selection,
                heal_selection_requires_tracking_rules,
                infrastructure_heal_requires_pageload_metric,
            )

            before_count = len(rules_to_create)
            rules_to_create = filter_rules_for_heal_selection(rules_to_create, heal_context)
            if len(rules_to_create) != before_count:
                logger.info(
                    "Heal selection filtered extracted rules from %s to %s for implementation %s",
                    before_count,
                    len(rules_to_create),
                    implementation_id,
                )

            if (
                heal_selection_requires_tracking_rules(heal_context)
                or infrastructure_heal_requires_pageload_metric(heal_context)
            ) and not rules_to_create:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "No Adobe Launch tracking rules could be generated for the selected heal issues. "
                        "Define Goals must include metrics with events and datalayer_event_name — "
                        "data elements alone are not enough to create rules."
                    ),
                )
            send_beacon_readiness_error = validate_rules_send_beacon_readiness(
                rules_to_create,
                global_page_beacon_exists=global_page_beacon_exists,
            )
            if send_beacon_readiness_error:
                raise HTTPException(status_code=400, detail=send_beacon_readiness_error)
            known_de_names = {
                str(item.get("name") or "").strip()
                for item in data_elements_to_create
                if str(item.get("name") or "").strip()
            }
            de_dependency_error = validate_data_element_dependencies(
                rules_to_create,
                data_elements_map,
                known_data_element_names=known_de_names,
            )
            if de_dependency_error:
                raise HTTPException(status_code=400, detail=de_dependency_error)
            mapping_error = validate_analytics_mapping_completeness(
                rules_to_create,
                data_elements_map,
                global_page_beacon_exists=global_page_beacon_exists,
            )
            if mapping_error:
                raise HTTPException(status_code=400, detail=mapping_error)
        send_beacon_plan_summary = summarize_heal_send_beacon_plan(
            rules_to_create,
            global_page_beacon_exists=global_page_beacon_exists,
        )
        if skip_adobe_analytics:
            logger.info(
                f"No report suite IDs; skipping Launch rule creation for implementation {implementation_id} (Web SDK path)."
            )
            rules_results = []
        else:
            if not rules_to_create:
                logger.warning(
                    f"No rules to create for implementation {implementation_id}; creating default global rule only."
                )
            rules_results = await autotag_service.create_rules(
                access_token,
                request.credentials,
                property_id,
                extension_ids,
                rules_to_create,
                domain,
                data_elements_map,
                skip_global_rule_creation=skip_global_rule_creation,
                global_page_beacon_exists=global_page_beacon_exists,
                reuse_existing=reuse_launch_entities,
                deploy_manifest=deploy_manifest,
                fail_on_rule_error=bool(is_heal_deploy and existing_property_id),
            )
        logger.info(f"Finished Rule Creation for implementation {implementation_id}. Created {len(rules_results)} rules.")
        send_beacon_verification: Dict[str, Any] = {}
        if is_heal_deploy and not skip_adobe_analytics and rules_to_create and rules_results:
            send_beacon_verification = await autotag_service.verify_heal_rules_send_beacon_components(
                access_token,
                request.credentials,
                rules_to_create,
                rules_results,
                global_page_beacon_exists=global_page_beacon_exists,
            )
        await update_step_status(
            config_id,
            implementation_id,
            4,
            StepStatus.COMPLETED,
            {
                "rules_created": len(rules_results),
                "send_beacon_plan": send_beacon_plan_summary,
                "send_beacon_verification": send_beacon_verification,
            },
        )
        
        # Step 6: Create Environments (or reuse existing for Auto-Heal)
        library_build_result: Dict[str, Any] = {}
        heal_needs_publish = True
        if is_heal_deploy:
            from core.heal.launch.deploy.deploy_orchestrator import (
                resolve_heal_needs_publish,
            )

            configure_only = bool(
                heal_deploy_ctx.configure_only if heal_deploy_ctx is not None else False
            )
            heal_needs_publish = resolve_heal_needs_publish(
                deploy_manifest,
                configure_only=configure_only,
            )
            if heal_deploy_ctx is not None:
                heal_deploy_ctx.heal_needs_publish = heal_needs_publish

        if is_heal_deploy and not heal_needs_publish:
            from core.heal.launch.deploy.deploy_orchestrator import build_skipped_library_result

            skip_reason = (
                "configure_only"
                if heal_deploy_ctx and heal_deploy_ctx.configure_only
                else "no_publishable_changes"
            )
            logger.info(
                "Skipping Launch library publish for heal %s (reason=%s)",
                implementation_id,
                skip_reason,
            )
            await update_step_status(
                config_id,
                implementation_id,
                5,
                StepStatus.COMPLETED,
                {"skipped": True, "reason": skip_reason},
            )
            library_build_result = build_skipped_library_result(
                reason=skip_reason,
                rules_to_create=rules_to_create,
                rules_results=rules_results,
                data_element_results=data_element_results,
            )
            await update_step_status(
                config_id,
                implementation_id,
                6,
                StepStatus.COMPLETED,
                library_build_result,
            )
            if launch_heal_run_logger is not None:
                launch_heal_run_logger.note(f"library publish skipped ({skip_reason})")
                launch_heal_run_logger.log_step(
                    "library_build",
                    "completed",
                    {"skipped": True, "reason": skip_reason},
                )
            environments_result = []
            environment_details = {}
            if property_id:
                environments_result = await autotag_service.list_property_environments(
                    access_token, request.credentials, property_id
                )
                if environments_result:
                    environment_details = autotag_service.generate_environment_details(
                        environments_result
                    )
        else:
            await update_step_status(config_id, implementation_id, 5, StepStatus.RUNNING)
            if is_heal_deploy and existing_property_id:
                environments_result = await autotag_service.list_property_environments(
                    access_token, request.credentials, property_id
                )
                if not environments_result:
                    environments_result = await autotag_service.create_environments(
                        access_token, request.credentials, property_id
                    )
            else:
                environments_result = await autotag_service.create_environments(
                    access_token, request.credentials, property_id
                )
            environment_details = autotag_service.generate_environment_details(environments_result)
            await update_step_status(config_id, implementation_id, 5, StepStatus.COMPLETED, {"environments_created": len(environments_result), "environment_details": environment_details, "environments": environments_result})

            if is_heal_deploy:
                from core.heal.launch.deploy.deploy_orchestrator import run_heal_library_publish

                await update_step_status(config_id, implementation_id, 6, StepStatus.RUNNING)
                library_build_result = await run_heal_library_publish(
                    autotag_service,
                    access_token=access_token,
                    credentials=request.credentials,
                    property_id=property_id,
                    environments_result=environments_result,
                    heal_context=heal_context,
                    deploy_manifest=deploy_manifest or {},
                    rules_to_create=rules_to_create,
                    rules_results=rules_results,
                    data_element_results=data_element_results,
                )
                await update_step_status(
                    config_id,
                    implementation_id,
                    6,
                    StepStatus.COMPLETED,
                    library_build_result,
                )
                if launch_heal_run_logger is not None:
                    launch_heal_run_logger.log_step(
                        "library_build",
                        "completed",
                        library_build_result if isinstance(library_build_result, dict) else None,
                    )

        # Final step: Mark implementation as complete and store all data
        with DatabaseSessionManager() as db:
            config = db.get(AutotagConfigureDB, config_id)
            if config:
                config.auto_tag_status = StepStatus.COMPLETED.value
                config.data_elements_count = len(data_element_results)
                config.rules_count = len(rules_results)
                config.extensions_count = len(extension_ids)
                config.environments_created = len(environments_result)
                stored_environment_details = (
                    config.environment_details if isinstance(config.environment_details, dict) else {}
                )
                resolved_environment_details = environment_details or stored_environment_details
                config.environment_details = resolved_environment_details
                resolved_head_tag_scripts = (
                    resolved_environment_details.get("head_tag_scripts")
                    or config.head_tag_scripts
                    or {}
                )
                config.head_tag_scripts = resolved_head_tag_scripts
                config.script_data = {
                    "environments": resolved_environment_details.get("environments") or [],
                    "scripts": resolved_head_tag_scripts,
                }
                completion_details = {
                    "implementation_id": implementation_id,
                    "property_id": property_id,
                    "extension_ids": extension_ids,
                    "data_elements_created": len(data_element_results),
                    "rules_created": len(rules_results),
                    "environments_created": len(environments_result),
                    "implementation_completed_at": datetime.now(timezone.utc).isoformat(),
                    **(
                        {
                            "heal_context": heal_context,
                            "heal_plan": {
                                "scenario_ids": (heal_plan or {}).get("scenario_ids"),
                                "form_contexts": (heal_plan or {}).get("form_contexts"),
                                "actions": (heal_plan or {}).get("actions"),
                            },
                            "library_build": library_build_result,
                            "deploy_manifest": deploy_manifest or {},
                        }
                        if is_heal_deploy
                        else {}
                    ),
                }
                from core.platform.launch.manifest import compact_completion_details_for_storage

                config.completion_details = compact_completion_details_for_storage(completion_details)
                try:
                    implementation_results = (
                        json.loads(config.implementation_results)
                        if config.implementation_results
                        else {}
                    )
                except (json.JSONDecodeError, TypeError):
                    implementation_results = {}
                implementation_results["implementation_id"] = implementation_id
                implementation_results["status"] = StepStatus.COMPLETED.value
                implementation_results["implementation_finalized"] = True
                implementation_results["current_step"] = implementation_results.get(
                    "total_steps",
                    len(implementation_results.get("steps", [])),
                )
                config.implementation_results = json.dumps(implementation_results)
                if is_heal_deploy:
                    from core.heal.launch.core.history import (
                        append_adobe_heal_history,
                        build_heal_manifest_from_completion,
                    )

                    if isinstance(deploy_manifest, dict) and property_id:
                        deploy_manifest["property_id"] = property_id
                    heal_manifest = build_heal_manifest_from_completion(
                        heal_context=heal_context,
                        completion_details=completion_details,
                        deploy_manifest=deploy_manifest if isinstance(deploy_manifest, dict) else None,
                        property_id=property_id,
                        healed_by_email=request.healed_by_email,
                        healed_by_user_id=request.healed_by_user_id,
                    )
                    append_adobe_heal_history(
                        config,
                        implementation_id,
                        heal_manifest,
                        actor_email=request.healed_by_email,
                        actor_user_id=request.healed_by_user_id,
                    )
                config.updated_at = datetime.now(timezone.utc)
                db.add(config)
        if launch_heal_run_logger is not None:
            try:
                if deploy_manifest:
                    launch_heal_run_logger.log_manifest(deploy_manifest)
                launch_heal_run_logger.finish(
                    {
                        "property_id": property_id if "property_id" in locals() else None,
                        "library_id": (library_build_result or {}).get("library_id")
                        if "library_build_result" in locals()
                        else None,
                        "publish_status": (library_build_result or {}).get("publish_status")
                        if "library_build_result" in locals()
                        else None,
                        "data_elements": len(data_element_results)
                        if "data_element_results" in locals()
                        else 0,
                        "rules": len(rules_results) if "rules_results" in locals() else 0,
                    },
                    success=True,
                )
            except Exception:  # noqa: BLE001
                pass
        logger.info(f"🚀 Implementation {implementation_id} completed successfully with {len(data_element_results)} data elements and {len(rules_results)} rules.")
        
    except ImplementationCancellationRequested:
        logger.info("Auto Heal implementation %s stopped after cancellation.", implementation_id)
        raise
    except Exception as e:
        if launch_heal_run_logger is not None:
            try:
                launch_heal_run_logger.log_error(
                    f"deploy failed: {format_implementation_error(e)}"
                )
                if deploy_manifest:
                    launch_heal_run_logger.log_manifest(
                        deploy_manifest, label="manifest at failure"
                    )
                launch_heal_run_logger.finish(
                    {"error": format_implementation_error(e)}, success=False
                )
            except Exception:  # noqa: BLE001
                pass
        logger.error(f"❌ Critical error in implementation {implementation_id}: {e}", exc_info=True)
        persist_implementation_failure(config_id, implementation_id, format_implementation_error(e))
        raise

@app.post("/implementations", response_model=Dict[str, str])
@instrument("deploy.start")
async def start_implementation(request: ImplementationRequest, background_tasks: BackgroundTasks):
    """Start the autotag implementation process"""
    implementation_id = str(uuid.uuid4())
    
    # Validate XDR config first
    issues = validate_xdr_structure(request.xdr_config) 
    if issues:
        raise HTTPException(status_code=400, detail=f"XDR configuration validation failed: {', '.join(issues)}")
    
    # Initialize implementation progress
    steps = [
        ImplementationStep(id="auth", name="OAuth Authentication", description="Authenticate with Adobe IMS"),
        ImplementationStep(id="property", name="Create Property", description="Create Adobe Launch property"),
        ImplementationStep(id="extensions", name="Install Extensions", description="Install required extensions"),
        ImplementationStep(id="data_elements", name="Create Data Elements", description="Create data elements from XDR config"),
        ImplementationStep(id="rules", name="Create Rules", description="Create rules and components"),
        ImplementationStep(id="environments", name="Setup Environments", description="Create environments"),
    ]
    
    # Start background task
    background_tasks.add_task(execute_implementation, implementation_id, request, 0)
    
    return {"implementation_id": implementation_id, "status": "started"}

@app.get("/implementations/{implementation_id}", response_model=ImplementationProgress)
async def get_implementation_progress(implementation_id: str):
    """Get implementation progress"""
    # This endpoint is no longer used as progress is handled by the database
    raise HTTPException(status_code=404, detail="Implementation progress is no longer available")

@app.get("/implementations")
async def list_implementations():
    """List all implementations"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.post("/validate-config")
async def validate_xdr_config(xdr_config: Dict[str, Any]):
    """Validate XDR configuration and preview implementation"""
    try:
        # Extract data using the service
        property_name = autotag_service.generate_property_name(xdr_config)
        data_elements = autotag_service.extract_data_elements(xdr_config)
        rules = autotag_service.extract_rules(xdr_config)
        
        # Validate structure
        issues = validate_xdr_structure(xdr_config)
        
        # Calculate statistics
        stats = {
            "property_name": property_name,
            "data_elements_count": len(data_elements),
            "rules_count": len(rules),
            "page_load_rules": len([r for r in rules if _is_pageload_trigger(r["trigger_type"])]),
            "non_page_load_rules": len([r for r in rules if not _is_pageload_trigger(r["trigger_type"])]),
            "unique_events": len(set(r["event_name"] for r in rules)),
            "unique_evars": len(set(de["evar_name"] for de in data_elements if de.get("evar_name"))),
            "data_layer_paths": list(set(de["path"] for de in data_elements))
        }
        
        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "statistics": stats,
            "property_name": property_name,
            "data_elements": data_elements[:10],  # First 10 for preview
            "rules": rules[:10],  # First 10 for preview
            "total_data_elements": len(data_elements),
            "total_rules": len(rules)
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Configuration validation failed: {str(e)}")

@app.delete("/implementations/{implementation_id}")
async def delete_implementation(implementation_id: str):
    """Delete implementation from memory"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.post("/preview-implementation")
async def preview_implementation(xdr_config: Dict[str, Any]):
    """Preview what will be created without executing"""
    try:
        property_name = autotag_service.generate_property_name(xdr_config)
        data_elements = autotag_service.extract_data_elements(xdr_config)
        rules = autotag_service.extract_rules(xdr_config)
        
        # Group data elements by scope
        elements_by_scope = {}
        for element in data_elements:
            scope = element["evar_scope"]
            if scope not in elements_by_scope:
                elements_by_scope[scope] = []
            elements_by_scope[scope].append(element)
        
        # Group rules by trigger type
        rules_by_trigger = {}
        for rule in rules:
            trigger = rule["trigger_type"]
            if trigger not in rules_by_trigger:
                rules_by_trigger[trigger] = []
            rules_by_trigger[trigger].append(rule)
        
        return {
            "property": {
                "name": property_name,
                "domain": xdr_config.get("project_domain", "").replace("www.", ""),
                "platform": xdr_config.get("project_platform", "web")
            },
            "data_elements": {
                "total": len(data_elements),
                "by_scope": {scope: len(elements) for scope, elements in elements_by_scope.items()},
                "elements": data_elements
            },
            "rules": {
                "total": len(rules),
                "by_trigger": {trigger: len(rule_list) for trigger, rule_list in rules_by_trigger.items()},
                "rules": rules
            },
            "extensions": [
                {"name": LABEL_ADOBE_ANALYTICS, "type": "analytics"},
                {"name": "Common Analytics Plugins", "type": "plugins"},
                {"name": "Client Data Layer", "type": "data_layer"}
            ],
            "environments": [
                {"name": "Development", "stage": "development"},
                {"name": "Staging", "stage": "staging"},
                {"name": "Production", "stage": "production"}
            ]
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Preview generation failed: {str(e)}")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    # This endpoint is no longer used as implementations are handled by the database
    raise HTTPException(status_code=404, detail="Implementations are no longer available")

@app.get("/")
async def root():
    return {
        "message": "Adobe Launch Autotag Implementation Service", 
        "version": "1.0.0",
        "description": "Automated Adobe Launch property setup with XDR configuration support",
        "endpoints": {
            "validate_config": "POST /validate-config",
            "preview_implementation": "POST /preview-implementation", 
            "start_implementation": "POST /implementations",
            "get_progress": "GET /implementations/{id}",
            "list_implementations": "GET /implementations",
            "delete_implementation": "DELETE /implementations/{id}",
            "health": "GET /health",
            "docs": "GET /docs"
        },
        "naming_conventions": {
            "properties": "{auto-increment}|{domain}|{platform}",
            "rules": "{auto-increment}|{event_scope}|{event_trigger_type}|Adobe Analytics|{event_name}",
            "data_elements": "{auto-increment}|{evar_scope}|{dimension_name}"
        }
    }

# ===========================
# STARTUP AND CONFIGURATION
# ===========================

@app.on_event("startup")
async def startup_event():
    """Startup event handler"""
    logger.info("Adobe Launch Autotag Implementation Service started")
    logger.info("Available endpoints:")
    logger.info("  POST /implementations - Start implementation")
    logger.info("  GET /implementations/{id} - Get progress")
    logger.info("  POST /validate-config - Validate XDR config")
    logger.info("  POST /preview-implementation - Preview implementation")
    logger.info("  GET /docs - API documentation")

# ===========================
# EXCEPTION HANDLERS
# ===========================

from middleware.exception_handlers import register_exception_handlers

register_exception_handlers(app)

# ===========================
# MAIN APPLICATION ENTRY
# ===========================

if __name__ == "__main__":
    import uvicorn
    import os

    from monitoring.logging_config import setup_application_logging

    setup_application_logging()

    # Get port from environment variable
    PORT = int(os.getenv('PORT', '8000'))
    
    logger.info("🚀 Starting Auto-Tag Implementation Service...")
    logger.info(f"🌐 Server: http://localhost:{PORT}")
    logger.info("📚 API Docs: http://localhost:8000/docs")
    
    uvicorn.run(
        "autotag_main:app", 
        host="0.0.0.0", 
        port=PORT,
        log_level="debug"
    )


# Architecture §5 / Step 2.8 — preferred name; old class name kept for callers.
DeployOrchestrator = AutotagService
