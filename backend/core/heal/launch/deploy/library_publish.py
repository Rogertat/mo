"""Adobe Launch library publish for heal deploy."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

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
from core.heal.launch.deploy.manifest import (
    merge_launch_library_resource_ids,
    resolve_heal_library_publish_resource_ids,
)

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService

logger = logging.getLogger(__name__)


async def resolve_launch_library_resources(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    *,
    deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
    deploy_manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, List[str]]:
    """Resolve Launch resources to include in a library publish.

    Delegates to ``resolve_heal_library_publish_resource_ids`` so manifest
    created/updated ids are unioned with heal-scoped deploy-run dependencies.
    Never expands to property-wide dirty listing.

    ``service`` / auth / ``property_id`` are accepted for AutotagService API
    compatibility; resolution is heal-scoped ids only (no Reactor listing).
    """
    _ = (service, access_token, credentials, property_id)
    resources = resolve_heal_library_publish_resource_ids(
        deploy_manifest,
        deploy_resource_ids,
    )
    logger.info(
        "Resolved heal publish resources (manifest created/updated + deploy-run ids): %s",
        {
            resource_type: list(resources.get(resource_type) or [])
            for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
        },
    )
    return resources


async def build_launch_library_in_environment(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    library_id: str,
    environment_id: str,
    *,
    transition_before: Optional[str] = None,
    log_label: str = "",
) -> Tuple[str, Dict[str, Any]]:
    """Transition (optional), assign environment, build library, and wait for completion."""
    if transition_before:
        logger.info(
            "Transitioning Launch library %s with action '%s' before %s build",
            library_id,
            transition_before,
            log_label or environment_id,
        )
        await service.transition_launch_library(
            access_token, credentials, library_id, transition_before
        )
    await service.assign_launch_library_environment(
        access_token, credentials, library_id, environment_id
    )
    logger.info(
        "Building Launch library %s in environment %s (%s)",
        library_id,
        environment_id,
        log_label or environment_id,
    )
    build = await service.create_launch_library_build(access_token, credentials, library_id)
    build_id = str((build.get("data") or {}).get("id") or "")
    completed_build = await service.wait_for_launch_build(access_token, credentials, build_id)
    return build_id, completed_build


async def publish_launch_library(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    environments_result: List[Dict[str, Any]],
    library_name: str,
    *,
    target_environment: str = DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT,
    deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
    deploy_manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Publish pending Launch changes to development, staging, or production."""
    from core.deploy.orchestrator import (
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
    logger.info(
        "Starting Launch library publish to %s for property %s (library_name=%s)",
        target,
        property_id,
        library_name,
    )

    environment_upstream_extension_revision_ids: set[str] = set()
    for stage in launch_publish_prerequisite_stages(target):
        env_id = find_launch_environment_id(environments_result, stage)
        environment_upstream_extension_revision_ids.update(
            await service.capture_environment_upstream_extension_revision_ids(
                access_token, credentials, env_id
            )
        )
        await service.release_launch_environment(access_token, credentials, env_id)

    resources = await service.resolve_launch_library_resources(
        access_token,
        credentials,
        property_id,
        deploy_resource_ids=deploy_resource_ids,
        deploy_manifest=deploy_manifest,
    )
    resources = await service.resolve_launch_library_extension_dependencies(
        access_token,
        credentials,
        resources,
    )
    required_property_extensions = await service.collect_required_property_extension_head_ids(
        access_token,
        credentials,
        property_id,
        include_adobe_analytics=bool(resources.get("rules")),
    )
    resources = merge_launch_library_resource_ids(
        resources,
        {"extensions": required_property_extensions},
    )
    resources = await service.prepare_launch_resources_for_library(
        access_token,
        credentials,
        resources,
        target_build_environment_id=development_env_id,
        environment_upstream_extension_revision_ids=environment_upstream_extension_revision_ids,
    )
    total_resources = sum(len(resources.get(key) or []) for key in LAUNCH_LIBRARY_RESOURCE_TYPES)
    if total_resources == 0:
        logger.info(
            "Skipping Launch library publish for property %s — no publishable changes",
            property_id,
        )
        return {
            "skipped": True,
            "reason": "no_publishable_changes",
            "message": (
                "Nothing to build — no new changes to publish. "
                "Launch already has the latest configuration for the resources touched by this heal."
            ),
            "environment": target,
            "resources_added": {resource_type: 0 for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES},
        }

    # Phase 3.1 — capture currently assigned library on the target env before we publish.
    if isinstance(deploy_manifest, dict):
        try:
            from core.heal.manifest import set_publish_pre_snapshot

            target_env_id = {
                "development": development_env_id,
                "staging": staging_env_id,
                "production": production_env_id,
            }.get(target) or staging_env_id
            occupying = await service.get_launch_environment_library(
                access_token, credentials, target_env_id
            )
            occupying_data = (occupying or {}).get("data") or {}
            pre_library_id = str(occupying_data.get("id") or "").strip()
            pre_revision = str(
                ((occupying_data.get("meta") or {}).get("latest_revision_number"))
                or ((occupying_data.get("attributes") or {}).get("revision_number"))
                or pre_library_id
                or ""
            ).strip()
            if pre_library_id or pre_revision:
                set_publish_pre_snapshot(
                    deploy_manifest,
                    library_id=pre_library_id or None,
                    library_revision=pre_revision or None,
                    environment=target,
                )
        except Exception:  # noqa: BLE001 — snapshot is best-effort enterprise safety
            logger.debug("Launch pre_snapshot capture skipped", exc_info=True)

    library_data = await service.create_launch_library(
        access_token, credentials, property_id, library_name
    )
    library_id = str((library_data.get("data") or {}).get("id") or "")
    if not library_id:
        raise HTTPException(status_code=500, detail="Launch library was created without an id.")

    for resource_type in LAUNCH_LIBRARY_ADD_ORDER:
        await service.add_resources_to_launch_library(
            access_token,
            credentials,
            library_id,
            resource_type,
            list(resources.get(resource_type) or []),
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
        "resources_added": {
            resource_type: len(resources.get(resource_type) or [])
            for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
        },
    }

    if target == "development":
        library_url = extract_launch_build_artifact_url(dev_build)
        if not library_url:
            raise HTTPException(
                status_code=500,
                detail=f"Development build {dev_build_id} succeeded but no artifact URL was returned.",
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
                detail=f"Staging build {staging_build_id} succeeded but no artifact URL was returned.",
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
            detail=f"Production build {prod_build_id} succeeded but no artifact URL was returned.",
        )
    result["library_url"] = library_url
    return result


async def publish_launch_library_to_staging(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    environments_result: List[Dict[str, Any]],
    library_name: str,
    *,
    deploy_resource_ids: Optional[Dict[str, List[str]]] = None,
    deploy_manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Backward-compatible wrapper — publishes to staging."""
    return await publish_launch_library(
        service,
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        target_environment="staging",
        deploy_resource_ids=deploy_resource_ids,
        deploy_manifest=deploy_manifest,
    )
