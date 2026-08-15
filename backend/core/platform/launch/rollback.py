"""Rollback Adobe Launch Auto Heal deploy by deleting manifest-tracked entities."""



from __future__ import annotations



import json

import logging

import time

from datetime import datetime, timezone
from threading import Lock

from typing import Any, Dict, List, Optional, Tuple



from sqlmodel import Session



from core.deploy.orchestrator import (
    AdobeCredentials,
    autotag_service,
    resolve_adobe_credentials_from_storage,
    revision_attributes_for_launch_resource,
)

from middleware.exceptions import (
    AdobeRollbackDbSaveError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    ValidationError,
)
from monitoring.structured_logging import log_error, log_info, log_warning

from db.query.autotag_config_queries import (
    close_read_session,
    find_config_by_implementation_id,
    persist_schema_details_fresh_session,
)

from core.platform.launch.manifest import filter_manifest_for_rollback, manifest_rollback_resource_ids
from core.heal.manifest import as_nested_buckets, get_publish_pre_snapshot
from core.heal.launch.core.history import (

    load_adobe_heal_history_entry,

    mark_adobe_manifest_rolled_back,

    materialize_adobe_heal_manifest_from_completion,

    append_adobe_heal_history,

    is_adobe_heal_rollback_eligible,

    ADOBE_HEAL_DEPLOY_STATUS_RUNNING,

    ADOBE_HEAL_DEPLOY_STATUS_FAILED,

)

from core.platform.launch.integrity import normalize_launch_publish_environment



logger = logging.getLogger(__name__)


def _exception_message(exc: BaseException) -> str:
    """Prefer HTTPException.detail; never return empty for UI/error aggregation."""
    detail = getattr(exc, "detail", None)
    if detail is not None:
        text = str(detail).strip()
        if text:
            return text
    text = str(exc).strip()
    if text:
        return text
    return type(exc).__name__ or repr(exc)


DELETE_PACE_SEC = 1.2
_ROLLBACK_OPERATION_LOCK = Lock()
_ROLLBACK_OPERATIONS: Dict[str, Dict[str, Any]] = {}


class AdobeRollbackCancelled(Exception):
    """Raised when an Adobe rollback stops at a safe checkpoint."""


def begin_adobe_rollback_operation(implementation_id: str) -> None:
    with _ROLLBACK_OPERATION_LOCK:
        _ROLLBACK_OPERATIONS[str(implementation_id)] = {
            "status": "running",
            "cancel_requested": False,
            "publish_started": False,
        }


def finish_adobe_rollback_operation(implementation_id: str, status: str) -> None:
    with _ROLLBACK_OPERATION_LOCK:
        operation = _ROLLBACK_OPERATIONS.setdefault(str(implementation_id), {})
        operation["status"] = str(status)


def request_adobe_rollback_cancellation(implementation_id: str) -> Dict[str, Any]:
    with _ROLLBACK_OPERATION_LOCK:
        operation = _ROLLBACK_OPERATIONS.get(str(implementation_id))
        if not operation:
            raise NotFoundError(
                "Adobe rollback is not running",
                client_message="This Adobe rollback is no longer running.",
            )
        if operation.get("publish_started"):
            raise ConflictError(
                "Adobe rollback publish already started",
                client_message=(
                    "The rollback library is already publishing and can no longer "
                    "be safely cancelled."
                ),
            )
        status = str(operation.get("status") or "")
        if status != "running":
            raise ConflictError(
                f"Adobe rollback is already {status}",
                client_message=f"This Adobe rollback is already {status}.",
            )
        operation["cancel_requested"] = True
    return {
        "implementation_id": str(implementation_id),
        "status": "cancel_requested",
        "message": "Rollback cancellation requested.",
    }


def _manifest_had_false_no_resources_rollback(manifest: Dict[str, Any]) -> bool:
    """True when a prior run marked rolled_back after skipping Launch publish."""
    if not isinstance(manifest, dict):
        return False
    previous = manifest.get("rollback")
    if not isinstance(previous, dict):
        runs = manifest.get("rollback_runs")
        if isinstance(runs, list) and runs:
            previous = runs[-1] if isinstance(runs[-1], dict) else {}
        else:
            previous = {}
    library_build = previous.get("library_build")
    if not isinstance(library_build, dict):
        return False
    return bool(
        library_build.get("skipped")
        and str(library_build.get("reason") or "").strip() == "no_resources"
    )


def _clear_false_no_resources_rollback_marks(manifest: Dict[str, Any]) -> bool:
    """Clear app-only rolled_back flags left by a skipped no_resources publish.

    Those runs reported SUCCESS without disabling Launch rules. Allow a real
    retry after the Global-rule filter / include_base fix.
    """
    if not _manifest_had_false_no_resources_rollback(manifest):
        return False
    cleared = False
    for field in ("created", "updated"):
        raw = manifest.get(field)
        items: List[Any]
        if isinstance(raw, dict):
            items = list(raw.get("rules") or []) + list(raw.get("data_elements") or [])
        elif isinstance(raw, list):
            items = raw
        else:
            items = []
        for item in items:
            if isinstance(item, dict) and item.get("rolled_back"):
                item["rolled_back"] = False
                item.pop("rolled_back_at", None)
                cleared = True
    if manifest.get("rolled_back"):
        manifest["rolled_back"] = False
        manifest["rolled_back_at"] = None
        cleared = True
    return cleared


def _check_adobe_rollback_cancelled(implementation_id: str) -> None:
    with _ROLLBACK_OPERATION_LOCK:
        operation = _ROLLBACK_OPERATIONS.get(str(implementation_id))
        if not operation or not operation.get("cancel_requested"):
            return
        operation["status"] = "cancelled"
    raise AdobeRollbackCancelled(
        f"Adobe rollback {implementation_id} was cancelled."
    )


def _mark_adobe_rollback_publish_started(implementation_id: str) -> None:
    with _ROLLBACK_OPERATION_LOCK:
        operation = _ROLLBACK_OPERATIONS.get(str(implementation_id))
        if operation is not None:
            operation["publish_started"] = True



# Backward-compatible re-export for existing imports.

__all__ = [

    "AdobeRollbackDbSaveError",
    "AdobeRollbackCancelled",
    "begin_adobe_rollback_operation",

    "execute_adobe_rollback",
    "finish_adobe_rollback_operation",

    "find_adobe_config_by_implementation_id",
    "request_adobe_rollback_cancellation",

]





def find_adobe_config_by_implementation_id(

    db: Session,

    implementation_id: str,

    project_id: Optional[int] = None,

):

    return find_config_by_implementation_id(db, implementation_id, project_id=project_id)





def _credentials_from_schema(schema: Dict[str, Any]) -> AdobeCredentials:

    return resolve_adobe_credentials_from_storage(schema)





def _not_found_message(implementation_id: str) -> str:

    return (

        f"Implementation '{implementation_id}' was not found. "

        "Refresh the audit page to reload heal history from the server, "

        "then roll back using a completed Auto Heal deploy."

    )





async def _restore_updated_entities(
    access_token: str,
    credentials: AdobeCredentials,
    updated: Dict[str, List[Dict[str, Any]]],
    *,
    property_id: str = "",
) -> Tuple[Dict[str, List[Dict[str, str]]], List[str]]:
    """Restore ``updated`` entities to ``prior_state`` before deleting ``created`` (§13.1.6)."""
    restored: Dict[str, List[Dict[str, str]]] = {"rules": [], "data_elements": []}
    errors: List[str] = []

    for resource_type in ("rules", "data_elements"):
        for item in updated.get(resource_type) or []:
            if not isinstance(item, dict):
                continue
            resource_id = str(item.get("id") or "").strip()
            resource_name = str(item.get("name") or "").strip()
            prior_state = item.get("prior_state")
            if not resource_id:
                continue
            if not isinstance(prior_state, dict) or not prior_state:
                errors.append(
                    f"{resource_type[:-1]} {resource_name or resource_id}: missing prior_state"
                )
                continue
            attributes = prior_state.get("attributes")
            if not isinstance(attributes, dict) or not attributes:
                # Accept a bare attributes dict stored as prior_state itself.
                attributes = {
                    key: value
                    for key, value in prior_state.items()
                    if key not in {"components", "id", "type", "relationships"}
                }
            if not attributes:
                errors.append(
                    f"{resource_type[:-1]} {resource_name or resource_id}: empty prior_state attributes"
                )
                continue
            try:
                components = prior_state.get("components")
                has_raw_component_chain = (
                    resource_type == "rules"
                    and isinstance(components, list)
                    and bool(components)
                    and all(
                        isinstance(component, dict)
                        and isinstance(component.get("attributes"), dict)
                        for component in components
                    )
                )
                if (
                    resource_type == "rules"
                    and isinstance(components, list)
                    and components
                    and not has_raw_component_chain
                ):
                    errors.append(
                        f"rule {resource_name or resource_id}: prior component chain "
                        "cannot be safely recreated"
                    )
                    continue
                if has_raw_component_chain:
                    from core.heal.aep.tier2_correction import (
                        restore_aep_firing_rule_from_prior_state,
                    )

                    component_result = await restore_aep_firing_rule_from_prior_state(
                        autotag_service,
                        access_token,
                        credentials,
                        property_id,
                        resource_id,
                        prior_state,
                    )
                    if not component_result.get("verified"):
                        raise RuntimeError("restored rule component chain did not verify")
                else:
                    patch_attributes = revision_attributes_for_launch_resource(
                        resource_type, attributes
                    )
                    if not patch_attributes:
                        errors.append(
                            f"{resource_type[:-1]} {resource_name or resource_id}: "
                            "prior_state has no writable attributes to restore"
                        )
                        continue
                    await autotag_service._patch_launch_resource_attributes(
                        access_token,
                        credentials,
                        resource_type,
                        resource_id,
                        patch_attributes,
                        resource_name=resource_name,
                    )
                restored[resource_type].append({"id": resource_id, "name": resource_name})
            except Exception as exc:  # noqa: BLE001
                message = _exception_message(exc)
                log_warning(
                    logger,
                    "Adobe Launch restore of updated entity failed",
                    resource_type=resource_type,
                    resource_id=resource_id,
                    resource_name=resource_name,
                    error=message,
                    exc_info=True,
                )
                errors.append(
                    f"{resource_type[:-1]} {resource_name or resource_id}: restore failed ({message})"
                )
            time.sleep(DELETE_PACE_SEC)

    return restored, errors


async def _delete_manifest_entities(

    access_token: str,

    credentials: AdobeCredentials,

    created: Dict[str, List[Dict[str, str]]],

) -> Tuple[Dict[str, List[Dict[str, str]]], List[str]]:

    deleted: Dict[str, List[Dict[str, str]]] = {"rules": [], "data_elements": []}

    errors: List[str] = []



    for rule in created.get("rules") or []:

        rule_id = str(rule.get("id") or "").strip()

        rule_name = str(rule.get("name") or "").strip()

        if not rule_id:

            continue

        ok = await autotag_service.delete_launch_resource(

            access_token, credentials, "rules", rule_id

        )

        if ok:

            deleted["rules"].append({"id": rule_id, "name": rule_name})

        else:

            errors.append(f"rule {rule_name or rule_id}: delete failed")

        time.sleep(DELETE_PACE_SEC)



    for element in created.get("data_elements") or []:

        element_id = str(element.get("id") or "").strip()

        element_name = str(element.get("name") or "").strip()

        if not element_id:

            continue

        ok = await autotag_service.delete_launch_resource(

            access_token, credentials, "data_elements", element_id

        )

        if ok:

            deleted["data_elements"].append({"id": element_id, "name": element_name})

        else:

            errors.append(f"data element {element_name or element_id}: delete failed")

        time.sleep(DELETE_PACE_SEC)



    return deleted, errors


async def _disable_manifest_rules(
    access_token: str,
    credentials: AdobeCredentials,
    rules: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, str]], List[str]]:
    """Save disabled revisions for healed rules without deleting Launch resources."""
    disabled: List[Dict[str, str]] = []
    errors: List[str] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_id = str(rule.get("id") or "").strip()
        rule_name = str(rule.get("name") or "").strip()
        if not rule_id:
            continue
        try:
            revision_id = await autotag_service.disable_launch_resource_for_rollback(
                access_token,
                credentials,
                "rules",
                rule_id,
            )
            disabled.append(
                {
                    "id": rule_id,
                    "name": rule_name,
                    "revision_id": str(revision_id or rule_id),
                }
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"rule {rule_name or rule_id}: disable failed ({exc})")
        time.sleep(DELETE_PACE_SEC)
    return disabled, errors





def _validate_rollback_preconditions(

    config,

    *,

    implementation_id: str,

    config_id: int,

    project_id: int,

) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:

    if not config:

        raise NotFoundError(

            _not_found_message(implementation_id),

            client_message=_not_found_message(implementation_id),

        )

    if config.id != config_id:

        raise ValidationError(

            "Config ID does not match implementation",

            client_message="Config ID does not match implementation",

        )

    if config.project_id != project_id:

        raise ValidationError(

            "Config ID and Project ID mismatch",

            client_message="Project ID does not match configuration",

        )



    manifest, history_item = load_adobe_heal_history_entry(config, implementation_id)

    if manifest:

        deploy_status = str(manifest.get("deploy_status") or "").strip().lower()

        if deploy_status == ADOBE_HEAL_DEPLOY_STATUS_RUNNING:

            raise ConflictError(

                f"Implementation '{implementation_id}' deploy still running",

                client_message=(

                    f"Implementation '{implementation_id}' is still deploying. "

                    "Wait for Auto Heal to finish, then try Roll Back again."

                ),

            )

        if deploy_status == ADOBE_HEAL_DEPLOY_STATUS_FAILED:

            raise ValidationError(

                f"Implementation '{implementation_id}' deploy failed",

                client_message=(

                    f"Implementation '{implementation_id}' failed during deploy "

                    "and has nothing to roll back. Run Auto Heal again, then roll back the new deploy."

                ),

            )



    if not manifest:

        manifest = materialize_adobe_heal_manifest_from_completion(config, implementation_id)

        if manifest:

            append_adobe_heal_history(

                config,

                implementation_id,

                manifest,

                actor_email=manifest.get("healed_by_email"),

                actor_user_id=manifest.get("healed_by_user_id"),

            )

            try:

                persist_schema_details_fresh_session(

                    int(config.id),

                    auto_tag_schema_details=config.auto_tag_schema_details,

                )

            except Exception as exc:

                log_warning(

                    logger,

                    "Adobe heal manifest materialized before rollback but schema save failed",

                    implementation_id=implementation_id,

                    config_id=config.id,

                    error=str(exc),

                    exc_info=True,

                )

            _, history_item = load_adobe_heal_history_entry(config, implementation_id)



    if not manifest:

        raise NotFoundError(

            _not_found_message(implementation_id),

            client_message=_not_found_message(implementation_id),

        )

    if not is_adobe_heal_rollback_eligible(

        manifest,

        history_item=history_item if isinstance(history_item, dict) else None,

    ):

        raise ConflictError(

            f"Implementation '{implementation_id}' not rollback eligible",

            client_message=(

                f"Implementation '{implementation_id}' is not ready for rollback. "

                "Wait for Auto Heal to finish, refresh the audit page, then try again."

            ),

        )

    if manifest.get("rolled_back"):
        if _clear_false_no_resources_rollback_marks(manifest):
            log_warning(
                logger,
                "Cleared false Adobe rollback marks from prior no_resources skip; retrying",
                implementation_id=implementation_id,
                config_id=config_id,
            )
            try:
                # Persist cleared flags onto the history entry so UI/eligibility stay consistent.
                history = None
                try:
                    schema = json.loads(config.auto_tag_schema_details or "{}")
                except json.JSONDecodeError:
                    schema = {}
                history = schema.get("adobe_heal_history")
                if isinstance(history, list):
                    for item in history:
                        if str((item or {}).get("implementation_id") or "") != str(
                            implementation_id
                        ):
                            continue
                        item["heal_manifest"] = manifest
                        break
                    schema["adobe_heal_history"] = history
                    config.auto_tag_schema_details = json.dumps(schema)
                    persist_schema_details_fresh_session(
                        int(config.id),
                        auto_tag_schema_details=config.auto_tag_schema_details,
                    )
            except Exception as exc:  # noqa: BLE001
                log_warning(
                    logger,
                    "Failed to persist cleared false Adobe rollback marks",
                    implementation_id=implementation_id,
                    error=str(exc),
                    exc_info=True,
                )
        else:
            raise ValidationError(
                f"Implementation '{implementation_id}' already rolled back",
                client_message="This implementation was already rolled back",
            )

    return manifest, history_item if isinstance(history_item, dict) else None




def validate_adobe_rollback_request(

    db: Session,

    *,

    implementation_id: str,

    config_id: int,

    project_id: int,

    scenario_ids: Optional[List[str]] = None,

) -> None:

    """Pre-flight the rollback preconditions without touching Adobe.

    Used by the approval gate to validate BEFORE consuming a one-shot approval
    (not-found / mismatched / still-running / ineligible / already-rolled-back
    must not burn it). ``execute_adobe_rollback`` re-runs the same checks
    itself, so callers lose nothing by validating twice.
    """

    config = find_config_by_implementation_id(db, implementation_id, project_id=project_id)

    manifest, _history_item = _validate_rollback_preconditions(
        config,
        implementation_id=implementation_id,
        config_id=config_id,
        project_id=project_id,
    )
    requested_scenarios = [
        str(value).strip()
        for value in (scenario_ids or [])
        if str(value).strip()
    ]
    if requested_scenarios:
        scoped = filter_manifest_for_rollback(
            manifest,
            scenario_ids=requested_scenarios,
            include_base=False,
        )
        created = as_nested_buckets(scoped, field="created", platform="launch")
        updated = as_nested_buckets(scoped, field="updated", platform="launch")
        matching = [
            item
            for bucket in (created, updated)
            for item in (bucket.get("rules") or [])
            if isinstance(item, dict) and not item.get("rolled_back")
        ]
        if not matching:
            raise ValidationError(
                "Selected Adobe Launch event has no attributable active heal rule",
                client_message=(
                    "The selected healed event cannot be rolled back independently. "
                    "It may already be rolled back or was created before event-level rollback tracking. "
                    "Select the full deployment rollback instead."
                ),
            )





async def execute_adobe_rollback(

    db: Session,

    *,

    implementation_id: str,

    config_id: int,

    project_id: int,

    scenario_ids: Optional[List[str]] = None,

    include_base: bool = False,

    full_rollback: Optional[bool] = None,

    rolled_back_by_email: Optional[str] = None,

    rolled_back_by_user_id: Optional[int] = None,

    credentials_override: Optional[AdobeCredentials] = None,

) -> Dict[str, Any]:

    config = find_config_by_implementation_id(

        db,

        implementation_id,

        project_id=project_id,

    )

    manifest, _history_item = _validate_rollback_preconditions(

        config,

        implementation_id=implementation_id,

        config_id=config_id,

        project_id=project_id,

    )



    heal_context = manifest.get("heal_context") or {}
    requested_scenarios = sorted(
        {
            str(value).strip()
            for value in (scenario_ids or [])
            if str(value).strip()
        }
    )
    partial_requested = bool(requested_scenarios)

    # ``full_rollback=False`` (proof auto-rollback): never expand empty scenario
    # lists into a full-property undo. ``full_rollback=None`` keeps legacy manual
    # inference so operator full undo without scenario_ids still works.
    if full_rollback is True:
        include_base = True
    elif full_rollback is False:
        if not partial_requested and not include_base:
            return {
                "success": False,
                "skipped": True,
                "reason": "empty_rollback_scope",
                "implementation_id": implementation_id,
                "scenario_ids": requested_scenarios,
                "disabled": {"rules": [], "data_elements": []},
                "deleted": {"rules": [], "data_elements": []},
                "restored": {"rules": [], "data_elements": []},
                "errors": [],
            }
    else:
        if include_base is False and heal_context.get("deploy_all_goals"):
            include_base = True
        # Full implementation rollback must undo Global page-load heal rules
        # (``01|Global|Page Load|...``). Leaving include_base=False filters them out,
        # publish skips with no_resources, and Launch keeps the heal library Current.
        if include_base is False and not partial_requested:
            include_base = True

    scoped = filter_manifest_for_rollback(
        manifest,
        scenario_ids=requested_scenarios,
        include_base=include_base,
    )

    created = as_nested_buckets(scoped, field="created", platform="launch")
    updated = as_nested_buckets(scoped, field="updated", platform="launch")
    for bucket in (created, updated):
        bucket["rules"] = [
            item
            for item in (bucket.get("rules") or [])
            if isinstance(item, dict) and not item.get("rolled_back")
        ]
        bucket["data_elements"] = [
            item
            for item in (bucket.get("data_elements") or [])
            if isinstance(item, dict) and not item.get("rolled_back")
        ]
    # Older heals co-published existing page-beacon rules as ``updated`` without
    # prior_state. Those cannot be restored and must not abort rollback.
    for resource_type in ("rules", "data_elements"):
        kept: List[Dict[str, Any]] = []
        for item in updated.get(resource_type) or []:
            if isinstance(item.get("prior_state"), dict) and item.get("prior_state"):
                kept.append(item)
                continue
            log_warning(
                logger,
                "Skipping Adobe rollback restore for entity without prior_state",
                implementation_id=implementation_id,
                resource_type=resource_type,
                resource_id=str(item.get("id") or ""),
                resource_name=str(item.get("name") or ""),
            )
        updated[resource_type] = kept

    selected_rules = list(created.get("rules") or []) + list(updated.get("rules") or [])
    if partial_requested and not selected_rules:
        raise ValidationError(
            "Selected Adobe Launch event has no attributable active heal rule",
            client_message=(
                "The selected healed event cannot be rolled back independently. "
                "It may already be rolled back or was created before event-level rollback tracking. "
                "Select the full deployment rollback instead."
            ),
        )
    if not partial_requested and not selected_rules:
        unscoped_active = [
            item
            for field in ("created", "updated")
            for item in (
                as_nested_buckets(manifest, field=field, platform="launch").get("rules")
                or []
            )
            if isinstance(item, dict)
            and str(item.get("id") or "").strip()
            and not item.get("rolled_back")
        ]
        if unscoped_active:
            raise ValidationError(
                "Adobe Launch rollback found no resources to publish, but the heal "
                "still has active rules",
                client_message=(
                    "Rollback could not select any Launch rules to disable or restore. "
                    "The heal still has active rules in Adobe Launch (often Global "
                    "page-load). Retry the full deployment rollback."
                ),
            )



    try:

        schema = json.loads(config.auto_tag_schema_details or "{}")

    except json.JSONDecodeError:

        schema = {}



    property_id = str(

        manifest.get("property_id")

        or schema.get("property_id")

        or schema.get("selected_existing_property")

        or ""

    ).strip()

    if not property_id:

        raise ValidationError(

            "Adobe Launch property id missing from heal manifest",

            client_message="Adobe Launch property id is missing from heal manifest",

        )



    # Approval-gate runs supply the admin's per-login session credentials;
    # stored-schema credentials remain the fallback for legacy callers.
    credentials = credentials_override or _credentials_from_schema(schema)

    if not credentials.client_secret or not credentials.api_key or not credentials.ims_org:

        raise ValidationError(

            "Adobe credentials incomplete",

            client_message="Adobe credentials are incomplete",

        )



    db_config_id = int(config.id)

    schema_snapshot = json.dumps(schema)



    close_read_session(db, context="Adobe rollback")

    rollback_run_logger = None
    try:
        from core.heal.run_logger import HealRunLogger

        rollback_run_logger = HealRunLogger(
            "rollback",
            platform="launch",
            property_id=property_id,
            correlation_id=implementation_id,
            environment=normalize_launch_publish_environment(
                (heal_context or {}).get("publish_environment")
            ),
            environment_id=str((heal_context or {}).get("publish_environment_id") or "").strip(),
            config_id=db_config_id,
            implementation_id=implementation_id,
        )
        rollback_run_logger.log_manifest(manifest, label="manifest to roll back")
    except Exception as heal_log_exc:  # noqa: BLE001
        log_warning(
            logger,
            "Adobe heal rollback run logger unavailable",
            error=str(heal_log_exc),
        )
        rollback_run_logger = None

    _check_adobe_rollback_cancelled(implementation_id)
    access_token = await autotag_service.authenticate(credentials)
    _check_adobe_rollback_cancelled(implementation_id)

    # Heal rules (created or reused/updated) are disabled + published — never
    # restored through co-publish revise, which force-sets enabled=True and leaves
    # the rollback library Enabled (live 2026-07-23). Only restore data elements.
    rules_to_disable = [
        item
        for item in list(created.get("rules") or []) + list(updated.get("rules") or [])
        if isinstance(item, dict) and str(item.get("id") or "").strip()
    ]
    data_elements_to_restore = {
        "rules": [],
        "data_elements": list(updated.get("data_elements") or []),
    }
    restored, restore_errors = await _restore_updated_entities(
        access_token,
        credentials,
        data_elements_to_restore,
        property_id=property_id,
    )
    _check_adobe_rollback_cancelled(implementation_id)

    rollback_resource_ids = manifest_rollback_resource_ids(
        {"rules": rules_to_disable, "data_elements": []}
    )
    # Data elements remain available for later re-enable/reuse.
    rollback_resource_ids["data_elements"] = []
    restored_resource_ids = {
        "rules": [],
        "data_elements": [
            str(item.get("id") or "").strip()
            for item in (restored.get("data_elements") or [])
            if str(item.get("id") or "").strip()
        ],
    }

    pre_snapshot = get_publish_pre_snapshot(manifest)
    pre_library_id = str(pre_snapshot.get("library_id") or "").strip()
    pre_library_revision = str(pre_snapshot.get("library_revision") or "").strip()
    # Prefer snapshot environment when heal_context omitted (forensics from publish step).
    publish_environment = normalize_launch_publish_environment(
        heal_context.get("publish_environment")
        or pre_snapshot.get("environment")
    )

    library_build: Dict[str, Any] = {}
    library_publish_error: Optional[str] = None
    pre_snapshot_restored = False
    disabled: List[Dict[str, str]] = []
    disable_errors: List[str] = []

    try:
        environments = await autotag_service.list_property_environments(
            access_token, credentials, property_id
        )
        _check_adobe_rollback_cancelled(implementation_id)

        # A pre-heal snapshot is safe only for a full rollback. Partial rollback
        # must surgically publish selected disabled revisions so other heals stay live.
        if pre_library_id and not partial_requested:
            try:
                _check_adobe_rollback_cancelled(implementation_id)
                _mark_adobe_rollback_publish_started(implementation_id)
                library_build = await autotag_service.republish_launch_pre_snapshot(
                    access_token,
                    credentials,
                    environments,
                    library_id=pre_library_id,
                    target_environment=publish_environment,
                    library_revision=pre_library_revision,
                )
                pre_snapshot_restored = bool(
                    library_build.get("pre_snapshot_restored")
                    or library_build.get("library_id")
                )
                if pre_snapshot_restored:
                    disabled, disable_errors = await _disable_manifest_rules(
                        access_token,
                        credentials,
                        rules_to_disable,
                    )
                    if disable_errors:
                        raise RuntimeError("; ".join(disable_errors[:8]))
            except Exception as snap_exc:  # noqa: BLE001 — fall back to surgical Option A
                log_warning(
                    logger,
                    "Adobe pre_snapshot library restore failed; falling back to surgical rollback",
                    implementation_id=implementation_id,
                    config_id=db_config_id,
                    pre_library_id=pre_library_id,
                    error=str(snap_exc),
                    exc_info=True,
                )
                library_publish_error = str(snap_exc)

        if not pre_snapshot_restored:
            _check_adobe_rollback_cancelled(implementation_id)
            _mark_adobe_rollback_publish_started(implementation_id)
            library_name = (
                f"Auto Heal Rollback {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
            )
            library_build = await autotag_service.publish_launch_rollback(
                access_token,
                credentials,
                property_id,
                environments,
                library_name,
                rollback_resource_ids,
                restored_resource_ids=restored_resource_ids,
                target_environment=publish_environment,
            )
            if library_build.get("library_id"):
                disabled = [
                    {
                        "id": str(item.get("id") or ""),
                        "name": str(item.get("name") or ""),
                    }
                    for item in rules_to_disable
                ]
            # Clear Option B failure only when surgical publish actually ran (or
            # when there was never a prior library to restore and nothing remained).
            if library_build.get("library_id"):
                library_publish_error = None
            elif library_build.get("skipped"):
                skip_reason = str(library_build.get("reason") or "").strip()
                has_rollback_targets = bool(
                    rollback_resource_ids.get("rules")
                    or restored_resource_ids.get("rules")
                    or restored_resource_ids.get("data_elements")
                )
                if skip_reason == "no_resources" and has_rollback_targets:
                    library_publish_error = (
                        "Rollback library publish skipped (no_resources) while "
                        "heal rules were still selected for disable/restore"
                    )
                elif skip_reason == "no_resources" and not pre_library_id:
                    # Truly empty heal (already rolled back / no created rules).
                    library_publish_error = None
                elif not pre_library_id:
                    library_publish_error = None
                else:
                    library_publish_error = (
                        library_publish_error
                        or f"Rollback library publish skipped ({skip_reason or 'unknown'})"
                    )
    except Exception as exc:
        library_publish_error = str(exc)
        log_warning(
            logger,
            "Adobe rollback library publish failed",
            implementation_id=implementation_id,
            config_id=db_config_id,
            error=library_publish_error,
            exc_info=True,
        )

    errors = list(restore_errors) + list(disable_errors)
    if library_publish_error:
        raise ExternalServiceError(
            f"Rollback library publish failed: {library_publish_error}"
            + (f"; {'; '.join(errors[:8])}" if errors else ""),
            client_message=(
                f"Rollback library publish failed: {library_publish_error}"
                + (f"; {'; '.join(errors[:8])}" if errors else "")
            ),
        )

    if errors:
        raise ExternalServiceError(
            "; ".join(errors[:8]),
            client_message="; ".join(errors[:8]),
        )

    all_manifest_buckets = {
        field: as_nested_buckets(manifest, field=field, platform="launch")
        for field in ("created", "updated")
    }
    all_manifest_rules = [
        item
        for bucket in all_manifest_buckets.values()
        for item in (bucket.get("rules") or [])
        if isinstance(item, dict)
    ]
    selected_rule_ids = {
        str(item.get("id") or "").strip()
        for item in selected_rules
        if str(item.get("id") or "").strip()
    }
    remaining_active_rule_ids = {
        str(item.get("id") or "").strip()
        for item in all_manifest_rules
        if str(item.get("id") or "").strip()
        and not item.get("rolled_back")
        and str(item.get("id") or "").strip() not in selected_rule_ids
    }
    if not partial_requested:
        remaining_active_rule_ids = set()
    partial = bool(remaining_active_rule_ids)
    retained = {
        "rules": [
            {"id": str(item.get("id") or ""), "name": str(item.get("name") or "")}
            for item in all_manifest_rules
        ],
        "data_elements": [
            {"id": str(item.get("id") or ""), "name": str(item.get("name") or "")}
            for bucket in all_manifest_buckets.values()
            for item in (bucket.get("data_elements") or [])
            if isinstance(item, dict)
        ],
    }
    rollback_result = {
        "deleted": {"rules": [], "data_elements": []},
        "disabled": {"rules": disabled, "data_elements": []},
        "retained": retained,
        "restored": restored,
        "errors": errors,
        "library_build": library_build,
        "library_publish_error": library_publish_error,
        "property_id": property_id,
        "pre_snapshot_restored": pre_snapshot_restored,
        "partial": partial,
        "scenario_ids": requested_scenarios,
        "remaining_active_rules": len(remaining_active_rule_ids),
    }

    class _ConfigProxy:
        def __init__(self, schema_str: str):
            self.auto_tag_schema_details = schema_str

    config_proxy = _ConfigProxy(schema_snapshot)

    mark_adobe_manifest_rolled_back(
        config_proxy,
        implementation_id,
        rollback_result=rollback_result,
        scenario_ids=requested_scenarios,
        rolled_back_by_email=rolled_back_by_email,
        rolled_back_by_user_id=rolled_back_by_user_id,
    )

    updated_schema = config_proxy.auto_tag_schema_details

    adobe_result = {
        "implementation_id": implementation_id,
        "status": "completed",
        "adobe_rollback_status": "completed",
        "deleted": {"rules": [], "data_elements": []},
        "disabled": {"rules": disabled, "data_elements": []},
        "retained": retained,
        "restored": restored,
        "errors": errors,
        "library_build": library_build,
        "pre_snapshot_restored": pre_snapshot_restored,
        "partial": partial,
        "scenario_ids": requested_scenarios,
        "remaining_active_rules": len(remaining_active_rule_ids),
    }



    try:

        persist_schema_details_fresh_session(

            db_config_id,

            auto_tag_schema_details=updated_schema,

        )

    except Exception as exc:

        log_error(

            logger,

            "Adobe rollback DB save failed after successful Launch changes",

            implementation_id=implementation_id,

            config_id=db_config_id,

            error=str(exc),

        )

        raise AdobeRollbackDbSaveError(

            "Adobe Launch rollback completed, but saving status to the app failed.",

            adobe_result,

        ) from exc



    log_info(

        logger,

        "Adobe Launch rollback completed successfully",

        implementation_id=implementation_id,

        config_id=db_config_id,

        project_id=project_id,

    )

    if rollback_run_logger is not None:
        try:
            if library_publish_error:
                rollback_run_logger.log_error(f"library publish failed: {library_publish_error}")
            rollback_run_logger.finish(adobe_result, success=not bool(library_publish_error))
        except Exception:
            pass

    return {

        **adobe_result,

        "message": "Adobe Launch rollback completed successfully",

    }

