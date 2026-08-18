"""Rollback GTM Auto Heal deploy by deleting created workspace entities and publishing."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from database import engine
from models import AutotagConfigureDB
from core.platform.gtm.manifest import filter_manifest_for_rollback
from core.heal.manifest import (
    as_nested_buckets,
    finalize_manifest_for_storage,
    get_publish_pre_snapshot,
)
from core.platform.gtm.api_client import (
    extract_post_publish_workspace_id,
    fetch_entities_by_name,
    gtm_http_timeout,
    persist_workspace_on_config,
    publish_workspace_version,
    republish_container_version,
    resolve_or_create_deploy_workspace,
    resolve_entity_id_for_delete,
    workspace_api_base,
)

logger = logging.getLogger(__name__)

DB_PERSIST_MAX_RETRIES = 3
DB_PERSIST_RETRY_DELAY_SEC = 1.5


from middleware.exceptions import GtmRollbackDbSaveError
def _is_transient_db_error(exc: BaseException) -> bool:
    message = str(exc).lower()
    if isinstance(exc, OperationalError):
        return True
    return any(
        token in message
        for token in (
            "lost connection",
            "mysql server has gone away",
            "connection reset",
            "can't connect",
            "2013",
            "2006",
        )
    )


def _prepare_rollback_db_payload(
    *,
    schema: Dict[str, Any],
    manifest: Dict[str, Any],
    implementation_id: str,
    implementation_id_match: str,
    implementation_results_raw: Optional[str],
    deleted: Dict[str, List[Dict[str, str]]],
    errors: List[str],
    published_version_id: str,
    workspace_id: str,
    new_workspace_id: Optional[str],
    active_workspace: str,
) -> Dict[str, Optional[str]]:
    history = schema.get("gtm_heal_history")
    if isinstance(history, list):
        for item in history:
            if str((item or {}).get("implementation_id") or "") == str(implementation_id):
                item["deploy_manifest"] = manifest
        schema["gtm_heal_history"] = history
    if active_workspace:
        schema["gtm_workspace_id"] = str(active_workspace)

    implementation_results_out: Optional[str] = None
    if implementation_id_match == str(implementation_id):
        try:
            implementation_results = (
                json.loads(implementation_results_raw) if implementation_results_raw else {}
            )
        except json.JSONDecodeError:
            implementation_results = {}
        results = implementation_results.get("results") or {}
        results["deploy_manifest"] = manifest
        results["rollback"] = {
            "deleted": deleted,
            "errors": errors,
            "published_version_id": published_version_id,
            "workspace_id": workspace_id,
            "post_publish_workspace_id": new_workspace_id or workspace_id,
        }
        implementation_results["results"] = results
        implementation_results["rollback_status"] = "completed"
        implementation_results_out = json.dumps(implementation_results)

    return {
        "auto_tag_schema_details": json.dumps(schema),
        "implementation_results": implementation_results_out,
    }


def persist_rollback_state(
    config_id: int,
    *,
    auto_tag_schema_details: str,
    implementation_results: Optional[str],
    max_retries: int = DB_PERSIST_MAX_RETRIES,
) -> None:
    """Persist rollback metadata using a fresh DB session (avoids stale connections after long GTM calls)."""
    last_error: Optional[BaseException] = None
    for attempt in range(max_retries):
        try:
            with Session(engine) as session:
                config = session.get(AutotagConfigureDB, config_id)
                if not config:
                    raise ValueError(f"Configuration {config_id} not found during rollback persist")
                config.auto_tag_schema_details = auto_tag_schema_details
                if implementation_results is not None:
                    config.implementation_results = implementation_results
                config.updated_at = datetime.now(timezone.utc)
                session.add(config)
                session.commit()
                return
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Rollback DB persist attempt %s/%s failed: %s",
                attempt + 1,
                max_retries,
                exc,
            )
            if _is_transient_db_error(exc) and attempt < max_retries - 1:
                time.sleep(DB_PERSIST_RETRY_DELAY_SEC * (attempt + 1))
                continue
            raise
    if last_error:
        raise last_error


def _token_from_refresh(client_id: str, client_secret: str, refresh_token: str) -> str:
    token_payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    with httpx.Client(timeout=gtm_http_timeout()) as client:
        resp = client.post(
            "https://oauth2.googleapis.com/token",
            data=token_payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        if resp.status_code != 200 or not data.get("access_token"):
            raise RuntimeError(f"Failed to get access token: {data.get('error', resp.text)}")
        return str(data["access_token"])


def _gtm_delete(
    client: httpx.Client,
    headers: Dict[str, str],
    url: str,
) -> Tuple[bool, str]:
    resp = client.delete(url, headers=headers)
    if resp.status_code in (200, 204):
        return True, ""
    if resp.status_code == 404:
        return True, "already_missing"
    text = resp.text.lower()
    if resp.status_code == 400 and "submitted" in text:
        return False, "workspace_submitted"
    return False, f"{resp.status_code} {resp.text}"


def _restore_updated_entities(
    client: httpx.Client,
    headers: Dict[str, str],
    base: str,
    updated: Dict[str, List[Dict[str, Any]]],
) -> Tuple[Dict[str, List[Dict[str, str]]], List[str]]:
    """PUT ``prior_state`` payloads back onto updated workspace entities (§13.1.6)."""
    restored: Dict[str, List[Dict[str, str]]] = {
        "tags": [],
        "triggers": [],
        "variables": [],
    }
    errors: List[str] = []
    for entity_type in ("tags", "triggers", "variables"):
        for item in updated.get(entity_type) or []:
            if not isinstance(item, dict):
                continue
            entity_id = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            prior_state = item.get("prior_state")
            if not entity_id:
                continue
            if not isinstance(prior_state, dict) or not prior_state:
                errors.append(f"{entity_type[:-1]} {name or entity_id}: missing prior_state")
                continue
            payload = dict(prior_state)
            # Ensure id/name survive even if prior_state omitted them.
            id_key = {"tags": "tagId", "triggers": "triggerId", "variables": "variableId"}[
                entity_type
            ]
            payload.setdefault(id_key, entity_id)
            if name:
                payload.setdefault("name", name)
            ok, err = _gtm_put(client, headers, f"{base}/{entity_type}/{entity_id}", payload)
            if ok:
                restored[entity_type].append({"id": entity_id, "name": name})
            else:
                errors.append(f"{entity_type[:-1]} {name or entity_id}: {err}")
            time.sleep(2.1)
    return restored, errors


def _gtm_put(
    client: httpx.Client,
    headers: Dict[str, str],
    url: str,
    payload: Dict[str, Any],
) -> Tuple[bool, str]:
    try:
        resp = client.put(url, headers=headers, json=payload)
        if resp.status_code in (200, 201):
            return True, ""
        return False, f"{resp.status_code} {resp.text}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _delete_manifest_entities(
    client: httpx.Client,
    headers: Dict[str, str],
    base: str,
    created: Dict[str, List[Dict[str, Any]]],
) -> Tuple[Dict[str, List[Dict[str, str]]], List[str]]:
    entities_by_name = fetch_entities_by_name(client, headers, base)
    deleted: Dict[str, List[Dict[str, str]]] = {
        "tags": [],
        "triggers": [],
        "variables": [],
    }
    errors: List[str] = []

    for entity_type, bucket_key in (
        ("tags", "tags"),
        ("triggers", "triggers"),
        ("variables", "variables"),
    ):
        for item in created.get(bucket_key) or []:
            name = str(item.get("name") or "").strip()
            entity_id = resolve_entity_id_for_delete(entities_by_name, entity_type, item)
            if not entity_id:
                errors.append(f"{entity_type[:-1]} {name or '?'}: not found in workspace")
                continue
            ok, err = _gtm_delete(client, headers, f"{base}/{entity_type}/{entity_id}")
            if ok:
                deleted[entity_type].append({"id": entity_id, "name": name})
            else:
                errors.append(f"{entity_type[:-1]} {name}: {err}")
            time.sleep(2.1)
    return deleted, errors


def execute_gtm_rollback(
    db: Session,
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    event_names: Optional[List[str]] = None,
    scenario_ids: Optional[List[str]] = None,
    row_keys: Optional[List[str]] = None,
    include_base: bool = False,
    full_rollback: Optional[bool] = None,
    rolled_back_by_email: Optional[str] = None,
    rolled_back_by_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    config = db.get(AutotagConfigureDB, config_id)
    if not config:
        raise ValueError(f"Configuration {config_id} not found")
    if config.project_id != project_id:
        raise ValueError("Config ID and Project ID mismatch")
    manifest = load_manifest_from_config(config, implementation_id)
    if not manifest:
        raise ValueError("No deploy manifest found for this implementation")

    if manifest.get("rolled_back"):
        raise ValueError("This implementation was already rolled back")

    from core.platform.gtm.scope import resolve_gtm_rollback_event_names

    resolved_events = resolve_gtm_rollback_event_names(
        event_names=event_names,
        scenario_ids=scenario_ids,
        row_keys=row_keys,
        manifest=manifest,
    )

    heal_context = manifest.get("heal_context") or {}
    if full_rollback is True:
        include_base = True
    elif full_rollback is False:
        if not resolved_events and not include_base:
            return {
                "success": False,
                "skipped": True,
                "reason": "empty_rollback_scope",
                "implementation_id": implementation_id,
                "event_names": [],
                "deleted": {"tags": [], "triggers": [], "variables": []},
                "errors": [],
            }
    else:
        if include_base is False and heal_context.get("deploy_all_goals"):
            include_base = True

    scoped = filter_manifest_for_rollback(
        manifest,
        event_names=resolved_events,
        include_base=include_base,
    )
    created = as_nested_buckets(scoped, field="created", platform="gtm")
    updated = as_nested_buckets(scoped, field="updated", platform="gtm")

    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}
    try:
        from core.configuration.platform_credentials import (
            get_connected_credentials,
            log_heal_connection,
            merge_schema_with_integration,
        )

        _gtm_creds = get_connected_credentials(db, "gtm")
        log_heal_connection(
            "gtm",
            _gtm_creds,
            phase="gtm_rollback",
            extra={"config_id": getattr(config, "id", None)},
        )
        if _gtm_creds:
            schema = merge_schema_with_integration(schema, _gtm_creds)
        else:
            logger.warning("GTM rollback: App Integrations gtm not connected")
    except Exception as exc:  # noqa: BLE001
        logger.warning("GTM rollback: App Integrations merge failed: %s", exc)
    implementation_id_match = str(config.implementation_id or "")
    implementation_results_raw = config.implementation_results
    db_config_id = int(config.id)

    account_id = str(schema.get("gtm_account_id", "")).strip()
    container_id = str(schema.get("gtm_container_id", "")).strip()
    stored_workspace_id = str(schema.get("gtm_workspace_id", "")).strip() or "1"
    client_id = str(schema.get("gtm_client_id", "")).strip()
    client_secret = str(schema.get("gtm_client_secret", "")).strip()
    refresh_token = str(schema.get("gtm_refresh_token", "")).strip()

    if not all([account_id, container_id, client_id, client_secret, refresh_token]):
        raise ValueError(
            "GTM integration is not connected or incomplete. "
            "Open Configuration → App Integrations to connect Google Tag Manager."
        )

    rollback_run_logger = None
    try:
        from core.heal.run_logger import HealRunLogger

        rollback_run_logger = HealRunLogger(
            "rollback",
            platform="gtm",
            property_id=container_id,
            correlation_id=implementation_id,
            config_id=db_config_id,
            implementation_id=implementation_id,
        )
        rollback_run_logger.log_manifest(manifest, label="manifest to roll back")
        rollback_run_logger.note(f"container_id={container_id} account_id={account_id}")
    except Exception as heal_log_exc:  # noqa: BLE001
        logger.warning("GTM heal rollback run logger unavailable: %s", heal_log_exc)
        rollback_run_logger = None

    # Release the request-scoped session before long GTM API work (prevents MySQL idle disconnect).
    try:
        db.rollback()
        db.close()
    except Exception:
        logger.debug("Rollback read-session cleanup skipped", exc_info=True)

    access_token = _token_from_refresh(client_id, client_secret, refresh_token)
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

    preferred_workspaces = [
        str(manifest.get("post_publish_workspace_id") or "").strip(),
        stored_workspace_id,
        str(manifest.get("workspace_id_used") or "").strip(),
    ]

    workspace_name = str(schema.get("gtm_workspace_name") or "").strip()
    pre_snapshot = get_publish_pre_snapshot(manifest)
    pre_version_id = str(pre_snapshot.get("version_id") or "").strip()

    with httpx.Client(timeout=gtm_http_timeout()) as client:
        workspace_id, _ = resolve_or_create_deploy_workspace(
            client,
            headers,
            account_id,
            container_id,
            preferred_workspace_ids=preferred_workspaces,
            preferred_workspace_name=workspace_name or None,
        )
        base = workspace_api_base(account_id, container_id, workspace_id)

        # §13.1.6 step 1 — restore updated entities before deleting created.
        restored, restore_errors = _restore_updated_entities(
            client, headers, base, updated
        )

        deleted, errors = _delete_manifest_entities(client, headers, base, created)
        errors = list(restore_errors) + list(errors)

        if errors and not any(deleted.values()) and not any(restored.values()) and not pre_version_id:
            if any("workspace_submitted" in e for e in errors):
                workspace_id, _ = resolve_or_create_deploy_workspace(
                    client,
                    headers,
                    account_id,
                    container_id,
                    preferred_workspace_name=workspace_name or None,
                )
                base = workspace_api_base(account_id, container_id, workspace_id)
                restored, restore_errors = _restore_updated_entities(
                    client, headers, base, updated
                )
                deleted, errors = _delete_manifest_entities(client, headers, base, created)
                errors = list(restore_errors) + list(errors)

        if errors and not any(deleted.values()) and not any(restored.values()) and not pre_version_id:
            raise RuntimeError("; ".join(errors[:8]))

        new_workspace_id: Optional[str] = None
        if pre_version_id:
            published_version_id = republish_container_version(
                client,
                headers,
                account_id,
                container_id,
                pre_version_id,
            )
        else:
            published_version_id, new_workspace_id = publish_workspace_version(
                client,
                headers,
                base,
                account_id,
                container_id,
                version_label=f"Auto Analytics GTM Rollback {int(time.time())}",
            )

    active_workspace = new_workspace_id or workspace_id
    if active_workspace:
        manifest["post_publish_workspace_id"] = str(active_workspace)

    is_partial = bool(resolved_events) and not include_base
    if is_partial:
        partial_rollbacks = list(manifest.get("partial_rollbacks") or [])
        if not isinstance(partial_rollbacks, list):
            partial_rollbacks = []
        partial_rollbacks.append(
            {
                "event_names": list(resolved_events or []),
                "rolled_back_at": datetime.now(timezone.utc).isoformat(),
                "rolled_back_by_email": rolled_back_by_email,
            }
        )
        manifest["partial_rollbacks"] = partial_rollbacks
    else:
        manifest["rolled_back"] = True
        manifest["rolled_back_at"] = datetime.now(timezone.utc).isoformat()
        if rolled_back_by_email:
            manifest["rolled_back_by_email"] = rolled_back_by_email
        if rolled_back_by_user_id is not None:
            manifest["rolled_back_by_user_id"] = rolled_back_by_user_id
    manifest["rollback_workspace_id"] = workspace_id

    gtm_result = {
        "implementation_id": implementation_id,
        "status": "completed",
        "gtm_rollback_status": "completed",
        "partial": is_partial,
        "event_names": list(resolved_events or []),
        "deleted": deleted,
        "restored": restored,
        "errors": errors,
        "published_version_id": published_version_id,
        "workspace_id": workspace_id,
        "post_publish_workspace_id": new_workspace_id or workspace_id,
        "pre_snapshot_restored": bool(pre_version_id),
    }

    db_payload = _prepare_rollback_db_payload(
        schema=schema,
        manifest=manifest,
        implementation_id=implementation_id,
        implementation_id_match=implementation_id_match,
        implementation_results_raw=implementation_results_raw,
        deleted=deleted,
        errors=errors,
        published_version_id=published_version_id,
        workspace_id=workspace_id,
        new_workspace_id=new_workspace_id,
        active_workspace=active_workspace,
    )

    try:
        persist_rollback_state(
            db_config_id,
            auto_tag_schema_details=db_payload["auto_tag_schema_details"] or "{}",
            implementation_results=db_payload["implementation_results"],
        )
        gtm_result["db_save_status"] = "completed"
        try:
            from core.heal.project_history import record_project_heal_event

            record_project_heal_event(
                project_id=project_id,
                config_id=db_config_id,
                platform="gtm",
                action="rollback",
                status="partial" if is_partial else "rolled_back",
                implementation_id=implementation_id,
                actor_user_id=rolled_back_by_user_id,
                actor_email=rolled_back_by_email,
                row_keys=list(row_keys or []),
                scenario_ids=list(scenario_ids or []),
                execution_details={
                    "partial": is_partial,
                    "rolled_back": not is_partial,
                    "deleted": deleted,
                    "errors": errors[:10] if errors else None,
                },
            )
        except Exception:
            logger.warning("GTM rollback history dual-write skipped", exc_info=True)
    except Exception as exc:
        logger.error(
            "GTM rollback succeeded but DB persist failed implementation_id=%s: %s",
            implementation_id,
            exc,
        )
        raise GtmRollbackDbSaveError(
            "GTM rollback completed in Tag Manager, but saving rollback status to the app database failed. "
            "Your GTM container was updated; refresh the audit page or retry Roll Back if the button still appears.",
            gtm_result,
        ) from exc

    if rollback_run_logger is not None:
        try:
            if errors:
                rollback_run_logger.log_error("; ".join(str(e) for e in errors[:5]))
            rollback_run_logger.finish(gtm_result, success=not bool(errors))
        except Exception:
            pass

    logger.info(
        "GTM rollback completed implementation_id=%s workspace=%s deleted_tags=%s",
        implementation_id,
        workspace_id,
        len(deleted["tags"]),
    )
    return {
        **gtm_result,
        "message": "GTM rollback completed successfully",
    }


def find_config_by_implementation_id(db: Session, implementation_id: str) -> Optional[AutotagConfigureDB]:
    direct = db.exec(
        select(AutotagConfigureDB).where(
            AutotagConfigureDB.implementation_id == implementation_id
        )
    ).first()
    if direct:
        return direct

    configs = db.exec(select(AutotagConfigureDB)).all()
    for cfg in configs:
        if load_manifest_from_config(cfg, implementation_id):
            return cfg
    return None


def append_gtm_heal_history(
    config: AutotagConfigureDB,
    implementation_id: str,
    deploy_manifest: Dict[str, Any],
    *,
    actor_email: Optional[str] = None,
    actor_user_id: Optional[int] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}
    history = schema.get("gtm_heal_history")
    if not isinstance(history, list):
        history = []
    history = [
        item
        for item in history
        if str((item or {}).get("implementation_id") or "") != str(implementation_id)
    ]
    storage_manifest = finalize_manifest_for_storage(
        deploy_manifest,
        platform="gtm",
        heal_id=deploy_manifest.get("heal_id") or implementation_id,
        project_id=getattr(config, "project_id", None),
        actor_user_id=actor_user_id or deploy_manifest.get("healed_by_user_id"),
        status=str(deploy_manifest.get("status") or "published_unverified"),
    )
    if actor_email and not storage_manifest.get("healed_by_email"):
        storage_manifest["healed_by_email"] = actor_email
    heal_context = storage_manifest.get("heal_context") or {}
    history.append(
        {
            "implementation_id": str(implementation_id),
            "config_id": config.id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "actor_email": actor_email or storage_manifest.get("healed_by_email"),
            "actor_user_id": actor_user_id or storage_manifest.get("healed_by_user_id"),
            "row_keys": list(heal_context.get("row_keys") or []),
            "deploy_manifest": storage_manifest,
        }
    )
    schema["gtm_heal_history"] = history[-30:]
    config.auto_tag_schema_details = json.dumps(schema)
    try:
        from core.heal.project_history import record_from_config

        record_from_config(
            config,
            platform="gtm",
            action="heal",
            status="completed",
            implementation_id=str(implementation_id),
            actor_email=actor_email or storage_manifest.get("healed_by_email"),
            actor_user_id=actor_user_id or storage_manifest.get("healed_by_user_id"),
            row_keys=list(heal_context.get("row_keys") or []),
            scenario_ids=list(heal_context.get("scenario_ids") or []),
            execution_details={
                "status": storage_manifest.get("status"),
                "created": storage_manifest.get("created"),
                "updated": storage_manifest.get("updated"),
                "rolled_back": storage_manifest.get("rolled_back"),
            },
        )
    except Exception:
        logger.warning("GTM heal history dual-write skipped", exc_info=True)


def load_manifest_from_config(
    config: AutotagConfigureDB,
    implementation_id: str,
) -> Optional[Dict[str, Any]]:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}
    for item in schema.get("gtm_heal_history") or []:
        if str((item or {}).get("implementation_id") or "") == str(implementation_id):
            manifest = (item or {}).get("deploy_manifest")
            if isinstance(manifest, dict):
                return manifest

    if str(config.implementation_id or "") != str(implementation_id):
        return None
    try:
        implementation_results = (
            json.loads(config.implementation_results) if config.implementation_results else {}
        )
    except json.JSONDecodeError:
        return None
    manifest = (implementation_results.get("results") or {}).get("deploy_manifest")
    return manifest if isinstance(manifest, dict) else None


def finalize_deploy_workspace_after_publish(
    config: AutotagConfigureDB,
    *,
    workspace_id_used: str,
    version_data: Dict[str, Any],
    deploy_manifest: Dict[str, Any],
) -> None:
    """Persist active workspace after GTM publish so rollback/deploy can edit it."""
    deploy_manifest["workspace_id_used"] = str(workspace_id_used or "").strip()
    new_workspace_id = extract_post_publish_workspace_id(version_data)
    active_id = new_workspace_id or str(workspace_id_used or "").strip()
    if active_id:
        deploy_manifest["post_publish_workspace_id"] = active_id
        persist_workspace_on_config(config, active_id, deploy_manifest=deploy_manifest)
