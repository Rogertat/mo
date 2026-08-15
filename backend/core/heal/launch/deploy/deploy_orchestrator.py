"""Heal deploy orchestration helpers for execute_implementation."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core.platform.launch.integrity import normalize_launch_publish_environment
from core.heal.launch.core.deploy_plan import (
    apply_scoped_goals_to_xdr_config,
    build_adobe_deploy_plan,
    resolve_scoped_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from core.heal.launch.deploy.constants import LAUNCH_LIBRARY_RESOURCE_TYPES
from core.heal.launch.deploy.manifest import (
    collect_deploy_run_resource_ids,
    heal_manifest_has_publishable_changes,
    resolve_heal_library_publish_resource_ids,
)

logger = logging.getLogger(__name__)


@dataclass
class HealDeployContext:
    """Scoped state for an Adobe Launch heal deploy run."""

    heal_context: Dict[str, Any]
    heal_plan: Dict[str, Any]
    deploy_xdr_config: Any
    deploy_manifest: Dict[str, Any]
    configure_only: bool = False
    heal_needs_publish: bool = True
    reuse_launch_entities: bool = False
    heal_skip_global_rule: bool = False


def resolve_heal_needs_publish(
    deploy_manifest: Optional[Dict[str, Any]],
    *,
    configure_only: bool = False,
) -> bool:
    """True when the heal manifest recorded created/updated Launch resources to publish."""
    return heal_manifest_has_publishable_changes(deploy_manifest) and not configure_only


def should_skip_heal_library_publish(
    deploy_manifest: Optional[Dict[str, Any]],
    heal_context: Dict[str, Any],
) -> bool:
    """True when library build/publish should be skipped for this heal run."""
    configure_only = bool(heal_context.get("configure_only"))
    return not resolve_heal_needs_publish(
        deploy_manifest,
        configure_only=configure_only,
    )


def build_skipped_library_result(
    *,
    reason: str,
    rules_to_create: List[Any],
    rules_results: List[Any],
    data_element_results: List[Any],
) -> Dict[str, Any]:
    """Build step-6 completion payload when library publish is skipped."""
    skip_message = (
        "Configure-only heal — Launch resources updated without building a library."
        if reason == "configure_only"
        else (
            "Nothing to build — no new changes to publish. "
            "Launch already has the latest configuration for the resources touched by this heal."
        )
    )
    return {
        "skipped": True,
        "reason": reason,
        "message": skip_message,
        "deploy_stats": {
            "rules_extracted": len(rules_to_create),
            "rules_touched": len(rules_results),
            "data_elements_touched": len(data_element_results),
            "rules_in_publish_scope": 0,
            "data_elements_in_publish_scope": 0,
        },
    }


def prepare_heal_deploy_context(
    request: Any,
    autotag_service: Any,
) -> HealDeployContext:
    """Build scoped goals, manifest, and deploy config for a heal implementation."""
    from core.platform.launch.manifest import new_adobe_deploy_manifest

    heal_context = request.heal_context or {}
    config_data = autotag_service._get_config_data(request.xdr_config)
    heal_plan = build_adobe_deploy_plan(config_data, heal_context)
    provenance_validation = heal_plan.get("provenance_validation") or {}
    if not provenance_validation.get("publish_authorized", False):
        blockers = provenance_validation.get("blockers") or []
        raise HTTPException(
            status_code=409,
            detail={
                "code": "contract_provenance_not_authorized",
                "message": (
                    "Auto Heal cannot mutate or publish Launch resources because "
                    "one or more selected contracts lack fresh, verifiable provenance."
                ),
                "blockers": blockers,
            },
        )
    trigger_mode_validation = heal_plan.get("trigger_mode_validation") or {}
    # Fail closed: interaction heals must present an explicit publish_authorized
    # True. A missing/empty validation must not default-allow (Subscribe-style
    # blocked inject previously published Click rules without push code).
    from core.heal.launch.core.scenario_registry import heal_rows_from_context
    from core.heal.launch.core.duplicate_preflight import trigger_mode_blocker_message

    heal_rows_for_gate = heal_rows_from_context(heal_context)
    if heal_rows_for_gate:
        # Interaction heals: require an explicit True. Missing validation must not
        # default-allow (blocked inject previously published Click rules without push).
        if "publish_authorized" not in trigger_mode_validation:
            trigger_publish_ok = False
        else:
            trigger_publish_ok = trigger_mode_validation.get("publish_authorized") is True
    else:
        trigger_publish_ok = bool(
            trigger_mode_validation.get("not_applicable")
            or trigger_mode_validation.get("publish_authorized", True)
        )
    if not trigger_publish_ok:
        blockers = list(trigger_mode_validation.get("blockers") or [])
        if not blockers and heal_rows_for_gate:
            blockers = [
                {
                    "trigger_mode": "blocked",
                    "trigger_mode_reason": "trigger_mode_decision_missing",
                    "message": trigger_mode_blocker_message(
                        "trigger_mode_decision_missing"
                    ),
                }
            ]
        duplicate_blockers = [
            blocker
            for blocker in blockers
            if str(blocker.get("trigger_mode_reason") or "")
            == "duplicate_risk_preflight_required"
        ]
        code = (
            "duplicate_risk_blocked"
            if duplicate_blockers and len(duplicate_blockers) == len(blockers)
            else "trigger_mode_blocked"
        )
        primary_reason = str(
            (blockers[0] or {}).get("trigger_mode_reason") or ""
        ).strip() if blockers else ""
        primary_message = str((blockers[0] or {}).get("message") or "").strip() if blockers else ""
        raise HTTPException(
            status_code=409,
            detail={
                "code": code,
                "message": primary_message
                or trigger_mode_blocker_message(primary_reason)
                or (
                    "Auto Heal blocked one or more interactions: trigger mode "
                    "requirements are not met (duplicate risk, missing approval, "
                    "or contradictory evidence)."
                ),
                "blockers": blockers,
                "duplicate_risk_preflight": heal_plan.get("duplicate_risk_preflight"),
            },
        )

    scoped_data = heal_plan.get("scoped_project_data") or resolve_scoped_project_data_for_heal(
        config_data, heal_context
    )
    validation_error = validate_heal_deploy_project_data(scoped_data, heal_context)
    if validation_error:
        raise HTTPException(status_code=400, detail=validation_error)

    deploy_xdr_config = apply_scoped_goals_to_xdr_config(request.xdr_config, scoped_data)
    deploy_manifest = new_adobe_deploy_manifest(
        issue_types=list(heal_context.get("issue_types") or []),
        categories=list(heal_context.get("categories") or []),
        deploy_all_goals=bool(heal_context.get("deploy_all_goals")),
        scenario_ids=list(heal_context.get("scenario_ids") or []),
        row_keys=list(heal_context.get("row_keys") or []),
        property_id=str(request.existing_property_id or "").strip() or None,
    )
    deploy_manifest["contract_provenance"] = {
        "validation": provenance_validation,
    }
    deploy_manifest["trigger_mode"] = {
        "validation": trigger_mode_validation,
        "duplicate_risk_preflight": heal_plan.get("duplicate_risk_preflight"),
    }
    logger.info(
        "Adobe heal deploy scoped to scenario_ids=%s issue_types=%s",
        heal_context.get("scenario_ids"),
        heal_context.get("issue_types"),
    )
    scoped_metric_names: List[str] = []
    for goal in scoped_data.get("goals") or []:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if isinstance(metric, dict) and metric.get("metric_name"):
                        scoped_metric_names.append(str(metric["metric_name"]))
    logger.info(
        "Adobe heal deploy scoped metrics (%s): %s",
        len(scoped_metric_names),
        scoped_metric_names,
    )
    configure_only = bool(heal_context.get("configure_only"))
    heal_needs_publish = resolve_heal_needs_publish(
        deploy_manifest,
        configure_only=configure_only,
    )
    existing_property_id = str(request.existing_property_id or "").strip()
    return HealDeployContext(
        heal_context=heal_context,
        heal_plan=heal_plan,
        deploy_xdr_config=deploy_xdr_config,
        deploy_manifest=deploy_manifest,
        configure_only=configure_only,
        heal_needs_publish=heal_needs_publish,
        reuse_launch_entities=bool(existing_property_id),
    )


async def run_heal_library_publish(
    service: Any,
    *,
    access_token: str,
    credentials: Any,
    property_id: str,
    environments_result: List[Dict[str, Any]],
    heal_context: Dict[str, Any],
    deploy_manifest: Dict[str, Any],
    rules_to_create: List[Any],
    rules_results: List[Any],
    data_element_results: List[Any],
) -> Dict[str, Any]:
    """Publish a heal library to the configured Launch environment."""
    contract_provenance = deploy_manifest.get("contract_provenance")
    if isinstance(contract_provenance, dict):
        validation = contract_provenance.get("validation")
        if isinstance(validation, dict) and not validation.get(
            "publish_authorized", False
        ):
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "contract_provenance_not_authorized",
                    "message": "Launch library publish blocked by provenance validation.",
                    "blockers": validation.get("blockers") or [],
                },
            )
    library_name = f"Auto Heal {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    # Manifest tracks created/updated only. Reused ("Skipping unchanged") data elements
    # are still required by Set Variables %DE% tokens, so merge this deploy run's ids
    # into publish scope. Do not record reused DEs as created/updated (rollback stays surgical).
    heal_publish_resource_ids = resolve_heal_library_publish_resource_ids(
        deploy_manifest,
        collect_deploy_run_resource_ids(rules_results, data_element_results),
    )
    logger.info(
        "Heal library publish scope (manifest created/updated + deploy-run dependencies): %s",
        {
            resource_type: list(heal_publish_resource_ids.get(resource_type) or [])
            for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES
        },
    )
    publish_environment = normalize_launch_publish_environment(
        heal_context.get("publish_environment")
    )
    library_build_result = await service.publish_launch_library(
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        target_environment=publish_environment,
        deploy_resource_ids=heal_publish_resource_ids,
        deploy_manifest=deploy_manifest,
    )
    if library_build_result.get("skipped"):
        library_build_result = {
            **library_build_result,
            "deploy_stats": {
                "rules_extracted": len(rules_to_create),
                "rules_touched": len(rules_results),
                "data_elements_touched": len(data_element_results),
                "rules_in_publish_scope": len(heal_publish_resource_ids.get("rules") or []),
                "data_elements_in_publish_scope": len(
                    heal_publish_resource_ids.get("data_elements") or []
                ),
            },
        }
    return library_build_result
