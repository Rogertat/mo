from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, Header
from sqlmodel import Session, select
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, validator
import httpx
import asyncio
from datetime import datetime, timedelta
import re
import logging
import json
from pathlib import Path

from database import get_db
from models import AutotagDB, ProjectDB
from models.autotag_schemas import Autotag
from middleware.rbac import require_admin_user

logger = logging.getLogger(__name__)

from models.adobe_aep_schemas import AdobeOAuthTokenResponse, RuleAttributes, RuleRequest, RuleData, PropertyAttributes, PropertyRequest, PropertyData, PropertyResponseAttributes, PropertyResponse, CreatePropertyRequest, AdobeFormatPropertyRequest, DynamicPropertyParams, DynamicPropertyRequest, DynamicAdobeFormatPropertyRequest, PropertyWithExtensionsRequest, AdobeFormatWithExtensionsRequest, PropertyWithExtensionsResponse, ExtensionTemplate, ExtensionCreationResult, ExtensionBatchRequest, ExtensionBatchResponse, TokenRequestParams, ReactorListPropertiesBody, AepListSchemasBody, DataElementAttributes, DataElementRelationshipExtension, DataElementRelationships, DataElementRequest, DataElementData, SimpleDataElementRequest, DynamicDataElementRequest, BulkDataElementItem, BulkDataElementRequest, BulkDataElementDynamicRequest, DataElementCreationResult, BulkDataElementResponse, DataElementTemplate, RuleWithCredentialsRequest, LaunchSetupSummaryBody
router = APIRouter(
    prefix="/api/adobe",
    tags=["Adobe AEP Integration"],
    dependencies=[Depends(require_admin_user)],
)

# ============================================================================
# CONSTANTS - Addressing repeated literals issue
# ============================================================================

from core.constants.adobe_aep import (
    ACCEPT_HEADER,
    API_KEY_DESC,
    AUTOTAG_CONFIG_ID_DESC,
    BEARER_PREFIX,
    BEARER_TOKEN_DESC,
    BEARER_TOKEN_EMPTY_ERROR,
    CLEAN_TEXT_DESC,
    CONTENT_TYPE_HEADER,
    CORE_PAGE_INFO_DESC,
    DATA_ELEMENT_ENABLED_DESC,
    DATA_ELEMENT_NAME_DESC,
    DATALAYER_COMPUTED_STATE_DESC,
    DEFAULT_VALUE_DESC,
    DELEGATE_DESCRIPTOR_ID_DESC,
    EXTENSION_CREATION_SUCCESS,
    EXTENSION_ID_LINK_DESC,
    FORCE_LOWERCASE_DESC,
    HIDDEN_VALUE,
    IMS_ORG_DESC,
    IMS_ORG_EMPTY_ERROR,
    IMS_URL,
    JSON_SETTINGS_DESC,
    REACTOR_BASE_URL,
    STORAGE_DURATION_DESC,
    TOKEN_SUCCESS_MESSAGE,
)
from core.constants.messages import AUTOTAG_CONFIG_NOT_FOUND, DOMAIN_REGEX
from core.platform.launch.auth_client import AdobeAuthService, token_storage
from core.platform.launch.deploy_client import (
    AdobeDataElementService,
    AdobeExtensionService,
    AdobePropertyService,
    AdobeRuleService,
    AdobeWorkflowService,
    LaunchDeployClient,
)

# Comprehensive Pydantic Models for Adobe AEP API

# Rule Models










# Pydantic Models for Dynamic Property Creation






# Extension Models




# Pydantic Models for Dynamic Token Request




# Helper function to get autotag config
def get_autotag_config(autotag_id: int, db: Session) -> AutotagDB:
    """Get autotag configuration by ID"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    if not config.is_active:
        raise HTTPException(status_code=400, detail=f"Autotag configuration {autotag_id} is not active")
    return config

# =============================================================================
# API ENDPOINTS - COMPREHENSIVE ADOBE AEP INTEGRATION
# =============================================================================

# Authentication Endpoints
@router.post("/auth/token/dynamic", response_model=dict)
async def get_access_token_dynamic(token_params: TokenRequestParams):
    """🔑 Get OAuth access token from Adobe IMS using dynamic client parameters"""
    try:
        access_token = await AdobeAuthService.get_access_token_dynamic(token_params)
        
        final_url_hint = f"{token_params.ims}/ims/token/v3 (POST, application/x-www-form-urlencoded)"

        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": TOKEN_SUCCESS_MESSAGE + " using dynamic parameters",
            "final_api_url": final_url_hint,
            "parameters_used": {
                "ims": token_params.ims,
                "api_key": token_params.api_key,
                "scopes": token_params.scopes,
                "client_secret": HIDDEN_VALUE
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


async def _reactor_list_company_properties(
    company_id: str,
    token_val: str,
    api_key: str,
    ims_org: str,
) -> Dict[str, Any]:
    cid = (company_id or "").strip()
    if not cid:
        raise HTTPException(status_code=400, detail="company_id is required")

    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX) :].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)

    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")

    list_path = f"{REACTOR_BASE_URL}/companies/{cid}/properties"
    headers = {
        "Accept": ACCEPT_HEADER,
        "Content-Type": CONTENT_TYPE_HEADER,
        "Authorization": f"Bearer {t}",
        "X-Api-Key": api_key,
        "X-Gw-Ims-Org-Id": ims_org,
    }

    merged: List[Any] = []
    next_url: Optional[str] = None
    page_num = 0
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            while page_num < 80:
                page_num += 1
                if next_url:
                    r = await client.get(next_url, headers=headers)
                else:
                    r = await client.get(
                        list_path,
                        headers=headers,
                        params={"page[number]": 1, "page[size]": 100},
                    )
                if r.status_code != 200:
                    from core.deploy.orchestrator import format_reactor_api_error

                    logger.warning(
                        "Reactor list properties failed: status=%s body=%s",
                        r.status_code,
                        (r.text or "")[:800],
                    )
                    raise HTTPException(
                        status_code=r.status_code,
                        detail=format_reactor_api_error(
                            "Failed to list Adobe Launch properties", r.text or ""
                        ),
                    )
                try:
                    payload = r.json()
                except Exception as exc:
                    logger.error("Reactor list properties invalid JSON: %s", exc)
                    raise HTTPException(status_code=502, detail="Invalid JSON from Reactor")
                chunk = payload.get("data")
                if isinstance(chunk, list):
                    merged.extend(chunk)
                elif isinstance(chunk, dict) and chunk.get("id"):
                    merged.append(chunk)
                links_obj = payload.get("links") if isinstance(payload, dict) else None
                next_url = None
                if isinstance(links_obj, dict):
                    nxt = links_obj.get("next")
                    if isinstance(nxt, str) and nxt.strip():
                        next_url = nxt.strip()
                if not next_url:
                    logger.info(
                        "Reactor properties list merged: count=%s pages=%s",
                        len(merged),
                        page_num,
                    )
                    return {"data": merged, "meta": payload.get("meta"), "links": {}}
            logger.warning(
                "Reactor properties list hit page cap: count=%s pages=%s",
                len(merged),
                page_num,
            )
            return {"data": merged, "meta": {}, "links": {}}
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("Reactor list properties connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/reactor/companies/{company_id}/properties/list")
async def list_reactor_company_properties_get(
    company_id: str,
    authorization: str = Header("", alias="Authorization"),
    api_key: str = Header("", alias="X-Api-Key"),
    ims_org: str = Header("", alias="X-Gw-Ims-Org-Id"),
):
    """
    GET variant for listing Reactor properties.
    Accepts credentials via headers so simple browser/fetch GET calls work.
    """
    return await _reactor_list_company_properties(company_id, authorization, api_key, ims_org)


@router.post("/reactor/companies/{company_id}/properties/list")
async def list_reactor_company_properties(
    company_id: str,
    body: ReactorListPropertiesBody,
):
    """Proxy GET Reactor properties list for the deploy UI (avoids browser CORS to reactor.adobe.io)."""
    return await _reactor_list_company_properties(
        company_id,
        body.access_token,
        body.api_key,
        body.ims_org,
    )


# ============================================================================
# AEP connect-form auto-fetch (schemas / tenant / environments / datastreams)
# ============================================================================



def _bearer_value(token_val: str) -> str:
    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX):].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)
    return t


@router.post("/aep/schemas/list")
async def list_aep_tenant_schemas(body: AepListSchemasBody):
    """List the sandbox's tenant XDM schemas (+ tenant id) for the connect-form dropdown.

    A live deploy REQUIRES a real schema binding on every XDM data element (Reactor 409s an
    empty ``schema`` block — live-verified 2026-07-04), so the form auto-fetches the schemas
    and lets the user pick instead of typing an id. Read-only Platform GETs.
    """
    from core.platform.aep_websdk.config import resolve_sandbox_name
    from core.platform.aep_websdk.connect_options import (
        SCHEMA_LIST_ACCEPT,
        next_schemas_page_start,
        parse_tenant_schemas,
    )

    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")
    sandbox = resolve_sandbox_name({"x_sandbox_name": body.sandbox_name})

    base_headers = {
        "Authorization": f"Bearer {token_val}",
        "x-api-key": api_key,
        "x-gw-ims-org-id": ims_org,
        "x-sandbox-name": sandbox,
    }

    tenant_id = ""
    schemas: List[Dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Tenant id (best-effort — the schema list is still useful without it).
            stats = await client.get(
                "https://platform.adobe.io/data/foundation/schemaregistry/stats",
                headers={**base_headers, "Accept": "application/json"},
            )
            if stats.status_code == 200:
                payload = stats.json() if stats.text else {}
                tenant_id = str(payload.get("tenantId") or payload.get("tenantID") or "").strip()

            # Paginated schema list (the wanted schema may not be on page 1).
            start_token = ""
            for _ in range(6):
                params: Dict[str, Any] = {"limit": 100}
                if start_token:
                    params["start"] = start_token
                resp = await client.get(
                    "https://platform.adobe.io/data/foundation/schemaregistry/tenant/schemas",
                    headers={**base_headers, "Accept": SCHEMA_LIST_ACCEPT},
                    params=params,
                )
                if resp.status_code != 200:
                    raise HTTPException(
                        status_code=resp.status_code,
                        detail=f"Failed to list AEP schemas (sandbox '{sandbox}'): {(resp.text or '')[:500]}",
                    )
                page_body = resp.json() if resp.text else {}
                schemas.extend(parse_tenant_schemas(page_body))
                start_token = next_schemas_page_start(page_body)
                if not start_token:
                    break
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("AEP schema list connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    schemas.sort(key=lambda s: s.get("title", "").lower())
    return {"tenant_id": tenant_id, "sandbox_name": sandbox, "schemas": schemas}


def _aep_upstream_error(prefix: str, resp: httpx.Response) -> str:
    """Human-readable upstream error (never dump raw HTML into the UI)."""
    text = (resp.text or "").strip()
    if text.startswith("<"):
        return f"{prefix}: Adobe Edge API returned HTTP {resp.status_code}."
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("title") or payload.get("message")
            if detail:
                return f"{prefix}: {detail}"
    except ValueError:
        pass
    snippet = text[:200].replace("\n", " ").strip()
    return f"{prefix}: HTTP {resp.status_code}" + (f" — {snippet}" if snippet else "")


@router.post("/aep/datastreams/list")
async def list_aep_datastreams(body: AepListSchemasBody):
    """List sandbox datastreams (friendly name + id) for the connect-form dropdown.

    Read-only GET against ``edge.adobe.io/.../datastreams/records/`` — the same list the
    Data Collection UI and alloy extension use (not ``platform.adobe.io/data/core/edge/configs``).
    """
    from core.platform.aep_websdk.config import resolve_sandbox_name
    from core.platform.aep_websdk.datastream import (
        DATASTREAM_LIST_ENDPOINT,
        build_edge_metadata_list_headers,
        next_datastreams_page_start,
        parse_platform_datastreams,
    )

    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")
    sandbox = resolve_sandbox_name({"x_sandbox_name": body.sandbox_name})

    base_headers = build_edge_metadata_list_headers(token_val, ims_org, sandbox)

    datastreams: List[Dict[str, str]] = []
    prefix = f"Failed to list AEP datastreams (sandbox '{sandbox}')"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            start_token = ""
            for _ in range(6):
                params: Dict[str, Any] = {"orderby": "title", "limit": 100}
                if start_token:
                    params["start"] = start_token
                resp = await client.get(
                    DATASTREAM_LIST_ENDPOINT,
                    headers=base_headers,
                    params=params,
                )
                if resp.status_code != 200:
                    status = 502 if resp.status_code >= 500 else resp.status_code
                    raise HTTPException(
                        status_code=status,
                        detail=_aep_upstream_error(prefix, resp),
                    )
                page_body = resp.json() if resp.text else {}
                datastreams.extend(parse_platform_datastreams(page_body))
                start_token = next_datastreams_page_start(page_body)
                if not start_token:
                    break
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("AEP datastream list connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    datastreams.sort(key=lambda d: d.get("name", "").lower())
    return {"sandbox_name": sandbox, "datastreams": datastreams}


@router.post("/reactor/properties/{property_id}/aep-setup")
async def get_property_aep_setup(property_id: str, body: ReactorListPropertiesBody):
    """The selected property's publish environments + Web SDK (alloy) install status.

    Backs the **publish environment** dropdown and the read-only **datastream** display
    (edgeConfigId values from the property's alloy extension settings). A property can
    carry several same-stage environments and the deploy refuses to guess between them.
    Read-only Reactor GETs.
    """
    from core.platform.aep_websdk.connect_options import parse_property_environments, parse_websdk_setup

    pid = (property_id or "").strip()
    if not pid:
        raise HTTPException(status_code=400, detail="property_id is required")
    token_val = _bearer_value(body.access_token)
    api_key = (body.api_key or "").strip()
    ims_org = (body.ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")

    headers = {
        "Accept": ACCEPT_HEADER,
        "Authorization": f"Bearer {token_val}",
        "X-Api-Key": api_key,
        "X-Gw-Ims-Org-Id": ims_org,
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            env_resp = await client.get(
                f"{REACTOR_BASE_URL}/properties/{pid}/environments",
                headers=headers,
                params={"page[size]": 100},
            )
            if env_resp.status_code != 200:
                from core.deploy.orchestrator import format_reactor_api_error

                raise HTTPException(
                    status_code=env_resp.status_code,
                    detail=format_reactor_api_error(
                        "Failed to list property environments", env_resp.text or ""
                    ),
                )
            environments = parse_property_environments(env_resp.json() if env_resp.text else {})

            # Extensions are best-effort: a property without alloy still has environments.
            ext_resp = await client.get(
                f"{REACTOR_BASE_URL}/properties/{pid}/extensions",
                headers=headers,
                params={"page[size]": 100},
            )
            websdk = parse_websdk_setup(
                ext_resp.json() if ext_resp.status_code == 200 and ext_resp.text else {}
            )
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("Property AEP setup connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    return {"property_id": pid, "environments": environments, "websdk": websdk}


@router.post("/auth/token/{autotag_id}", response_model=dict)
async def get_access_token_for_config(autotag_id: int, db: Session = Depends(get_db)):
    """Get OAuth access token from Adobe IMS using autotag configuration"""
    try:
        config = get_autotag_config(autotag_id, db)
        access_token = await AdobeAuthService.get_access_token(config)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "message": TOKEN_SUCCESS_MESSAGE,
            "autotag_config_id": autotag_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/token/status/dynamic/{api_key}")
async def token_status_for_dynamic(api_key: str):
    """Check current token status for dynamic token by API key"""
    token_key = f"dynamic_token_{api_key}"
    
    if token_key not in token_storage:
        return {"status": "No token available", "api_key": api_key}
    
    is_valid = AdobeAuthService._is_dynamic_token_valid(token_key)
    expires_at = token_storage[token_key].get("expires_at")
    
    return {
        "status": "Valid" if is_valid else "Expired",
        "expires_at": expires_at.isoformat() if expires_at else None,
        "token_type": token_storage[token_key].get("token_type"),
        "api_key": api_key,
        "ims": token_storage[token_key].get("ims")
    }

@router.get("/token/status/{autotag_id}")
async def token_status_for_config(autotag_id: int, db: Session = Depends(get_db)):
    """Check current token status for specific autotag configuration"""
    get_autotag_config(autotag_id, db)
    token_key = f"token_{autotag_id}"
    
    if token_key not in token_storage:
        return {"status": "No token available", "autotag_config_id": autotag_id}
    
    is_valid = AdobeAuthService._is_token_valid(autotag_id)
    expires_at = token_storage[token_key].get("expires_at")
    
    return {
        "status": "Valid" if is_valid else "Expired",
        "expires_at": expires_at.isoformat() if expires_at else None,
        "token_type": token_storage[token_key].get("token_type"),
        "autotag_config_id": autotag_id
    }

# Workflow Endpoints (Main functionality)
@router.post("/workflow/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_workflow(request: PropertyWithExtensionsRequest, db: Session = Depends(get_db)):
    """🚀 MAIN WORKFLOW: Create property and extensions in one API call"""
    try:
        config = get_autotag_config(request.autotag_config_id, db)
        
        if not request.create_extensions:
            property_result = await AdobePropertyService.create_property(
                domain=request.domain,
                platform=request.platform,
                autotag_config=config,
                custom_name=request.property_name
            )
            
            return PropertyWithExtensionsResponse(
                property=property_result,
                extensions=[],
                summary={
                    "property_id": property_result.get("data", {}).get("id"),
                    "extensions_requested": 0,
                    "extensions_successful": 0,
                    "extensions_failed": 0
                },
                success=True,
                message="Property created successfully (no extensions requested)"
            )
        
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=request.domain,
            platform=request.platform,
            property_name=request.property_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=config
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/workflow/companies/{company_id}/property-with-extensions", response_model=PropertyWithExtensionsResponse)
async def create_property_with_extensions_adobe_format(company_id: str, request: AdobeFormatWithExtensionsRequest, db: Session = Depends(get_db)):
    """🚀 ADOBE FORMAT WORKFLOW: Create property and extensions using Adobe API format"""
    try:
        config = get_autotag_config(request.autotag_config_id, db)
        
        if company_id != config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {config.company_id}"
            )
        
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        if not request.create_extensions:
            property_result = await AdobePropertyService.create_property(
                domain=domain.lower().strip(),
                platform=platform.lower(),
                autotag_config=config,
                custom_name=custom_name
            )
            
            return PropertyWithExtensionsResponse(
                property=property_result,
                extensions=[],
                summary={
                    "property_id": property_result.get("data", {}).get("id"),
                    "extensions_requested": 0,
                    "extensions_successful": 0,
                    "extensions_failed": 0
                },
                success=True,
                message="Property created successfully (no extensions requested)"
            )
        
        result = await AdobeWorkflowService.create_property_with_extensions(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            property_name=custom_name,
            extension_types=request.extension_types or ["adobe_client_data_layer", "common_analytics_plugins"],
            autotag_config=config
        )
        
        return PropertyWithExtensionsResponse(**result)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Property Management Endpoints
@router.post("/properties/dynamic/{company_id}", response_model=dict)
async def create_property_dynamic_endpoint(company_id: str, request: DynamicPropertyRequest):
    """🏗️ Create a new property using dynamic parameters"""
    try:
        result = await AdobePropertyService.create_property_dynamic(
            domain=request.domain,
            platform=request.platform,
            company_id=company_id,
            bearer_token=request.bearer_token,
            api_key=request.api_key,
            ims_org=request.ims_org,
            custom_name=request.property_name
        )
        
        return {
            "property": result,
            "parameters_used": {
                "company_id": company_id,
                "api_key": request.api_key,
                "ims_org": request.ims_org,
                "bearer_token": HIDDEN_VALUE,
                "domain": request.domain,
                "platform": request.platform
            },
            "success": True,
            "message": "Property created successfully using dynamic parameters"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/companies/{company_id}/properties/dynamic", response_model=Dict)
async def create_adobe_property(
    company_id: str,
    property_data: PropertyAttributes,
    request: Request,
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None),
    x_gw_ims_org_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """Create a new Adobe Launch property"""
    try:
        bearer_token = None
        api_key = None
        
        if hasattr(request.session, "adobe_tokens") and request.session["adobe_tokens"].get("access_token"):
            bearer_token = request.session["adobe_tokens"].get("access_token")
            api_key = request.session["adobe_tokens"].get("api_key")
        elif authorization and x_api_key:
            bearer_token = authorization.replace(BEARER_PREFIX, "")
            api_key = x_api_key
        else:
            raise HTTPException(
                status_code=401,
                detail="No authentication token found. Please authenticate first."
            )
            
        api_url = f"https://reactor.adobe.io/companies/{company_id}/properties"
        
        headers = {
            "Authorization": f"Bearer {bearer_token}",
            "X-Api-Key": api_key,
            "Content-Type": CONTENT_TYPE_HEADER,
            "Accept": ACCEPT_HEADER
        }
        
        if x_gw_ims_org_id:
            headers["X-Gw-Ims-Org-Id"] = x_gw_ims_org_id
        
        # Clean domains before sending to Adobe API
        from core.deploy.orchestrator import AutotagService
        cleaned_domains = [AutotagService.clean_domain(domain) for domain in property_data.domains]
        
        payload = {
            "data": {
                "attributes": {
                    "name": property_data.name,
                    "domains": cleaned_domains,
                    "platform": property_data.platform
                },
                "type": "properties"
            }
        }
        
        logger.info(f"Making request to Adobe API: {api_url}")
        logger.info(f"Headers: {headers}")
        logger.info(f"Payload: {payload}")
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                api_url, 
                headers=headers,
                json=payload,
                timeout=30.0
            )
            
            logger.info(f"Adobe API response status: {response.status_code}")
            logger.info(f"Adobe API response: {response.text}")
            
            if response.status_code not in (200, 201):
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"Adobe Launch API error: {response.text}"
                )
            
            property_response = response.json()
            
            if not hasattr(request.session, "adobe_properties"):
                request.session["adobe_properties"] = {}
                
            property_id = property_response.get("data", {}).get("id")
            if property_id:
                request.session["adobe_properties"]["property_id"] = property_id
                
            return property_response
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating Adobe property: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Error creating Adobe property: {str(e)}"
        )

@router.post("/companies/{company_id}/properties", response_model=dict)
async def create_property_with_company_id(company_id: str, request: AdobeFormatPropertyRequest, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create a new property using Adobe API format with company ID in path"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        
        if company_id != config.company_id:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid company ID. Expected: {config.company_id}"
            )
        
        if not request.data.attributes.domains:
            raise HTTPException(status_code=400, detail="At least one domain is required")
        
        domain = request.data.attributes.domains[0]
        platform = request.data.attributes.platform
        custom_name = request.data.attributes.name
        
        if not domain or not re.match(DOMAIN_REGEX, domain):
            raise HTTPException(status_code=400, detail="Invalid domain format")
        
        if platform.lower() not in ['web', 'mobile']:
            raise HTTPException(status_code=400, detail="Platform must be either 'web' or 'mobile'")
        
        result = await AdobePropertyService.create_property(
            domain=domain.lower().strip(),
            platform=platform.lower(),
            autotag_config=config,
            custom_name=custom_name
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties", response_model=dict)
async def create_property_endpoint(request: CreatePropertyRequest, db: Session = Depends(get_db)):
    """Create a new property using simplified request body"""
    try:
        config = None
        if request.autotag_config_id:
            config = get_autotag_config(request.autotag_config_id, db)
        else:
            statement = select(AutotagDB).where(AutotagDB.is_active == True)
            config = db.exec(statement).first()
            if not config:
                raise HTTPException(status_code=400, detail="No active autotag configuration found. Please specify autotag_config_id.")
        
        result = await AdobePropertyService.create_property(
            domain=request.domain,
            platform=request.platform,
            autotag_config=config,
            custom_name=request.property_name
        )
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Extension Management Endpoints
@router.get("/extensions/templates", response_model=dict)
async def get_available_extension_templates():
    """Get all available extension templates"""
    try:
        templates = AdobeExtensionService.get_extension_templates()
        
        template_info = {}
        for key, template in templates.items():
            template_info[key] = {
                "name": template.name,
                "description": template.description,
                "delegate_descriptor_id": template.delegate_descriptor_id,
                "extension_package_id": template.extension_package_id,
                "required": template.required
            }
        
        return {
            "available_extensions": template_info,
            "total_count": len(templates),
            "extension_types": list(templates.keys())
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/{extension_type}", response_model=ExtensionCreationResult)
async def create_single_extension(property_id: str, extension_type: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create a single extension for an existing property using predefined templates"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        result = await AdobeExtensionService.create_extension_with_retry(property_id, extension_type, config)
        
        if not result.success:
            raise HTTPException(
                status_code=400,
                detail=result.error_message
            )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/batch", response_model=ExtensionBatchResponse)
async def create_extensions_batch_endpoint(property_id: str, request: ExtensionBatchRequest, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create multiple extensions for an existing property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, request.extension_types, config
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return ExtensionBatchResponse(
            property_id=property_id,
            total_requested=len(request.extension_types),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/properties/{property_id}/extensions/all", response_model=ExtensionBatchResponse)
async def create_all_default_extensions(property_id: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Create all default extensions for a property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        default_extensions = ["adobe_client_data_layer", "common_analytics_plugins"]
        
        results = await AdobeExtensionService.create_extensions_batch(
            property_id, default_extensions, config
        )
        
        successful = [r for r in results if r.success]
        failed = [r for r in results if not r.success]
        
        return ExtensionBatchResponse(
            property_id=property_id,
            total_requested=len(default_extensions),
            successful=len(successful),
            failed=len(failed),
            results=results,
            success=len(failed) == 0
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/properties/{property_id}/extensions", response_model=dict)
async def get_property_extensions_endpoint(property_id: str, autotag_config_id: int = Query(...), db: Session = Depends(get_db)):
    """Get all extensions for a property"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        return await AdobeExtensionService.get_property_extensions(property_id, config)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# DATA ELEMENT MODELS AND SERVICES
# =============================================================================














# API Endpoints
@router.get("/autotag-configs", response_model=List[Autotag])
async def get_adobe_ready_configs(db: Session = Depends(get_db)):
    """Get autotag configurations that are ready for Adobe AEP integration"""
    statement = select(AutotagDB).where(
        AutotagDB.is_active == True,
        AutotagDB.ims.is_not(None),
        AutotagDB.client_id.is_not(None),
        AutotagDB.client_secret.is_not(None),
        AutotagDB.company_id.is_not(None)
    )
    
    configs = db.exec(statement).all()
    return configs

@router.post("/token/{autotag_id}")
async def get_access_token(autotag_id: int, db: Session = Depends(get_db)):
    """Get OAuth access token using autotag configuration"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    
    if not config.is_active:
        raise HTTPException(status_code=400, detail="Autotag configuration is not active")
    
    try:
        access_token = await AdobeAuthService.get_access_token(config)
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "autotag_id": autotag_id,
            "message": TOKEN_SUCCESS_MESSAGE
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/config/{autotag_id}/status")
async def check_autotag_adobe_status(autotag_id: int, db: Session = Depends(get_db)):
    """Check if autotag configuration is ready for Adobe AEP integration"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    
    required_fields = {
        "ims": config.ims,
        "client_id": config.client_id,
        "client_secret": config.client_secret,
        "company_id": config.company_id,
        "scopes": config.scopes
    }
    
    missing_fields = [field for field, value in required_fields.items() if not value]
    is_ready = len(missing_fields) == 0 and config.is_active
    
    return {
        "autotag_id": autotag_id,
        "is_ready": is_ready,
        "is_active": config.is_active,
        "missing_fields": missing_fields,
        "status": "ready" if is_ready else "incomplete",
        "message": "Configuration ready for Adobe AEP integration" if is_ready else f"Missing required fields: {', '.join(missing_fields)}"
    }

# Rule Endpoints
@router.post("/properties/{property_id}/rules", response_model=Dict)
async def create_rule(
    property_id: str, 
    rule_data: RuleData, 
    autotag_config_id: int = Query(...), 
    db: Session = Depends(get_db)
):
    """Create a new rule for a property using autotag configuration"""
    try:
        config = get_autotag_config(autotag_config_id, db)
        
        rule_name = rule_data.data.attributes.name
        enabled = rule_data.data.attributes.enabled
        
        result = await AdobeRuleService.create_rule(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            autotag_config=config
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")

@router.post("/properties/{property_id}/rules/dynamic", response_model=Dict)
async def create_rule_dynamic(
    request: Request,
    property_id: str,
    rule_data: RuleData,
    bearer_token: str = Header(..., alias="Bearer-Token"),
    x_api_key: str = Header(..., alias="X-Api-Key"),
    x_gw_ims_org_id: str = Header(..., alias="X-Gw-Ims-Org-Id")
):
    """Create a new rule for a property using dynamic credentials from headers"""
    try:
        logger.info("Received headers:")
        for header_name, header_value in request.headers.items():
            if header_name.lower() in ['authorization', 'x-api-key', 'bearer-token']:
                logger.info(f"  {header_name}: {'*' * 10}")
            else:
                logger.info(f"  {header_name}: {header_value}")
        
        bearer_token_val = bearer_token
        if bearer_token_val and bearer_token_val.startswith(BEARER_PREFIX):
            bearer_token_val = bearer_token_val[7:]
        
        rule_name = rule_data.data.attributes.name
        enabled = rule_data.data.attributes.enabled
        
        logger.info(f"Creating rule '{rule_name}' for property {property_id} with dynamic credentials")
        logger.info(f"API Key: {x_api_key}")
        logger.info(f"IMS Org: {x_gw_ims_org_id}")
        
        result = await AdobeRuleService.create_rule_dynamic(
            property_id=property_id,
            rule_name=rule_name,
            enabled=enabled,
            bearer_token=bearer_token_val,
            api_key=x_api_key,
            ims_org=x_gw_ims_org_id
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating rule: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")


@router.post("/properties/{property_id}/rules/simple", response_model=Dict)
async def create_rule_simple(
    property_id: str,
    request_data: RuleWithCredentialsRequest
):
    """Create a new rule for a property using credentials provided in the request body"""
    try:
        logger.info(f"Creating rule '{request_data.rule_name}' for property {property_id} with simplified endpoint")
        logger.info(f"API Key: {request_data.api_key}")
        logger.info(f"IMS Org: {request_data.ims_org}")
        
        bearer_token = request_data.bearer_token
        if bearer_token and bearer_token.startswith(BEARER_PREFIX):
            bearer_token = bearer_token[7:]
        
        result = await AdobeRuleService.create_rule_dynamic(
            property_id=property_id,
            rule_name=request_data.rule_name,
            enabled=request_data.enabled,
            bearer_token=bearer_token,
            api_key=request_data.api_key,
            ims_org=request_data.ims_org
        )
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating rule: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error creating rule: {str(e)}")



@router.post("/reactor/properties/{property_id}/launch-setup-summary")
async def get_launch_setup_summary(
    property_id: str,
    body: LaunchSetupSummaryBody,
    db: Session = Depends(get_db),
):
    """Return extensions, environments, analytics mapping, and Define Goals deploy catalog."""
    from models import ProjectCompleteDetailsDB
    from core.platform.launch.setup_summary import build_launch_setup_summary

    project_data: Optional[Dict[str, Any]] = None
    if body.project_id is not None:
        row = db.exec(
            select(ProjectCompleteDetailsDB).where(
                ProjectCompleteDetailsDB.project_id == body.project_id,
                ProjectCompleteDetailsDB.is_active == True,
            )
        ).first()
        if row and isinstance(row.project_data, dict):
            project_data = row.project_data
        elif row and isinstance(row.project_data, str):
            try:
                project_data = json.loads(row.project_data)
            except json.JSONDecodeError:
                project_data = None

    try:
        return await build_launch_setup_summary(
            access_token=body.access_token.strip(),
            api_key=body.api_key.strip(),
            ims_org=body.ims_org.strip(),
            property_id=property_id.strip(),
            report_suite_dev=body.report_suite_dev,
            report_suite_staging=body.report_suite_staging,
            report_suite_prod=body.report_suite_prod,
            project_data=project_data,
        )
    except Exception as exc:
        logger.error("Launch setup summary failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/health")
async def adobe_aep_health():
    """Adobe AEP integration health check"""
    return {
        "service": "Adobe AEP Integration API",
        "status": "healthy",
        "version": "3.0.0",
        "message": "Adobe AEP API Integration with comprehensive property, extension, data element, and rule management"
    }