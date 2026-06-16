"""Adobe Launch Auto-Heal integrity gates (RSID, hosts, environment consistency, dedupe)."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

LAUNCH_LIBRARY_RESOURCE_TYPES = ("rules", "data_elements", "extensions")

REPORT_SUITE_ENV_SPECS = (
    ("development", "Development"),
    ("staging", "Staging"),
    ("production", "Production"),
)

HOST_UNAVAILABLE_STATUSES = frozenset({"unavailable", "disabled", "error", "failed"})

LAUNCH_PUBLISH_STAGES = ("development", "staging", "production")
DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT = "staging"


def normalize_launch_publish_environment(value: Any) -> str:
    """Normalize a Launch library publish target (development, staging, or production)."""
    stage = str(value or DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT).strip().lower()
    if stage in LAUNCH_PUBLISH_STAGES:
        return stage
    return DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT


def launch_publish_prerequisite_stages(target_environment: str) -> Tuple[str, ...]:
    """Return Launch environment stages that must exist before publishing to the target."""
    target = normalize_launch_publish_environment(target_environment)
    if target == "development":
        return ("development",)
    if target == "staging":
        return ("development", "staging")
    return ("development", "staging", "production")


def validate_report_suites_required_for_analytics_heal(
    report_suite_dev: Optional[str],
    report_suite_staging: Optional[str],
    report_suite_prod: Optional[str],
) -> Optional[str]:
    """
    Module 2 — block Analytics heal when any environment RSID is missing.

    Returns an error message when validation fails, else None.
    """
    values = {
        "Development": str(report_suite_dev or "").strip(),
        "Staging": str(report_suite_staging or "").strip(),
        "Production": str(report_suite_prod or "").strip(),
    }
    missing = [label for label, value in values.items() if not value]

    if not missing:
        return None

    if len(missing) == 3:
        return (
            "Analytics Auto-Heal requires report suite configuration. "
            "Set development, staging, and production report suite IDs in Auto-Tag "
            "before deploying Adobe Analytics rules."
        )

    return (
        f"Report suite ID required for {', '.join(missing)}. "
        "Configure all three report suite environments in Auto-Tag before Analytics heal."
    )


def format_report_suite_access_error(rsid: str, ims_org: str) -> str:
    org = str(ims_org or "").strip() or "your IMS org"
    return (
        f"Report suite '{rsid}' is invalid or not accessible for IMS org {org}. "
        "Verify the report suite ID in Auto-Tag configuration."
    )


def format_analytics_discovery_error(response_status: int, response_text: str) -> str:
    """Turn Analytics discovery/me failures into actionable Auto-Heal errors."""
    payload: Dict[str, Any] = {}
    if response_text:
        try:
            parsed = json.loads(response_text)
            if isinstance(parsed, dict):
                payload = parsed
        except json.JSONDecodeError:
            payload = {}

    error_code = str(payload.get("error_code") or "").strip()
    message = str(payload.get("message") or "").strip()

    if error_code == "403003" or "api key is invalid" in message.lower():
        return (
            "Adobe rejected the configured Client ID for Analytics API calls "
            f"(error {error_code or '403003'}). "
            "Confirm Auto-Tag Step 1 Client ID matches Adobe Developer Console, "
            "add the Adobe Analytics API to that credential, and save configuration."
        )

    if response_status in {401, 403}:
        return (
            "Adobe Analytics discovery is not authorized for the configured credentials. "
            "In Adobe Developer Console, add the Adobe Analytics API to the OAuth "
            "Server-to-Server credential, assign Analytics access for your IMS org, "
            "save Auto-Tag configuration, and retry."
        )

    if message:
        return (
            "Could not verify report suite IDs with Adobe Analytics "
            f"(HTTP {response_status}: {message}). "
            "Confirm IMS credentials include Analytics API access."
        )

    return (
        "Could not verify report suite IDs with Adobe Analytics. "
        "Confirm IMS credentials include Analytics API access."
    )


def dedupe_launch_prepared_resources(
    prepared: Dict[str, List[str]],
) -> Dict[str, List[str]]:
    """
    Module 12 — ensure each Launch resource id appears once per type before library POST.

    Preserves first-seen order; logs skipped duplicates at INFO.
    """
    deduped: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES:
        seen: Set[str] = set()
        for resource_id in prepared.get(resource_type) or []:
            normalized = str(resource_id or "").strip()
            if not normalized:
                continue
            if normalized in seen:
                logger.info(
                    "Skipping duplicate Launch %s id %s in library resource list.",
                    resource_type,
                    normalized,
                )
                continue
            seen.add(normalized)
            deduped[resource_type].append(normalized)
    return deduped


def _extension_package_key(extension_row: Dict[str, Any]) -> Tuple[str, str]:
    """Return (package_name, version) from a Reactor extension payload."""
    attrs = extension_row.get("attributes") if isinstance(extension_row.get("attributes"), dict) else {}
    package = attrs.get("display_name") or attrs.get("name") or ""
    version = str(attrs.get("version") or "").strip()
    delegate = str(attrs.get("delegate_descriptor_id") or "").strip()
    name_key = str(package or delegate).strip().lower()
    return name_key, version


def validate_launch_extension_inventory_consistency(
    extension_rows: List[Dict[str, Any]],
) -> Optional[str]:
    """
    Module 11 (partial) — detect duplicate extension packages with conflicting versions.

    Extensions are property-scoped; this catches misconfigured duplicate installs.
    """
    versions_by_package: Dict[str, str] = {}
    for row in extension_rows:
        if not isinstance(row, dict):
            continue
        data = row.get("data") if isinstance(row.get("data"), dict) else row
        if not isinstance(data, dict):
            continue
        package_key, version = _extension_package_key(data)
        if not package_key:
            continue
        prior = versions_by_package.get(package_key)
        if prior is None:
            versions_by_package[package_key] = version
            continue
        if version and prior and version != prior:
            display = str((data.get("attributes") or {}).get("display_name") or package_key)
            return (
                f"Adobe Launch extension '{display}' has inconsistent versions on this property "
                f"({prior} vs {version}). Align extension versions in Adobe Tags before Auto Heal."
            )
    return None


def validate_launch_environment_host_consistency(
    environments_result: List[Dict[str, Any]],
) -> Optional[str]:
    """Module 11 — surface host assignment drift across dev, staging, and production."""
    from autotag_main import (
        find_launch_environment_payload,
        launch_environment_display_name,
        launch_environment_host_id,
    )

    host_by_stage: Dict[str, str] = {}
    name_by_stage: Dict[str, str] = {}

    for stage in ("development", "staging", "production"):
        env_payload = find_launch_environment_payload(environments_result, stage)
        if not env_payload:
            continue
        host_id = launch_environment_host_id(env_payload)
        if host_id:
            host_by_stage[stage] = host_id
            name_by_stage[stage] = launch_environment_display_name(env_payload)

    if len(host_by_stage) < 2:
        return None

    unique_hosts = set(host_by_stage.values())
    if len(unique_hosts) <= 1:
        return None

    staging_host = host_by_stage.get("staging")
    if not staging_host:
        return None

    mismatched = [
        f"{stage} ({name_by_stage.get(stage, stage)})"
        for stage, host_id in host_by_stage.items()
        if stage != "staging" and host_id != staging_host
    ]
    if not mismatched:
        return None

    return (
        "Adobe Launch environment host assignments differ across environments. "
        f"Staging uses host {staging_host}; these environments use a different host: "
        f"{', '.join(mismatched)}. Align hosts in Adobe Tags before publishing healed rules to staging."
    )


def validate_launch_host_health(
    host_payload: Optional[Dict[str, Any]],
    *,
    environment_name: str,
    stage: str,
) -> Optional[str]:
    """
    Module 10 — fail when a Reactor host resource indicates it cannot accept builds.
    """
    if not isinstance(host_payload, dict):
        return (
            f'Adobe Launch environment "{environment_name}" ({stage}) host could not be loaded. '
            "Verify the host assignment in Adobe Tags."
        )
    data = host_payload.get("data") if isinstance(host_payload.get("data"), dict) else host_payload
    if not isinstance(data, dict):
        return (
            f'Adobe Launch environment "{environment_name}" ({stage}) host could not be loaded. '
            "Verify the host assignment in Adobe Tags."
        )
    attrs = data.get("attributes") if isinstance(data.get("attributes"), dict) else {}
    host_name = str(attrs.get("name") or data.get("id") or "host").strip()
    status = str(attrs.get("status") or attrs.get("state") or "").strip().lower()
    if status and status in HOST_UNAVAILABLE_STATUSES:
        return (
            f'Adobe Launch host "{host_name}" for environment "{environment_name}" ({stage}) '
            f'is unavailable (status: {status}). Fix or reassign the host in Adobe Tags.'
        )
    host_type = str(attrs.get("type_of") or attrs.get("type") or "").strip().lower()
    if not host_type:
        return (
            f'Adobe Launch host "{host_name}" for environment "{environment_name}" ({stage}) '
            "has no host type configured. Assign an Akamai-managed or SFTP host in Adobe Tags."
        )
    return None
