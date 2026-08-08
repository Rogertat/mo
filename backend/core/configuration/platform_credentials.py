"""Resolve GTM / Adobe Launch / AEP credentials from App Integrations (SoT).

Heal, deploy, validate, and rollback should call these helpers instead of
reading secrets from project ``autotag_configure`` or the ephemeral session
store. App Integrations is the single source of truth after the migration.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException
from sqlmodel import Session

from core.configuration.catalog import STATUS_CONNECTED
from db.query import app_integration_queries as q


HOST_IMS_NA1 = "ims-na1.adobelogin.com"

logger = logging.getLogger(__name__)

# Platform aliases used across autotag / heal / audit → App Integration keys.
PLATFORM_TO_INTEGRATION_KEY: Dict[str, str] = {
    "adobe": "adobe_launch",
    "adobe_launch": "adobe_launch",
    "launch": "adobe_launch",
    "analytics": "adobe_launch",
    "aep": "adobe_experience_platform",
    "aep_websdk": "adobe_experience_platform",
    "websdk": "adobe_experience_platform",
    "web_sdk": "adobe_experience_platform",
    "adobe_experience_platform": "adobe_experience_platform",
    "gtm": "gtm",
    "google_tag_manager": "gtm",
}

INTEGRATIONS_REQUIRED_DETAIL = (
    "Platform integration is not connected. Open Configuration → App Integrations "
    "to connect GTM, Adobe Launch, or Adobe Experience Platform, then retry."
)

# camelCase (UI forms) → snake_case (heal/schema vocabulary)
_ADOBE_KEY_MAP = {
    "clientId": "client_id",
    "clientSecret": "client_secret",
    "organizationId": "organization_id",
    "companyId": "company_id",
    "oauthScope": "scope",
    "scopes": "scope",
    "propertyId": "property_id",
    "propertyName": "property_name",
    "propertyMode": "property_mode",
    "extensionId": "extension_id",
    "reportSuiteDev": "report_suite_dev",
    "reportSuiteStaging": "report_suite_staging",
    "reportSuiteProd": "report_suite_prod",
    "launchEmbedEnvironment": "launch_embed_environment",
    "environment": "launch_embed_environment",
    "xSandboxName": "x_sandbox_name",
    "sandboxName": "x_sandbox_name",
    "datastreamId": "datastream_id",
    "publishEnvironmentId": "publish_environment_id",
    "imsOrg": "organization_id",
    "apiKey": "client_id",
    # AEP cloud stack (provisioned on App Integrations Connect & Save)
    "aepSchemaId": "aep_schema_id",
    "aepSchemaVersion": "aep_schema_version",
    "aepSchemaTitle": "aep_schema_title",
    "aepDatasetId": "aep_dataset_id",
    "aepDatasetName": "aep_dataset_name",
    "aepTenant": "aep_tenant",
}

_GTM_KEY_MAP = {
    "clientId": "gtm_client_id",
    "clientSecret": "gtm_client_secret",
    "refreshToken": "gtm_refresh_token",
    "accountId": "gtm_account_id",
    "accountName": "gtm_account_name",
    "containerId": "gtm_container_id",
    "containerName": "gtm_container_name",
    "workspaceId": "gtm_workspace_id",
    "workspaceName": "gtm_workspace_name",
    "measurementId": "gtm_measurement_id",
    "deployType": "gtm_deploy_type",
    "webContainerPublicId": "gtm_web_container_public_id",
    "serverTaggingUrl": "gtm_server_tagging_url",
    # Already-snake aliases from older drafts
    "gtm_client_id": "gtm_client_id",
    "gtm_client_secret": "gtm_client_secret",
    "gtm_refresh_token": "gtm_refresh_token",
}


def integration_key_for_platform(platform: str) -> str:
    key = str(platform or "").strip().lower()
    return PLATFORM_TO_INTEGRATION_KEY.get(key, key)


def _normalize_keys(raw: Dict[str, Any], key_map: Dict[str, str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for src, value in (raw or {}).items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        dest = key_map.get(src, src)
        out[dest] = value
    # Adobe convenience: mirror organization_id → ims_org for resolvers
    if out.get("organization_id") and not out.get("ims_org"):
        out["ims_org"] = out["organization_id"]
    if out.get("client_id") and not out.get("api_key"):
        out["api_key"] = out["client_id"]
    return out


def normalize_adobe_credentials(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return _normalize_keys(dict(raw or {}), _ADOBE_KEY_MAP)


def normalize_gtm_credentials(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    return _normalize_keys(dict(raw or {}), _GTM_KEY_MAP)


async def enrich_gtm_credentials_with_resources(
    credentials: Dict[str, Any],
) -> Dict[str, Any]:
    """Resolve/create GTM container + workspace IDs when only names are provided."""
    creds = normalize_gtm_credentials(credentials)
    client_id = str(creds.get("gtm_client_id") or "").strip()
    client_secret = str(creds.get("gtm_client_secret") or "").strip()
    refresh_token = str(creds.get("gtm_refresh_token") or "").strip()
    account_id = str(creds.get("gtm_account_id") or "").strip()
    container_id = str(creds.get("gtm_container_id") or "").strip()
    container_name = str(creds.get("gtm_container_name") or "").strip()
    workspace_id = str(creds.get("gtm_workspace_id") or "").strip()
    workspace_name = str(creds.get("gtm_workspace_name") or "").strip()
    deploy_type = str(creds.get("gtm_deploy_type") or "client").strip() or "client"
    tagging_url = str(creds.get("gtm_server_tagging_url") or "").strip()

    if not account_id:
        raise ValueError("GTM account ID is required")
    if not container_id and not container_name:
        raise ValueError("Either GTM container ID or container name is required")
    if not workspace_id and not workspace_name:
        raise ValueError("Either GTM workspace ID or workspace name is required")

    # Token helper lives on the autotag controller; keep a local exchange here to avoid cycles.
    import httpx

    from core.platform.gtm.resource_resolve import (
        resolve_or_create_container,
        resolve_or_create_workspace,
    )

    token_url = "https://oauth2.googleapis.com/token"
    async with httpx.AsyncClient(timeout=20.0) as client:
        token_resp = await client.post(
            token_url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        token_data = (
            token_resp.json()
            if token_resp.headers.get("content-type", "").startswith("application/json")
            else {}
        )
    if token_resp.status_code != 200 or not token_data.get("access_token"):
        err = token_data.get("error_description") or token_data.get("error") or token_resp.text
        raise ValueError(f"Failed to obtain GTM access token: {err}")
    access_token = str(token_data["access_token"])

    container = await resolve_or_create_container(
        access_token=access_token,
        account_id=account_id,
        container_id=container_id or None,
        container_name=container_name or None,
        deploy_type=deploy_type,
        tagging_server_url=tagging_url or None,
    )
    creds["gtm_container_id"] = container["container_id"]
    if container.get("name"):
        creds["gtm_container_name"] = container["name"]

    workspace = await resolve_or_create_workspace(
        access_token=access_token,
        account_id=account_id,
        container_id=str(container["container_id"]),
        workspace_id=workspace_id or None,
        workspace_name=workspace_name or None,
    )
    creds["gtm_workspace_id"] = workspace["workspace_id"]
    if workspace.get("name"):
        creds["gtm_workspace_name"] = workspace["name"]
    return creds


def _mask_id(value: Any, *, keep: int = 8) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) <= keep:
        return text
    return f"{text[:keep]}…"


def summarize_connection_for_log(
    platform: str,
    credentials: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Non-secret connection fields safe to write into heal / API logs."""
    key = integration_key_for_platform(platform)
    creds = dict(credentials or {})
    if key == "gtm":
        return {
            "platform": key,
            "connected": bool(creds),
            "has_client_id": bool(str(creds.get("gtm_client_id") or "").strip()),
            "has_client_secret": bool(str(creds.get("gtm_client_secret") or "").strip()),
            "has_refresh_token": bool(str(creds.get("gtm_refresh_token") or "").strip()),
            "account_id": _mask_id(creds.get("gtm_account_id")),
            "container_id": _mask_id(creds.get("gtm_container_id")),
            "workspace_id": _mask_id(creds.get("gtm_workspace_id")),
            "measurement_id": str(creds.get("gtm_measurement_id") or "").strip() or None,
        }
    summary: Dict[str, Any] = {
        "platform": key,
        "connected": bool(creds),
        "has_client_id": bool(
            str(creds.get("client_id") or creds.get("api_key") or "").strip()
        ),
        "has_client_secret": bool(str(creds.get("client_secret") or "").strip()),
        "organization_id": _mask_id(
            creds.get("organization_id") or creds.get("ims_org")
        ),
        "company_id": _mask_id(creds.get("company_id")),
        "property_id": _mask_id(creds.get("property_id") or creds.get("propertyId")),
        "property_name": str(
            creds.get("property_name") or creds.get("propertyName") or ""
        ).strip()
        or None,
    }
    if key == "adobe_experience_platform":
        summary["sandbox"] = str(
            creds.get("x_sandbox_name") or creds.get("sandbox_name") or ""
        ).strip() or None
        summary["datastream_id"] = _mask_id(creds.get("datastream_id"))
        summary["aep_schema_id"] = _mask_id(creds.get("aep_schema_id"))
        summary["aep_dataset_id"] = _mask_id(creds.get("aep_dataset_id"))
    return summary


def log_heal_connection(
    platform: str,
    credentials: Optional[Dict[str, Any]],
    *,
    phase: str,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Emit a structured heal-connection log line (no secrets)."""
    payload = summarize_connection_for_log(platform, credentials)
    if extra:
        payload = {**payload, **extra}
    logger.info("Heal connection [%s] %s %s", phase, integration_key_for_platform(platform), payload)


def get_connected_integration_row(db: Session, platform: str):
    key = integration_key_for_platform(platform)
    row = q.get_connection(db, key)
    if row is None or str(row.status or "").lower() != STATUS_CONNECTED:
        return None
    return row


def get_connected_credentials(db: Session, platform: str) -> Optional[Dict[str, Any]]:
    """Return normalized credentials for a connected platform, or None."""
    key = integration_key_for_platform(platform)
    row = get_connected_integration_row(db, platform)
    if row is None:
        logger.info(
            "App Integrations lookup: platform=%s status=not_connected",
            key,
        )
        return None
    raw = dict(row.credentials_json or {})
    if key == "gtm":
        creds = normalize_gtm_credentials(raw)
    else:
        creds = normalize_adobe_credentials(raw)
    logger.info(
        "App Integrations lookup: platform=%s status=connected summary=%s",
        key,
        summarize_connection_for_log(key, creds),
    )
    return creds


def require_connected_credentials(db: Session, platform: str) -> Dict[str, Any]:
    """Return credentials or raise HTTP 428 pointing at App Integrations."""
    creds = get_connected_credentials(db, platform)
    if not creds:
        logger.warning(
            "App Integrations required but missing for platform=%s",
            integration_key_for_platform(platform),
        )
        raise HTTPException(status_code=428, detail=INTEGRATIONS_REQUIRED_DETAIL)
    # Minimal secret checks per platform
    key = integration_key_for_platform(platform)
    if key == "gtm":
        missing = [
            label
            for field, label in (
                ("gtm_client_id", "GTM Client ID"),
                ("gtm_client_secret", "GTM Client Secret"),
                ("gtm_refresh_token", "GTM Refresh Token"),
            )
            if not str(creds.get(field) or "").strip()
        ]
    else:
        missing = [
            label
            for field, label in (
                ("client_id", "Client ID"),
                ("client_secret", "Client Secret"),
                ("organization_id", "Organization ID"),
            )
            if not str(creds.get(field) or "").strip()
        ]
    if missing:
        logger.warning(
            "App Integrations incomplete for platform=%s missing=%s",
            key,
            missing,
        )
        raise HTTPException(
            status_code=428,
            detail=(
                "App Integration is incomplete (missing "
                + ", ".join(missing)
                + "). Update it under Configuration → App Integrations."
            ),
        )
    return creds


def merge_schema_with_integration(
    schema_details: Optional[Dict[str, Any]],
    integration_credentials: Dict[str, Any],
) -> Dict[str, Any]:
    """Overlay App Integration credentials onto a project schema.

    Integration credentials win for secret / connection fields. Non-conflicting
    project schema keys (e.g. legacy progress metadata) are preserved.
    """
    merged = dict(schema_details or {})
    overlay_keys: list[str] = []
    for key, value in (integration_credentials or {}).items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        merged[key] = value
        # Never log secret field names' values; only which keys were overlaid.
        if "secret" in key.lower() or "token" in key.lower() or "password" in key.lower():
            overlay_keys.append(f"{key}=***")
        else:
            overlay_keys.append(key)
    logger.info(
        "Merged App Integrations into heal schema (overlay_keys=%s)",
        overlay_keys,
    )
    return merged


def resolve_launch_property_id_by_name_sync(
    *,
    client_id: str,
    client_secret: str,
    organization_id: str,
    company_id: str,
    property_name: str,
    scope: str = "",
    ims: str = HOST_IMS_NA1,
) -> str:
    """Look up a Launch property id (PR…) by exact name via Reactor (sync)."""
    import httpx

    name = str(property_name or "").strip()
    company = str(company_id or "").strip()
    api_key = str(client_id or "").strip()
    secret = str(client_secret or "").strip()
    org = str(organization_id or "").strip()
    if not name:
        raise ValueError("Property name is required.")
    if not company:
        raise ValueError("Company ID is required to look up a Launch property by name.")
    if not api_key or not secret or not org:
        raise ValueError("Adobe IMS credentials are required to look up a Launch property.")

    ims_host = str(ims or HOST_IMS_NA1).strip()
    if ims_host.startswith("https://"):
        ims_host = ims_host[len("https://") :]
    elif ims_host.startswith("http://"):
        ims_host = ims_host[len("http://") :]
    scopes = (
        str(scope or "").strip()
        or "openid,AdobeID,read_organizations,additional_info.projectedProductContext,additional_info.roles"
    )
    token_url = f"https://{ims_host}/ims/token/v3"
    with httpx.Client(timeout=30.0) as client:
        token_res = client.post(
            token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": api_key,
                "client_secret": secret,
                "scope": scopes,
            },
        )
        if token_res.status_code != 200:
            raise ValueError(
                f"Adobe IMS authentication failed ({token_res.status_code}). "
                "Check Client ID, Client Secret, and Organization ID."
            )
        access_token = str((token_res.json() or {}).get("access_token") or "").strip()
        if not access_token:
            raise ValueError("Adobe IMS did not return an access token.")

        headers = {
            "Accept": "application/vnd.api+json;revision=1",
            "Content-Type": "application/vnd.api+json",
            "Authorization": f"Bearer {access_token}",
            "X-Api-Key": api_key,
            "X-Gw-Ims-Org-Id": org,
        }
        url = f"https://reactor.adobe.io/companies/{company}/properties"
        name_lower = name.casefold()

        def _match_property(items: list) -> str:
            for item in items:
                if not isinstance(item, dict):
                    continue
                attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
                prop_name = str(attrs.get("name") or "").strip()
                # Exact first, then case-insensitive (UI / copy-paste variance).
                if prop_name != name and prop_name.casefold() != name_lower:
                    continue
                prop_id = str(item.get("id") or "").strip()
                if prop_id.startswith("PR"):
                    return prop_id
            return ""

        # Reactor expects filter[name]=EQ <value> (not a bare name string).
        for filter_value in (f"EQ {name}", name):
            res = client.get(url, params={"filter[name]": filter_value}, headers=headers)
            if res.status_code != 200:
                continue
            matched = _match_property((res.json() or {}).get("data") or [])
            if matched:
                return matched

        # Paginate the full company property list (first page alone often misses the target).
        next_url: Optional[str] = None
        scanned = 0
        sample_names: list[str] = []
        for _ in range(80):
            if next_url:
                res = client.get(next_url, headers=headers)
            else:
                res = client.get(
                    url,
                    params={"page[number]": 1, "page[size]": 100},
                    headers=headers,
                )
            if res.status_code != 200:
                raise ValueError(
                    f"Failed to list Adobe Launch properties ({res.status_code}). "
                    "Check Company ID and that this IMS credential can access Reactor."
                )
            payload = res.json() or {}
            items = payload.get("data") or []
            if isinstance(items, list):
                scanned += len(items)
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    attrs = (
                        item.get("attributes")
                        if isinstance(item.get("attributes"), dict)
                        else {}
                    )
                    n = str(attrs.get("name") or "").strip()
                    if n and len(sample_names) < 8:
                        sample_names.append(n)
                matched = _match_property(items if isinstance(items, list) else [])
                if matched:
                    return matched
            links = payload.get("links") if isinstance(payload.get("links"), dict) else {}
            nxt = links.get("next") if isinstance(links, dict) else None
            next_url = nxt.strip() if isinstance(nxt, str) and nxt.strip() else None
            if not next_url:
                break

        samples = ", ".join(f"'{s}'" for s in sample_names) if sample_names else "(none returned)"
        raise ValueError(
            f"No Adobe Launch property named '{name}' was found in company {company} "
            f"(scanned {scanned} properties). Examples in this company: {samples}. "
            "Confirm the exact name in Data Collection and that Company ID matches."
        )


def enrich_adobe_launch_credentials_with_property_id(
    credentials: Dict[str, Any],
) -> Dict[str, Any]:
    """Ensure adobe_launch credentials include property_id resolved from propertyName.

    Property name is the user-facing source of truth. When a name is present we
    always look up the Reactor PR… id so renames do not keep a stale id.
    """
    out = dict(credentials or {})
    property_name = str(out.get("propertyName") or out.get("property_name") or "").strip()
    existing_id = str(out.get("propertyId") or out.get("property_id") or "").strip()

    if property_name:
        prop_id = resolve_launch_property_id_by_name_sync(
            client_id=str(out.get("clientId") or out.get("client_id") or ""),
            client_secret=str(out.get("clientSecret") or out.get("client_secret") or ""),
            organization_id=str(
                out.get("organizationId") or out.get("organization_id") or out.get("ims_org") or ""
            ),
            company_id=str(out.get("companyId") or out.get("company_id") or ""),
            property_name=property_name,
            scope=str(out.get("oauthScope") or out.get("scope") or out.get("scopes") or ""),
            ims=str(out.get("ims") or HOST_IMS_NA1),
        )
        out["propertyId"] = prop_id
        out["property_id"] = prop_id
        out["propertyName"] = property_name
        out["property_name"] = property_name
        return out

    if existing_id.startswith("PR"):
        # Legacy connections that only stored a property id.
        out["propertyId"] = existing_id
        out["property_id"] = existing_id
        return out

    raise ValueError("Property Name is required for Adobe Launch.")


async def enrich_adobe_aep_credentials_with_cloud_setup(
    credentials: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Provision AEP Web Events schema/dataset and bind datastream on Connect & Save.

    Mirrors project ``POST /configure`` AEP provisioning so App Integrations stores a
    complete cloud stack (not credentials alone). Returns ``(stored_credentials, provisioning)``.
    """
    from core.deploy.orchestrator import (
        AutotagService,
        _detect_aep_modules_from_goals,
        is_usable_launch_property_id,
        resolve_adobe_credentials_from_storage,
        resolve_configured_launch_property_id,
    )
    from core.platform.aep_websdk.aep_client import resolve_aep_client
    from core.platform.aep_websdk.cloud_setup import (
        ensure_aep_web_event_schema_for_connect,
        ensure_property_datastream_aep_binding,
    )
    from core.platform.aep_websdk.config import (
        resolve_aep_cloud_binding,
        resolve_sandbox_name,
    )

    stored = dict(credentials or {})
    normalized = normalize_adobe_credentials(stored)

    property_id = resolve_configured_launch_property_id(normalized)
    if not is_usable_launch_property_id(property_id):
        property_name = str(
            normalized.get("property_name") or stored.get("propertyName") or ""
        ).strip()
        if property_name:
            try:
                enriched = enrich_adobe_launch_credentials_with_property_id(
                    {**stored, **normalized}
                )
                stored.update(enriched)
                normalized = normalize_adobe_credentials(stored)
                property_id = resolve_configured_launch_property_id(normalized)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
    if not is_usable_launch_property_id(property_id):
        raise ValueError(
            "Select an existing Adobe Launch property before connecting AEP. "
            "Auto Heal deploys to a connected Reactor property id (PR…)."
        )

    sandbox_explicit = str(
        normalized.get("x_sandbox_name")
        or stored.get("xSandboxName")
        or stored.get("sandboxName")
        or ""
    ).strip()
    if not sandbox_explicit:
        raise ValueError("AEP Sandbox Name is required for cloud setup.")

    datastream_id = str(
        normalized.get("datastream_id") or stored.get("datastreamId") or ""
    ).strip()
    if not datastream_id:
        raise ValueError("Datastream is required for AEP cloud setup.")

    publish_environment_id = str(
        normalized.get("publish_environment_id")
        or stored.get("publishEnvironmentId")
        or ""
    ).strip()

    launch_credentials = resolve_adobe_credentials_from_storage(normalized)
    autotag_service = AutotagService()
    access_token = await autotag_service.authenticate(launch_credentials)
    await autotag_service.verify_launch_deploy_access(
        launch_credentials,
        property_id=property_id,
    )

    sandbox_name = resolve_sandbox_name(normalized)
    project_title = (
        str(normalized.get("property_name") or stored.get("propertyName") or "").strip()
        or "AEP Web SDK"
    )
    selected_modules = _detect_aep_modules_from_goals({})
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
        existing_binding=resolve_aep_cloud_binding(normalized),
    )
    if not schema_result.get("dataset_id"):
        raise ValueError(
            "Cloud setup created or reused the schema but could not resolve the "
            "Web Event dataset id. Check AEP Catalog access and retry Connect & Save."
        )

    bind_result = await ensure_property_datastream_aep_binding(
        aep_client=aep_client,
        datastream_id=datastream_id,
        dataset_id=str(schema_result["dataset_id"]),
        schema_id=str(schema_result["schema_id"]),
        strict_live=True,
    )

    # Persist snake_case (heal/config SoT) + camelCase mirrors for wizard re-hydrate.
    stored["propertyId"] = property_id
    stored["property_id"] = property_id
    stored["propertyMode"] = "existing"
    stored["property_mode"] = "existing"
    stored["xSandboxName"] = sandbox_name
    stored["x_sandbox_name"] = sandbox_name
    stored["datastreamId"] = datastream_id
    stored["datastream_id"] = datastream_id
    if publish_environment_id:
        stored["publishEnvironmentId"] = publish_environment_id
        stored["publish_environment_id"] = publish_environment_id

    stored["aep_schema_id"] = schema_result["schema_id"]
    stored["aepSchemaId"] = schema_result["schema_id"]
    stored["aep_schema_version"] = schema_result.get("schema_version") or "1.0"
    stored["aepSchemaVersion"] = stored["aep_schema_version"]
    stored["aep_schema_title"] = schema_result.get("schema_title") or ""
    stored["aepSchemaTitle"] = stored["aep_schema_title"]
    stored["aep_dataset_id"] = schema_result["dataset_id"]
    stored["aepDatasetId"] = schema_result["dataset_id"]
    if schema_result.get("dataset_name"):
        stored["aep_dataset_name"] = schema_result["dataset_name"]
        stored["aepDatasetName"] = schema_result["dataset_name"]
    if schema_result.get("tenant_id"):
        stored["aep_tenant"] = schema_result["tenant_id"]
        stored["aepTenant"] = schema_result["tenant_id"]

    provisioning = {
        "schema_id": schema_result.get("schema_id"),
        "schema_version": schema_result.get("schema_version"),
        "dataset_id": schema_result.get("dataset_id"),
        "dataset_name": schema_result.get("dataset_name"),
        "datastream_id": datastream_id,
        "datastream_binding": bind_result,
        "created": bool(schema_result.get("created")),
        "source": schema_result.get("source"),
        "sandbox_name": sandbox_name,
        "property_id": property_id,
    }
    logger.info(
        "AEP App Integrations cloud setup complete: schema=%s dataset=%s datastream=%s created=%s",
        provisioning.get("schema_id"),
        provisioning.get("dataset_id"),
        datastream_id,
        provisioning.get("created"),
    )
    return stored, provisioning


def platform_connection_status(db: Session) -> Dict[str, Any]:
    """Compact status payload for frontend gates."""
    statuses = {}
    for platform, integration_key in (
        ("gtm", "gtm"),
        ("adobe_launch", "adobe_launch"),
        ("adobe_experience_platform", "adobe_experience_platform"),
    ):
        row = q.get_connection(db, integration_key)
        connected = bool(row and str(row.status or "").lower() == STATUS_CONNECTED)
        statuses[platform] = {
            "integration": integration_key,
            "connected": connected,
            "status": (row.status if row else "disconnected"),
        }
    return {"platforms": statuses}


def ensure_autotag_configure_for_heal(
    db: Session,
    *,
    project_id: int,
    platform: str = "adobe_launch",
):
    """Return the project's AutotagConfigure row, creating one from App Integrations if missing.

    Auto Heal still needs a per-project ``autotag_configure`` id for run state, even though
    credentials live in App Integrations. Projects that never opened Configure would otherwise
    fail with "No Auto-Tag configuration found".
    """
    import json
    from datetime import datetime, timezone

    from sqlmodel import desc, select

    from models import AutotagConfigureDB, ProjectCompleteDetailsDB, ProjectDB

    project = db.get(ProjectDB, project_id)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project with ID {project_id} not found")

    existing = db.exec(
        select(AutotagConfigureDB)
        .where(AutotagConfigureDB.project_id == project_id)
        .order_by(desc(AutotagConfigureDB.created_at), desc(AutotagConfigureDB.id))
    ).first()
    if existing is not None:
        logger.info(
            "Heal config ensure: reusing config_id=%s project_id=%s platform=%s",
            existing.id,
            project_id,
            integration_key_for_platform(platform),
        )
        return existing

    creds = require_connected_credentials(db, platform)
    schema = dict(creds)
    key = integration_key_for_platform(platform)
    if key != "gtm":
        schema.setdefault("property_mode", "existing")
        prop_id = str(schema.get("property_id") or schema.get("propertyId") or "").strip()
        if prop_id.startswith("PR"):
            schema["property_id"] = prop_id
            schema["selected_existing_property"] = prop_id
        prop_name = str(schema.get("property_name") or schema.get("propertyName") or "").strip()
        if prop_name and not prop_id.startswith("PR"):
            try:
                enriched = enrich_adobe_launch_credentials_with_property_id(schema)
                schema.update(enriched)
                prop_id = str(schema.get("property_id") or "").strip()
                if prop_id.startswith("PR"):
                    schema["selected_existing_property"] = prop_id
            except ValueError as exc:
                logger.warning(
                    "Heal config ensure: property name resolve failed project_id=%s: %s",
                    project_id,
                    exc,
                )

    complete = db.exec(
        select(ProjectCompleteDetailsDB).where(
            ProjectCompleteDetailsDB.project_id == project_id,
            ProjectCompleteDetailsDB.is_active == True,  # noqa: E712
        )
    ).first()
    project_details: Dict[str, Any] = {}
    if complete and isinstance(complete.project_data, dict):
        project_details = complete.project_data

    now = datetime.now(timezone.utc)
    row = AutotagConfigureDB(
        project_id=project_id,
        auto_tag_schema_details=json.dumps(schema),
        auto_tag_project_details=json.dumps(project_details),
        auto_tag_status="configured",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_heal_connection(
        platform,
        creds,
        phase="ensure_autotag_configure",
        extra={"config_id": row.id, "project_id": project_id, "created": True},
    )
    logger.info(
        "Heal config ensure: created config_id=%s project_id=%s platform=%s",
        row.id,
        project_id,
        key,
    )
    return row
