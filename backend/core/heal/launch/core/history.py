"""Persist Adobe Launch Auto-Heal deploy history on the autotag config schema."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.platform.launch.manifest import compact_adobe_manifest_for_storage
from core.heal.manifest import finalize_manifest_for_storage

logger = logging.getLogger(__name__)

HEAL_HISTORY_SCHEMA_KEYS = ("adobe_heal_history", "gtm_heal_history")

ADOBE_HEAL_DEPLOY_STATUS_RUNNING = "running"
ADOBE_HEAL_DEPLOY_STATUS_COMPLETED = "completed"
ADOBE_HEAL_DEPLOY_STATUS_FAILED = "failed"


def preserve_heal_histories_in_schema_update(
    existing_schema: Dict[str, Any],
    incoming_schema: Dict[str, Any],
) -> Dict[str, Any]:
    """Keep persisted heal histories when autotag schema is saved from the UI."""
    merged = dict(incoming_schema or {})
    for key in HEAL_HISTORY_SCHEMA_KEYS:
        existing_history = (existing_schema or {}).get(key)
        if isinstance(existing_history, list) and existing_history:
            merged[key] = existing_history
    return merged


def build_heal_manifest_from_completion(
    *,
    heal_context: Dict[str, Any],
    completion_details: Dict[str, Any],
    deploy_manifest: Optional[Dict[str, Any]] = None,
    property_id: Optional[str] = None,
    healed_by_email: Optional[str] = None,
    healed_by_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Build the rollback manifest from a completed heal deploy."""
    completion = completion_details or {}
    manifest_source = deploy_manifest if isinstance(deploy_manifest, dict) else {}
    if not manifest_source:
        raw_manifest = completion.get("deploy_manifest")
        manifest_source = raw_manifest if isinstance(raw_manifest, dict) else {}

    resolved_property_id = (
        str(manifest_source.get("property_id") or completion.get("property_id") or property_id or "")
        .strip()
        or None
    )

    heal_manifest: Dict[str, Any] = {
        "heal_context": heal_context,
        "heal_plan": completion.get("heal_plan") or {},
        "library_build": completion.get("library_build") or {},
        "property_id": resolved_property_id,
        "healed_by_email": healed_by_email,
        "healed_by_user_id": healed_by_user_id,
        "deploy_status": ADOBE_HEAL_DEPLOY_STATUS_COMPLETED,
        "rolled_back": False,
        "created": manifest_source.get("created") or {"rules": [], "data_elements": []},
        "updated": manifest_source.get("updated") or {"rules": [], "data_elements": []},
        "required": manifest_source.get("required") or {"rules": [], "data_elements": []},
        "contract_provenance": manifest_source.get("contract_provenance") or {},
    }
    if resolved_property_id:
        heal_manifest["property_id"] = resolved_property_id
    return finalize_manifest_for_storage(
        heal_manifest,
        platform="launch",
        actor_user_id=healed_by_user_id,
        status="published_unverified",
    )


def register_adobe_heal_deploy_started(
    config: Any,
    implementation_id: str,
    heal_context: Dict[str, Any],
    *,
    actor_email: Optional[str] = None,
    actor_user_id: Optional[int] = None,
) -> None:
    """Persist an in-flight heal deploy so rollback lookup survives implementation_id churn."""
    started_at = datetime.now(timezone.utc).isoformat()
    heal_manifest = {
        "heal_context": heal_context,
        "heal_plan": {},
        "deploy_status": ADOBE_HEAL_DEPLOY_STATUS_RUNNING,
        "started_at": started_at,
        "rolled_back": False,
        "created": {"rules": [], "data_elements": []},
        "updated": {"rules": [], "data_elements": []},
        "required": {"rules": [], "data_elements": []},
        "healed_by_email": actor_email,
        "healed_by_user_id": actor_user_id,
    }
    append_adobe_heal_history(
        config,
        implementation_id,
        heal_manifest,
        actor_email=actor_email,
        actor_user_id=actor_user_id,
        completed=False,
        started_at=started_at,
    )


def mark_adobe_heal_deploy_failed(
    config: Any,
    implementation_id: str,
    error_message: str,
) -> None:
    """Mark a heal deploy as failed in persisted history."""
    manifest = load_adobe_manifest_from_config(config, implementation_id)
    if not manifest:
        return
    manifest["deploy_status"] = ADOBE_HEAL_DEPLOY_STATUS_FAILED
    manifest["deploy_error"] = str(error_message or "").strip()
    append_adobe_heal_history(
        config,
        implementation_id,
        manifest,
        actor_email=manifest.get("healed_by_email"),
        actor_user_id=manifest.get("healed_by_user_id"),
        completed=False,
        started_at=manifest.get("started_at"),
    )
    _dual_write_adobe_history(
        config,
        action="heal_failed",
        status="failed",
        implementation_id=implementation_id,
        actor_email=manifest.get("healed_by_email"),
        actor_user_id=manifest.get("healed_by_user_id"),
        execution_details={
            "error": str(error_message or "").strip(),
            "deploy_status": ADOBE_HEAL_DEPLOY_STATUS_FAILED,
        },
    )


def is_adobe_heal_rollback_eligible(
    manifest: Dict[str, Any],
    *,
    history_item: Optional[Dict[str, Any]] = None,
) -> bool:
    """True when the persisted heal deploy is complete and safe to roll back."""
    deploy_status = str(manifest.get("deploy_status") or "").strip().lower()
    if deploy_status == ADOBE_HEAL_DEPLOY_STATUS_COMPLETED:
        return True
    if deploy_status in (
        ADOBE_HEAL_DEPLOY_STATUS_RUNNING,
        ADOBE_HEAL_DEPLOY_STATUS_FAILED,
    ):
        return False
    completed_at = (history_item or {}).get("completed_at")
    return bool(str(completed_at or "").strip())


def append_adobe_heal_history(
    config: Any,
    implementation_id: str,
    heal_manifest: Dict[str, Any],
    *,
    actor_email: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    completed: bool = True,
    started_at: Optional[str] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    history = [
        item
        for item in history
        if str((item or {}).get("implementation_id") or "") != str(implementation_id)
    ]

    heal_context = heal_manifest.get("heal_context") or {}
    deploy_status = str(heal_manifest.get("deploy_status") or "").strip().lower()
    is_completed = completed and deploy_status != ADOBE_HEAL_DEPLOY_STATUS_RUNNING
    storage_manifest = finalize_manifest_for_storage(
        heal_manifest,
        platform="launch",
        heal_id=heal_manifest.get("heal_id") or implementation_id,
        actor_user_id=actor_user_id or heal_manifest.get("healed_by_user_id"),
        status=(
            "failed"
            if deploy_status == ADOBE_HEAL_DEPLOY_STATUS_FAILED
            else (
                str(heal_manifest.get("status") or "").strip()
                or ("published_unverified" if is_completed else "pending")
            )
        ),
    )
    history.append(
        {
            "implementation_id": str(implementation_id),
            "config_id": config.id,
            "started_at": started_at or storage_manifest.get("started_at"),
            "completed_at": datetime.now(timezone.utc).isoformat() if is_completed else None,
            "actor_email": actor_email or storage_manifest.get("healed_by_email"),
            "actor_user_id": actor_user_id or storage_manifest.get("healed_by_user_id"),
            "row_keys": list(heal_context.get("row_keys") or []),
            "scenario_ids": list(heal_context.get("scenario_ids") or []),
            "heal_manifest": compact_adobe_manifest_for_storage(storage_manifest),
        }
    )
    schema["adobe_heal_history"] = history[-30:]
    config.auto_tag_schema_details = json.dumps(schema)
    _dual_write_adobe_history(
        config,
        action="heal" if is_completed else "heal_started",
        status="completed" if is_completed else "running",
        implementation_id=implementation_id,
        actor_email=actor_email or storage_manifest.get("healed_by_email"),
        actor_user_id=actor_user_id or storage_manifest.get("healed_by_user_id"),
        row_keys=list(heal_context.get("row_keys") or []),
        scenario_ids=list(heal_context.get("scenario_ids") or []),
        execution_details={
            "deploy_status": deploy_status or storage_manifest.get("deploy_status"),
            "rolled_back": storage_manifest.get("rolled_back"),
            "created": storage_manifest.get("created"),
            "updated": storage_manifest.get("updated"),
            "error": storage_manifest.get("deploy_error"),
        },
    )


def update_adobe_heal_verification(
    config: Any,
    implementation_id: str,
    verification: Dict[str, Any],
    *,
    manifest_status: Optional[str] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    updated = False
    for item in history:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if not isinstance(manifest, dict):
            manifest = {}
            item["heal_manifest"] = manifest
        manifest["verification"] = verification
        manifest["verified_at"] = verification.get("verified_at")
        if manifest_status:
            manifest["status"] = manifest_status
        updated = True
        break

    if updated:
        schema["adobe_heal_history"] = history[-30:]
        config.auto_tag_schema_details = json.dumps(schema)
        _dual_write_adobe_history(
            config,
            action="recheck",
            status=_verification_history_status(verification, manifest_status),
            implementation_id=implementation_id,
            execution_details={"verification": verification, "status": manifest_status},
        )


def load_adobe_manifest_from_config(
    config: Any,
    implementation_id: str,
) -> Optional[Dict[str, Any]]:
    manifest, _history_item = load_adobe_heal_history_entry(config, implementation_id)
    return manifest


def load_adobe_heal_history_entry(
    config: Any,
    implementation_id: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    for item in schema.get("adobe_heal_history") or []:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if isinstance(manifest, dict):
            return manifest, item if isinstance(item, dict) else None
    return None, None


def materialize_adobe_heal_manifest_from_completion(
    config: Any,
    implementation_id: str,
) -> Optional[Dict[str, Any]]:
    """
    Rebuild a missing heal manifest from completion_details for the same implementation.

    Used only when history was not persisted after a successful heal deploy.
    """
    raw_completion = getattr(config, "completion_details", None)
    if isinstance(raw_completion, str):
        try:
            completion = json.loads(raw_completion)
        except json.JSONDecodeError:
            return None
    elif isinstance(raw_completion, dict):
        completion = raw_completion
    else:
        return None

    column_match = str(getattr(config, "implementation_id", "") or "") == str(implementation_id)
    completion_match = (
        str(completion.get("implementation_id") or "").strip() == str(implementation_id)
    )
    if not column_match and not completion_match:
        return None

    heal_context = completion.get("heal_context")
    if not isinstance(heal_context, dict) or not heal_context:
        return None

    deploy_manifest = completion.get("deploy_manifest")
    if not isinstance(deploy_manifest, dict):
        deploy_manifest = {}

    return build_heal_manifest_from_completion(
        heal_context=heal_context,
        completion_details=completion,
        deploy_manifest=deploy_manifest,
        property_id=str(completion.get("property_id") or deploy_manifest.get("property_id") or "").strip()
        or None,
        healed_by_email=deploy_manifest.get("healed_by_email"),
        healed_by_user_id=deploy_manifest.get("healed_by_user_id"),
    )


def mark_adobe_manifest_rolled_back(
    config: Any,
    implementation_id: str,
    *,
    rollback_result: Dict[str, Any],
    scenario_ids: Optional[List[str]] = None,
    rolled_back_by_email: Optional[str] = None,
    rolled_back_by_user_id: Optional[int] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    fully_rolled_back = False
    for item in history:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if not isinstance(manifest, dict):
            manifest = {}
            item["heal_manifest"] = manifest
        completed_at = datetime.now(timezone.utc).isoformat()
        scenario_filter = {
            str(value).strip()
            for value in (scenario_ids or [])
            if str(value).strip()
        }
        def _manifest_rules(field: str) -> list[Dict[str, Any]]:
            raw = manifest.get(field)
            if isinstance(raw, dict):
                return [
                    rule
                    for rule in (raw.get("rules") or [])
                    if isinstance(rule, dict)
                ]
            if isinstance(raw, list):
                return [
                    rule
                    for rule in raw
                    if isinstance(rule, dict)
                    and str(rule.get("type") or "").strip().lower()
                    in {"rule", "rules"}
                ]
            return []

        rule_buckets = {
            field: _manifest_rules(field)
            for field in ("created", "updated")
        }
        for rules in rule_buckets.values():
            for rule in rules:
                if not isinstance(rule, dict):
                    continue
                scenario_id = str(rule.get("scenario_id") or "").strip()
                if scenario_filter and scenario_id not in scenario_filter:
                    continue
                rule["rolled_back"] = True
                rule["rolled_back_at"] = completed_at

        all_rules = [
            rule
            for rules in rule_buckets.values()
            for rule in rules
            if isinstance(rule, dict)
        ]
        fully_rolled_back = not any(not rule.get("rolled_back") for rule in all_rules)
        manifest["rolled_back"] = fully_rolled_back
        manifest["rolled_back_at"] = completed_at if fully_rolled_back else None
        manifest["rollback"] = rollback_result
        rollback_runs = manifest.get("rollback_runs")
        if not isinstance(rollback_runs, list):
            rollback_runs = []
        rollback_runs.append(
            {
                **rollback_result,
                "completed_at": completed_at,
                "scenario_ids": sorted(scenario_filter),
            }
        )
        manifest["rollback_runs"] = rollback_runs[-30:]
        if rolled_back_by_email:
            manifest["rolled_back_by_email"] = rolled_back_by_email
        if rolled_back_by_user_id is not None:
            manifest["rolled_back_by_user_id"] = rolled_back_by_user_id
        break

    schema["adobe_heal_history"] = history[-30:]
    config.auto_tag_schema_details = json.dumps(schema)
    _dual_write_adobe_history(
        config,
        action="rollback",
        status="rolled_back" if fully_rolled_back else "partial",
        implementation_id=implementation_id,
        actor_email=rolled_back_by_email,
        actor_user_id=rolled_back_by_user_id,
        scenario_ids=list(scenario_ids or []),
        execution_details={
            "rolled_back": fully_rolled_back,
            "rollback": rollback_result,
        },
    )


def _verification_history_status(
    verification: Dict[str, Any],
    manifest_status: Optional[str],
) -> str:
    raw = str(manifest_status or (verification or {}).get("status") or "").strip().lower()
    if raw in {"failed", "error"}:
        return "failed"
    if raw in {"partial"}:
        return "partial"
    return "verified"


def _dual_write_adobe_history(
    config: Any,
    *,
    action: str,
    status: str,
    implementation_id: str,
    actor_email: Any = None,
    actor_user_id: Any = None,
    row_keys: Optional[list] = None,
    scenario_ids: Optional[list] = None,
    execution_details: Optional[dict] = None,
) -> None:
    try:
        from core.heal.project_history import record_from_config

        record_from_config(
            config,
            platform="adobe_launch",
            action=action,
            status=status,
            implementation_id=str(implementation_id or "").strip() or None,
            actor_email=str(actor_email).strip() if actor_email else None,
            actor_user_id=actor_user_id,
            row_keys=row_keys,
            scenario_ids=scenario_ids,
            execution_details=execution_details,
        )
    except Exception:
        logger.warning("Adobe heal history dual-write skipped", exc_info=True)
