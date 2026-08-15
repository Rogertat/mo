"""Adobe Launch heal rollback publish operations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List

from fastapi import HTTPException

from core.platform.launch.integrity import (
    DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    launch_publish_prerequisite_stages,
    normalize_launch_publish_environment,
)
from core.heal.launch.deploy.constants import (
    LAUNCH_LIBRARY_ADD_ORDER,
    LAUNCH_LIBRARY_RESOURCE_TYPES,
)

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService

logger = logging.getLogger(__name__)


async def prepare_launch_rollback_resources(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    resources: Dict[str, List[str]],
) -> Dict[str, List[str]]:
    """Disable healed rules and resolve library-ready revision ids."""
    prepared: Dict[str, List[str]] = {key: [] for key in LAUNCH_LIBRARY_RESOURCE_TYPES}
    for resource_id in resources.get("rules") or []:
        revised_id = await service.disable_launch_resource_for_rollback(
            access_token,
            credentials,
            "rules",
            resource_id,
        )
        prepared["rules"].append(revised_id)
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
    restored_resource_ids: Dict[str, List[str]] | None = None,
    target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    allow_empty_library: bool = False,
) -> Dict[str, Any]:
    """Publish disabled healed rules plus restored pre-heal resource revisions.

    ``allow_empty_library`` is retained for call-site compatibility; disable-and-
    publish always attaches at least the disabled rule revisions when present.
    """
    from core.deploy.orchestrator import (
        extract_launch_build_artifact_url,
        find_launch_environment_id,
        validate_launch_publish_readiness,
    )

    _ = allow_empty_library

    target = normalize_launch_publish_environment(target_environment)
    readiness_error = validate_launch_publish_readiness(
        environments_result, target_environment=target
    )
    if readiness_error:
        raise HTTPException(status_code=400, detail=readiness_error)

    development_env_id = find_launch_environment_id(environments_result, "development")
    staging_env_id = find_launch_environment_id(environments_result, "staging")
    production_env_id = find_launch_environment_id(environments_result, "production")

    resources_to_disable = {
        "rules": list(rollback_resource_ids.get("rules") or []),
        "data_elements": [],
        "extensions": [],
    }
    restored_resources = {
        "rules": list((restored_resource_ids or {}).get("rules") or []),
        "data_elements": list((restored_resource_ids or {}).get("data_elements") or []),
        "extensions": [],
    }
    total_resources = (
        len(resources_to_disable["rules"])
        + len(restored_resources["rules"])
        + len(restored_resources["data_elements"])
    )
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

    disabled_resources = await service.prepare_launch_rollback_resources(
        access_token, credentials, resources_to_disable
    )
    disabled_resources = await service.prepare_launch_resources_for_library(
        access_token,
        credentials,
        disabled_resources,
        resources_already_revised=True,
        target_build_environment_id=development_env_id,
        environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
        force_enabled=False,
    )
    restored_resources = await service.prepare_launch_resources_for_library(
        access_token,
        credentials,
        restored_resources,
        target_build_environment_id=development_env_id,
        environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
    )
    resources = {
        resource_type: list(
            dict.fromkeys(
                list(disabled_resources.get(resource_type) or [])
                + list(restored_resources.get(resource_type) or [])
            )
        )
        for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
    }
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

    logger.info(
        "Building Launch rollback library %s (disabled rules=%s restored rules=%s data_elements=%s)",
        library_id,
        len(disabled_resources.get("rules") or []),
        len(restored_resources.get("rules") or []),
        len(restored_resources.get("data_elements") or []),
    )

    dev_build_id, dev_build = await service._build_launch_library_in_environment(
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
            "rules": len(disabled_resources.get("rules") or []),
            "data_elements": 0,
        },
        "resources_restored": {
            "rules": len(restored_resources.get("rules") or []),
            "data_elements": len(restored_resources.get("data_elements") or []),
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

    staging_build_id, staging_build = await service._build_launch_library_in_environment(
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

    prod_build_id, prod_build = await service._build_launch_library_in_environment(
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


async def republish_launch_pre_snapshot(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    environments_result: List[Dict[str, Any]],
    *,
    library_id: str,
    target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    library_revision: str = "",
) -> Dict[str, Any]:
    """Re-promote the pre-heal library onto the target environment (Option B / §13.1.6).

    Mirrors GTM ``republish_container_version``: when heal captured
    ``publish.pre_snapshot.library_id``, rollback restores that library live
    instead of publishing a new surgical rollback library.
    """
    from core.deploy.orchestrator import (
        extract_launch_build_artifact_url,
        find_launch_environment_id,
        validate_launch_publish_readiness,
    )

    prior_library_id = str(library_id or "").strip()
    if not prior_library_id:
        raise HTTPException(
            status_code=400,
            detail="Launch pre_snapshot library_id is required to restore the prior library.",
        )

    target = normalize_launch_publish_environment(target_environment)
    readiness_error = validate_launch_publish_readiness(
        environments_result, target_environment=target
    )
    if readiness_error:
        raise HTTPException(status_code=400, detail=readiness_error)

    target_env_id = find_launch_environment_id(environments_result, target)
    if not target_env_id:
        raise HTTPException(
            status_code=400,
            detail=f"Launch {target} environment was not found for pre_snapshot restore.",
        )

    # Free prerequisite + target stages so the prior library can be assigned
    # (Adobe allows one active library per environment).
    for stage in launch_publish_prerequisite_stages(target):
        env_id = find_launch_environment_id(environments_result, stage)
        if env_id:
            await service.release_launch_environment(access_token, credentials, env_id)
    await service.release_launch_environment(
        access_token,
        credentials,
        target_env_id,
        reserved_for_library_id=prior_library_id,
    )

    logger.info(
        "Restoring Launch pre_snapshot library %s onto %s (%s)%s",
        prior_library_id,
        target,
        target_env_id,
        f" revision={library_revision}" if library_revision else "",
    )

    build_id, completed_build = await service._build_launch_library_in_environment(
        access_token,
        credentials,
        prior_library_id,
        target_env_id,
        log_label=f"pre_snapshot:{target}",
    )
    library_url = extract_launch_build_artifact_url(completed_build)
    if not library_url:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Pre-snapshot restore build {build_id} for library {prior_library_id} "
                "succeeded but no artifact URL was returned."
            ),
        )

    return {
        "environment": target,
        "library_id": prior_library_id,
        "library_revision": str(library_revision or "").strip() or None,
        "library_url": library_url,
        "build_id": build_id,
        "pre_snapshot_restored": True,
        f"{target}_build_id": build_id,
    }
