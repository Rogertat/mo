"""Rollback Adobe Launch Auto Heal deploy by deleting manifest-tracked entities."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from autotag_main import AdobeCredentials, autotag_service, resolve_adobe_credentials_from_storage
from database import engine
from models import AutotagConfigureDB
from services.adobe_deploy_manifest import filter_manifest_for_rollback, manifest_rollback_resource_ids
from services.adobe_heal_history import (
    load_adobe_manifest_from_config,
    mark_adobe_manifest_rolled_back,
    materialize_adobe_heal_manifest_from_completion,
    append_adobe_heal_history,
)
from services.adobe_launch_integrity import normalize_launch_publish_environment

logger = logging.getLogger(__name__)

DB_PERSIST_MAX_RETRIES = 3
DB_PERSIST_RETRY_DELAY_SEC = 1.5
DELETE_PACE_SEC = 1.2


class AdobeRollbackDbSaveError(Exception):
    def __init__(self, message: str, adobe_result: Dict[str, Any]):
        super().__init__(message)
        self.adobe_result = adobe_result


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


def find_adobe_config_by_implementation_id(
    db: Session,
    implementation_id: str,
) -> Optional[AutotagConfigureDB]:
    impl_id = str(implementation_id or "").strip()
    if not impl_id:
        return None

    direct = db.exec(
        select(AutotagConfigureDB).where(
            AutotagConfigureDB.implementation_id == impl_id
        )
    ).first()
    if direct:
        return direct

    configs = db.exec(select(AutotagConfigureDB)).all()
    for cfg in configs:
        if load_adobe_manifest_from_config(cfg, impl_id):
            return cfg

    for cfg in configs:
        raw_results = getattr(cfg, "implementation_results", None)
        if isinstance(raw_results, str):
            try:
                results = json.loads(raw_results)
            except json.JSONDecodeError:
                results = {}
        elif isinstance(raw_results, dict):
            results = raw_results
        else:
            results = {}
        if str(results.get("implementation_id") or "").strip() == impl_id:
            return cfg

    for cfg in configs:
        if materialize_adobe_heal_manifest_from_completion(cfg, impl_id):
            return cfg

    return None


def _credentials_from_schema(schema: Dict[str, Any]) -> AdobeCredentials:
    return resolve_adobe_credentials_from_storage(schema)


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


def _persist_rollback_state(
    config_id: int,
    *,
    auto_tag_schema_details: str,
    max_retries: int = DB_PERSIST_MAX_RETRIES,
) -> None:
    last_error: Optional[BaseException] = None
    for attempt in range(max_retries):
        try:
            with Session(engine) as session:
                config = session.get(AutotagConfigureDB, config_id)
                if not config:
                    raise ValueError(f"Configuration {config_id} not found")
                config.auto_tag_schema_details = auto_tag_schema_details
                config.updated_at = datetime.now(timezone.utc)
                session.add(config)
                session.commit()
                return
        except Exception as exc:
            last_error = exc
            if attempt + 1 < max_retries and _is_transient_db_error(exc):
                time.sleep(DB_PERSIST_RETRY_DELAY_SEC * (attempt + 1))
                continue
            raise
    if last_error:
        raise last_error


async def execute_adobe_rollback(
    db: Session,
    *,
    implementation_id: str,
    config_id: int,
    project_id: int,
    include_base: bool = False,
    rolled_back_by_email: Optional[str] = None,
    rolled_back_by_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    config = find_adobe_config_by_implementation_id(db, implementation_id)
    if not config:
        raise ValueError("No Adobe heal manifest found for this implementation")
    if config.id != config_id:
        raise ValueError("Config ID does not match implementation")
    if config.project_id != project_id:
        raise ValueError("Config ID and Project ID mismatch")

    manifest = load_adobe_manifest_from_config(config, implementation_id)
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
                _persist_rollback_state(
                    int(config.id),
                    auto_tag_schema_details=config.auto_tag_schema_details,
                )
            except Exception as exc:
                logger.warning(
                    "Adobe heal manifest materialized before rollback but schema save failed: %s",
                    exc,
                )
    if not manifest:
        raise ValueError("No Adobe heal manifest found for this implementation")
    if manifest.get("rolled_back"):
        raise ValueError("This implementation was already rolled back")

    heal_context = manifest.get("heal_context") or {}
    if include_base is False and heal_context.get("deploy_all_goals"):
        include_base = True

    scoped = filter_manifest_for_rollback(
        manifest,
        scenario_ids=list(heal_context.get("scenario_ids") or []),
        include_base=include_base,
    )
    created = scoped.get("created") or {}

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
        raise ValueError("Adobe Launch property id is missing from heal manifest")

    credentials = _credentials_from_schema(schema)
    if not credentials.client_secret or not credentials.api_key or not credentials.ims_org:
        raise ValueError("Adobe credentials are incomplete")

    db_config_id = int(config.id)
    schema_snapshot = json.dumps(schema)

    try:
        db.rollback()
        db.close()
    except Exception:
        logger.debug("Adobe rollback read-session cleanup skipped", exc_info=True)

    access_token = await autotag_service.authenticate(credentials)
    rollback_resource_ids = manifest_rollback_resource_ids(created)

    library_build: Dict[str, Any] = {}
    library_publish_error: Optional[str] = None
    try:
        environments = await autotag_service.list_property_environments(
            access_token, credentials, property_id
        )
        library_name = f"Auto Heal Rollback {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        publish_environment = normalize_launch_publish_environment(
            heal_context.get("publish_environment")
        )
        library_build = await autotag_service.publish_launch_rollback(
            access_token,
            credentials,
            property_id,
            environments,
            library_name,
            rollback_resource_ids,
            target_environment=publish_environment,
        )
    except Exception as exc:
        library_publish_error = str(exc)
        logger.warning("Adobe rollback library publish failed: %s", exc)

    deleted, errors = await _delete_manifest_entities(access_token, credentials, created)

    if library_publish_error and errors and not any(deleted.values()):
        raise RuntimeError(
            f"Rollback library publish failed: {library_publish_error}; "
            + "; ".join(errors[:8])
        )
    if errors and not any(deleted.values()) and not library_build.get("library_id"):
        raise RuntimeError("; ".join(errors[:8]))

    rollback_result = {
        "deleted": deleted,
        "errors": errors,
        "library_build": library_build,
        "library_publish_error": library_publish_error,
        "property_id": property_id,
    }

    class _ConfigProxy:
        def __init__(self, schema_str: str):
            self.auto_tag_schema_details = schema_str

    config_proxy = _ConfigProxy(schema_snapshot)
    mark_adobe_manifest_rolled_back(
        config_proxy,
        implementation_id,
        rollback_result=rollback_result,
        rolled_back_by_email=rolled_back_by_email,
        rolled_back_by_user_id=rolled_back_by_user_id,
    )
    updated_schema = config_proxy.auto_tag_schema_details

    adobe_result = {
        "implementation_id": implementation_id,
        "status": "completed",
        "adobe_rollback_status": "completed",
        "deleted": deleted,
        "errors": errors,
        "library_build": library_build,
    }

    try:
        _persist_rollback_state(
            db_config_id,
            auto_tag_schema_details=updated_schema,
        )
    except Exception as exc:
        logger.warning("Adobe rollback DB save failed after successful Launch changes: %s", exc)
        raise AdobeRollbackDbSaveError(
            "Adobe Launch rollback completed, but saving status to the app failed.",
            adobe_result,
        ) from exc

    return {
        **adobe_result,
        "message": "Adobe Launch rollback completed successfully",
    }
