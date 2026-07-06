"""Adobe Launch heal rollback publish operations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List

from fastapi import HTTPException

from services.adobe_launch_integrity import (
    DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    launch_publish_prerequisite_stages,
    normalize_launch_publish_environment,
)
from services.launch_auto_heal.deploy.constants import (
    LAUNCH_LIBRARY_ADD_ORDER,
    LAUNCH_LIBRARY_RESOURCE_TYPES,
)
from services.launch_auto_heal.deploy.library_publish import build_launch_library_in_environment

if TYPE_CHECKING:
    from autotag_main import AutotagService

logger = logging.getLogger(__name__)


async def prepare_launch_rollback_resources(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    resources: Dict[str, List[str]],
) -> Dict[str, List[str]]:
    """Disable heal resources and resolve library-ready revision ids for rollback publish."""
    prepared: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    for resource_type in ("rules", "data_elements"):
        for resource_id in resources.get(resource_type) or []:
            revised_id = await service.disable_launch_resource_for_rollback(
                access_token,
                credentials,
                resource_type,
                resource_id,
            )
            prepared[resource_type].append(revised_id)
    return prepared


async def publish_launch_rollback(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    environments_result: List[Dict[str, Any]],
    library_name: str,
    rollback_resource_ids: Dict[str, List[str]],
    *,
    target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
) -> Dict[str, Any]:
    """Remove heal resources by disabling them and publishing a rollback library."""
    from autotag_main import (
        _reactor_error_detail,
        extract_launch_build_artifact_url,
        find_launch_environment_id,
        validate_launch_publish_readiness,
    )

    target = normalize_launch_publish_environment(target_environment)
    readiness_error = validate_launch_publish_readiness(
        environments_result, target_environment=target
    )
    if readiness_error:
        raise HTTPException(status_code=400, detail=readiness_error)

    development_env_id = find_launch_environment_id(environments_result, "development")
    staging_env_id = find_launch_environment_id(environments_result, "staging")
    production_env_id = find_launch_environment_id(environments_result, "production")

    resources = {
        "rules": list(rollback_resource_ids.get("rules") or []),
        "data_elements": list(rollback_resource_ids.get("data_elements") or []),
        "extensions": [],
    }
    total_resources = len(resources["rules"]) + len(resources["data_elements"])
    if total_resources == 0:
        return {"skipped": True, "reason": "no_resources", "environment": target}

    environment_upstream_extension_revision_ids: set[str] = set()
    for stage in launch_publish_prerequisite_stages(target):
        env_id = find_launch_environment_id(environments_result, stage)
        environment_upstream_extension_revision_ids.update(
            await service.capture_environment_upstream_extension_revision_ids(
                access_token, credentials, env_id
            )
        )
        await service.release_launch_environment(access_token, credentials, env_id)

    resources = await prepare_launch_rollback_resources(
        service, access_token, credentials, resources
    )
    resources = await service.prepare_launch_resources_for_library(
        access_token,
        credentials,
        resources,
        resources_already_revised=True,
        target_build_environment_id=development_env_id,
        environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
    )
    total_resources = sum(len(resources.get(key) or []) for key in LAUNCH_LIBRARY_RESOURCE_TYPES)
    if total_resources == 0:
        raise HTTPException(
            status_code=400,
            detail="No Launch heal resources could be prepared for rollback publish.",
        )

    library_data = await service.create_launch_library(
        access_token, credentials, property_id, library_name
    )
    library_id = str((library_data.get("data") or {}).get("id") or "")
    if not library_id:
        raise HTTPException(status_code=500, detail="Launch rollback library was created without an id.")

    for resource_type in LAUNCH_LIBRARY_ADD_ORDER:
        await service.add_resources_to_launch_library(
            access_token,
            credentials,
            library_id,
            resource_type,
            list(resources.get(resource_type) or []),
        )

    dev_build_id, dev_build = await build_launch_library_in_environment(
        service,
        access_token,
        credentials,
        library_id,
        development_env_id,
        log_label="development",
    )
    result: Dict[str, Any] = {
        "environment": target,
        "library_id": library_id,
        "library_name": library_name,
        "development_build_id": dev_build_id,
        "resources_disabled": {
            "rules": len(resources.get("rules") or []),
            "data_elements": len(resources.get("data_elements") or []),
        },
    }

    if target == "development":
        library_url = extract_launch_build_artifact_url(dev_build)
        if not library_url:
            raise HTTPException(
                status_code=500,
                detail=f"Rollback development build {dev_build_id} succeeded but no artifact URL was returned.",
            )
        result["library_url"] = library_url
        return result

    staging_build_id, staging_build = await build_launch_library_in_environment(
        service,
        access_token,
        credentials,
        library_id,
        staging_env_id,
        transition_before="submit",
        log_label="staging",
    )
    result["staging_build_id"] = staging_build_id

    if target == "staging":
        library_url = extract_launch_build_artifact_url(staging_build)
        if not library_url:
            raise HTTPException(
                status_code=500,
                detail=f"Rollback staging build {staging_build_id} succeeded but no artifact URL was returned.",
            )
        result["library_url"] = library_url
        return result

    prod_build_id, prod_build = await build_launch_library_in_environment(
        service,
        access_token,
        credentials,
        library_id,
        production_env_id,
        transition_before="approve",
        log_label="production",
    )
    result["production_build_id"] = prod_build_id
    library_url = extract_launch_build_artifact_url(prod_build)
    if not library_url:
        raise HTTPException(
            status_code=500,
            detail=f"Rollback production build {prod_build_id} succeeded but no artifact URL was returned.",
        )
    result["library_url"] = library_url
    return result


async def publish_launch_rollback_to_staging(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    environments_result: List[Dict[str, Any]],
    library_name: str,
    rollback_resource_ids: Dict[str, List[str]],
) -> Dict[str, Any]:
    """Backward-compatible wrapper — rollback publish to staging."""
    return await publish_launch_rollback(
        service,
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        rollback_resource_ids,
        target_environment="staging",
    )
