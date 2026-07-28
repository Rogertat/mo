"""Heal deploy pre-publish verification."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from fastapi import HTTPException

from core.platform.launch.integrity import (
    extract_launch_analytics_report_suite_accounts,
    validate_configured_report_suites_on_launch_property,
    validate_launch_environment_host_consistency,
    validate_launch_extension_inventory_consistency,
    validate_launch_host_health,
    validate_report_suites_required_for_analytics_heal,
)

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService


async def verify_launch_heal_publish_readiness(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
) -> None:
    """Fail fast when dev/staging environments are missing or lack a host for library publish."""
    from core.deploy.orchestrator import (
        find_launch_environment_payload,
        launch_environment_display_name,
        launch_environment_host_id,
        validate_launch_publish_readiness,
    )

    prop_id = str(property_id or "").strip()
    if not prop_id:
        raise HTTPException(
            status_code=400,
            detail=(
                "Adobe Launch property is not configured. Select an existing Launch property "
                "in Auto-Tag configuration and save before Auto Heal."
            ),
        )
    environments = await service.list_property_environments(access_token, credentials, prop_id)
    readiness_error = validate_launch_publish_readiness(environments)
    if readiness_error:
        raise HTTPException(status_code=400, detail=readiness_error)

    for stage in ("development", "staging"):
        env_payload = find_launch_environment_payload(environments, stage)
        if not env_payload:
            continue
        host_id = launch_environment_host_id(env_payload)
        if not host_id:
            continue
        host_payload = await service.get_launch_resource(
            access_token, credentials, "hosts", host_id
        )
        host_error = validate_launch_host_health(
            host_payload,
            environment_name=launch_environment_display_name(env_payload),
            stage=stage,
        )
        if host_error:
            raise HTTPException(status_code=400, detail=host_error)

    host_consistency_error = validate_launch_environment_host_consistency(environments)
    if host_consistency_error:
        raise HTTPException(status_code=400, detail=host_consistency_error)

    extension_rows = await service.list_property_extensions(access_token, credentials, prop_id)
    extension_error = validate_launch_extension_inventory_consistency(extension_rows)
    if extension_error:
        raise HTTPException(status_code=400, detail=extension_error)


async def verify_analytics_report_suites_for_heal(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    report_suite_dev: Optional[str],
    report_suite_staging: Optional[str],
    report_suite_prod: Optional[str],
) -> None:
    """Verify configured RSIDs against the connected Launch property before Analytics heal deploy."""
    from core.deploy.orchestrator import is_usable_launch_property_id, normalize_launch_property_id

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

    extension_rows = await service.list_property_extensions(
        access_token,
        credentials,
        prop_id,
    )
    from core.platform.launch.integrity import analytics_extension_present_in_rows

    property_accounts = extract_launch_analytics_report_suite_accounts(extension_rows)
    mismatch_error = validate_configured_report_suites_on_launch_property(
        report_suite_dev,
        report_suite_staging,
        report_suite_prod,
        property_accounts,
        analytics_extension_present=analytics_extension_present_in_rows(extension_rows),
    )
    if mismatch_error:
        raise HTTPException(status_code=400, detail=mismatch_error)
