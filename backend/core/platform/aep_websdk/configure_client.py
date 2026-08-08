"""AEP Web SDK configure helpers (Phase 3.6 — extracted from adobe_aep_controller).

Connect-form auto-fetch: tenant schemas, datastreams, and property AEP setup.
Parsers live in connect_options / datastream; HTTP lives here.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

import httpx
from fastapi import HTTPException

from core.constants.adobe_aep import (
    ACCEPT_HEADER,
    BEARER_PREFIX,
    BEARER_TOKEN_EMPTY_ERROR,
    REACTOR_BASE_URL,
)
from core.platform.aep_websdk.config import resolve_sandbox_name
from core.platform.aep_websdk.connect_options import (
    SCHEMA_LIST_ACCEPT,
    next_schemas_page_start,
    parse_property_environments,
    parse_tenant_schemas,
    parse_websdk_setup,
)
from core.platform.aep_websdk.datastream import (
    DATASTREAM_LIST_ENDPOINT,
    build_edge_metadata_list_headers,
    next_datastreams_page_start,
    parse_platform_datastreams,
)


MSG_API_KEY_AND_IMS_ORG_ARE_REQUIRED = "api_key and ims_org are required"

logger = logging.getLogger(__name__)


def bearer_value(token_val: str) -> str:
    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX):].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)
    return t


def aep_upstream_error(prefix: str, resp: httpx.Response) -> str:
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


def parse_sandbox_list(page_body: Any) -> List[Dict[str, str]]:
    """Normalize Platform sandbox-management rows for the connect-form."""
    items: List[Any] = []
    if isinstance(page_body, dict):
        raw = page_body.get("sandboxes")
        if isinstance(raw, list):
            items = raw
    rows: List[Dict[str, str]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("name") or "").strip()
        if not name:
            continue
        rows.append(
            {
                "name": name,
                "title": str(raw.get("title") or name).strip(),
                "state": str(raw.get("state") or "").strip(),
                "type": str(raw.get("type") or raw.get("sandboxType") or "").strip(),
            }
        )
    rows.sort(key=lambda row: row.get("title", row.get("name", "")).lower())
    return rows


async def list_sandboxes(
    access_token: str,
    api_key: str,
    ims_org: str,
) -> Dict[str, Any]:
    """List AEP sandboxes visible to the org (sandbox-management API)."""
    token_val = bearer_value(access_token)
    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail=MSG_API_KEY_AND_IMS_ORG_ARE_REQUIRED)

    headers = {
        "Authorization": f"Bearer {token_val}",
        "x-api-key": api_key,
        "x-gw-ims-org-id": ims_org,
        "Accept": "application/json",
    }
    sandboxes: List[Dict[str, str]] = []
    prefix = "Failed to list AEP sandboxes"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            offset = 0
            for _ in range(10):
                resp = await client.get(
                    "https://platform.adobe.io/data/foundation/sandbox-management/sandboxes",
                    headers=headers,
                    params={"limit": 100, "offset": offset},
                )
                if resp.status_code != 200:
                    status = 502 if resp.status_code >= 500 else resp.status_code
                    raise HTTPException(
                        status_code=status,
                        detail=aep_upstream_error(prefix, resp),
                    )
                page_body = resp.json() if resp.text else {}
                page_rows = parse_sandbox_list(page_body)
                sandboxes.extend(page_rows)
                if len(page_rows) < 100:
                    break
                offset += 100
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("AEP sandbox list connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    # De-dupe by sandbox name across pages.
    seen: set[str] = set()
    unique: List[Dict[str, str]] = []
    for row in sandboxes:
        key = row.get("name") or ""
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return {"sandboxes": unique}


async def list_tenant_schemas(
    access_token: str,
    api_key: str,
    ims_org: str,
    sandbox_name: str | None = None,
) -> Dict[str, Any]:
    """List the sandbox's tenant XDM schemas (+ tenant id) for the connect-form dropdown."""
    token_val = bearer_value(access_token)
    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail=MSG_API_KEY_AND_IMS_ORG_ARE_REQUIRED)
    sandbox = resolve_sandbox_name({"x_sandbox_name": sandbox_name})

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


async def list_datastreams(
    access_token: str,
    api_key: str,
    ims_org: str,
    sandbox_name: str | None = None,
) -> Dict[str, Any]:
    """List sandbox datastreams (friendly name + id) for the connect-form dropdown."""
    token_val = bearer_value(access_token)
    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail=MSG_API_KEY_AND_IMS_ORG_ARE_REQUIRED)
    sandbox = resolve_sandbox_name({"x_sandbox_name": sandbox_name})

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
                        detail=aep_upstream_error(prefix, resp),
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


async def get_property_aep_setup(
    property_id: str,
    access_token: str,
    api_key: str,
    ims_org: str,
) -> Dict[str, Any]:
    """The selected property's publish environments + Web SDK (alloy) install status."""
    pid = (property_id or "").strip()
    if not pid:
        raise HTTPException(status_code=400, detail="property_id is required")
    token_val = bearer_value(access_token)
    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail=MSG_API_KEY_AND_IMS_ORG_ARE_REQUIRED)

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
