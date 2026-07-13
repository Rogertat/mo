"""Build Adobe Launch property setup summaries for the configure UI."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.deploy.orchestrator import AutotagService, canonical_extension_key_from_attributes

REQUIRED_LAUNCH_EXTENSIONS: List[Dict[str, str]] = [
    {
        "id": "adobe-analytics",
        "label": "Adobe Analytics",
        "purpose": "AppMeasurement beacons to report suites (/b/ss/)",
    },
    {
        "id": "client-data-layer",
        "label": "Adobe Client Data Layer",
        "purpose": "Read data layer paths for data elements",
    },
    {
        "id": "common-analytics-plugins",
        "label": "Common Analytics Plugins",
        "purpose": "Scroll depth and Analytics plugin actions",
    },
    {
        "id": "core",
        "label": "Core",
        "purpose": "Built-in Launch core (page info, cookies, etc.)",
    },
]

def _normalize_extension_rows(raw_extensions: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    for ext in raw_extensions:
        if not isinstance(ext, dict):
            continue
        ext_id = str(ext.get("id") or "").strip()
        attrs = ext.get("attributes") if isinstance(ext.get("attributes"), dict) else {}
        name = str(attrs.get("name") or "").strip()
        if not ext_id or not name:
            continue
        rows.append({"id": ext_id, "name": name})
    return rows


def _extension_status(
    required: List[Dict[str, str]],
    installed: List[Dict[str, str]],
    raw_extensions: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    installed_canonical = set()
    for ext in raw_extensions or []:
        if not isinstance(ext, dict):
            continue
        attrs = ext.get("attributes") if isinstance(ext.get("attributes"), dict) else {}
        canonical = canonical_extension_key_from_attributes(attrs)
        if canonical:
            installed_canonical.add(canonical)
    for row in installed:
        canonical = canonical_extension_key_from_attributes({"name": row["name"]})
        if canonical:
            installed_canonical.add(canonical)

    result: List[Dict[str, Any]] = []
    for item in required:
        canonical = item["id"]
        result.append(
            {
                **item,
                "installed": canonical in installed_canonical,
            }
        )
    return result


def _environment_rows(
    environments_result: List[Dict[str, Any]],
    environment_details: Dict[str, Any],
) -> List[Dict[str, Any]]:
    head_scripts = environment_details.get("head_tag_scripts") or {}
    rows: List[Dict[str, Any]] = []

    for env in environments_result:
        env_data = env.get("data") if isinstance(env.get("data"), dict) else env
        if not isinstance(env_data, dict):
            continue
        attrs = env_data.get("attributes") if isinstance(env_data.get("attributes"), dict) else {}
        env_id = str(env_data.get("id") or "").strip()
        stage = str(attrs.get("stage") or "").strip().lower()
        name = str(attrs.get("name") or stage or "environment").strip()
        library_url = ""
        meta = env_data.get("meta") if isinstance(env_data.get("meta"), dict) else {}
        sources = meta.get("script_sources") if isinstance(meta.get("script_sources"), list) else []
        if sources and isinstance(sources[0], dict):
            library_url = str(sources[0].get("minified") or sources[0].get("full") or "").strip()
        if not library_url:
            library_url = str(head_scripts.get(stage) or "").strip()
        rows.append(
            {
                "environment_id": env_id,
                "stage": stage,
                "name": name,
                "library_url": library_url,
                "embed_script": head_scripts.get(stage) or "",
            }
        )

    if rows:
        return rows

    for info in environment_details.get("environments") or []:
        if not isinstance(info, dict):
            continue
        stage = str(info.get("environment_stage") or "").strip().lower()
        rows.append(
            {
                "environment_id": str(info.get("environment_id") or "").strip(),
                "stage": stage,
                "name": str(info.get("environment_name") or stage).strip(),
                "library_url": str(info.get("library_url") or "").strip(),
                "embed_script": str((environment_details.get("head_tag_scripts") or {}).get(stage) or ""),
            }
        )
    return rows


def _deploy_catalog_from_project(project_data: Dict[str, Any]) -> Dict[str, Any]:
    service = AutotagService()
    xdr_config = {"details": project_data, **project_data}
    data_elements = service.extract_data_elements(xdr_config)
    rules = service.extract_rules(xdr_config)
    return {
        "data_elements": [
            {
                "name": item.get("name"),
                "path": item.get("path"),
                "evar_name": item.get("evar_name"),
                "dimension": item.get("original_dimension_name"),
            }
            for item in data_elements
            if isinstance(item, dict)
        ],
        "rules": [
            {
                "name": item.get("name"),
                "metric_name": item.get("metric_name"),
                "event_key": item.get("event_key"),
                "trigger_type": item.get("trigger_type"),
                "beacon_type": item.get("beacon_type"),
            }
            for item in rules
            if isinstance(item, dict)
        ],
        "data_element_count": len(data_elements),
        "rule_count": len(rules),
    }


async def build_launch_setup_summary(
    *,
    access_token: str,
    api_key: str,
    ims_org: str,
    property_id: str,
    report_suite_dev: str = "",
    report_suite_staging: str = "",
    report_suite_prod: str = "",
    project_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return Launch property setup: extensions, environments, analytics mapping, deploy catalog."""
    from core.deploy.orchestrator import AdobeCredentials

    credentials = AdobeCredentials(
        client_secret="",
        api_key=api_key,
        ims_org=ims_org,
        technical_account_id="",
        ims="ims-na1.adobelogin.com",
        scopes="",
    )
    service = AutotagService()

    installed_raw = await service.list_property_extensions(access_token, credentials, property_id)
    installed = _normalize_extension_rows(installed_raw)
    extensions = _extension_status(REQUIRED_LAUNCH_EXTENSIONS, installed, installed_raw)

    environments_result = await service.list_property_environments(
        access_token, credentials, property_id
    )
    environment_details = service.generate_environment_details(environments_result)
    environments = _environment_rows(environments_result, environment_details)

    analytics_integration = {
        "report_suite_dev": str(report_suite_dev or "").strip(),
        "report_suite_staging": str(report_suite_staging or "").strip(),
        "report_suite_prod": str(report_suite_prod or "").strip(),
        "environment_mapping": [
            {"stage": "development", "report_suite": str(report_suite_dev or "").strip()},
            {"stage": "staging", "report_suite": str(report_suite_staging or "").strip()},
            {"stage": "production", "report_suite": str(report_suite_prod or "").strip()},
        ],
    }

    deploy_catalog: Dict[str, Any] = {
        "data_elements": [],
        "rules": [],
        "data_element_count": 0,
        "rule_count": 0,
        "source": "none",
    }
    if isinstance(project_data, dict) and project_data.get("goals"):
        deploy_catalog = _deploy_catalog_from_project(project_data)
        deploy_catalog["source"] = "define_goals"

    return {
        "property_id": property_id,
        "extensions": extensions,
        "extensions_installed_count": sum(1 for e in extensions if e.get("installed")),
        "extensions_required_count": len(extensions),
        "environments": environments,
        "analytics_integration": analytics_integration,
        "deploy_catalog": deploy_catalog,
    }
