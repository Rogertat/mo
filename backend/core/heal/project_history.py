"""Project-scoped Heal and Rollback history (append-only dual-write store)."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import object_session
from sqlmodel import Session, select

from models.heal_history import ProjectHealRollbackHistoryDB

logger = logging.getLogger(__name__)

_MAX_STR_LEN = 500
_MAX_LIST_LEN = 30
_MAX_DEPTH = 4
_MAX_ERROR_ITEMS = 10

_DROP_KEYS = {
    "heal_plan",
    "library_build",
    "deploy_manifest",
    "heal_manifest",
    "html",
    "body",
    "script",
    "source",
    "credentials",
    "token",
    "access_token",
    "client_secret",
    "preview_plan",
    "row_results",
    "fixes",
    "applied",
}

_COUNT_BUCKETS = ("created", "updated", "deleted", "required", "restored")


def record_project_heal_event(
    *,
    project_id: int,
    config_id: Optional[int] = None,
    platform: str,
    action: str,
    status: str,
    implementation_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    row_keys: Optional[list] = None,
    scenario_ids: Optional[list] = None,
    execution_details: Optional[dict] = None,
    page_url: Optional[str] = None,
    session: Optional[Session] = None,
    config: Any = None,
) -> None:
    """Insert one history row. Never raises; heal/rollback must not fail because of history."""
    try:
        resolved_project_id = _as_positive_int(project_id)
        if not resolved_project_id:
            return
        row = ProjectHealRollbackHistoryDB(
            project_id=resolved_project_id,
            config_id=_as_optional_int(config_id),
            platform=_clip(platform, 32) or "unknown",
            action=_clip(action, 32) or "heal",
            status=_clip(status, 32) or "completed",
            implementation_id=_clip(implementation_id, 128) or None,
            actor_user_id=_as_optional_int(actor_user_id),
            actor_email=_clip(actor_email, 255) or None,
            row_keys=_jsonable_list(row_keys),
            scenario_ids=_jsonable_list(scenario_ids),
            execution_details=_compact_execution_details(execution_details),
            page_url=_clip(page_url or _url_from_row_keys(row_keys), 2048) or None,
        )
        _persist_row(row, session=session, config=config)
    except Exception:
        logger.exception(
            "Heal/rollback history write failed project_id=%s action=%s status=%s",
            project_id,
            action,
            status,
        )


def list_project_heal_history(
    session: Session,
    project_id: int,
    *,
    platform: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> list[ProjectHealRollbackHistoryDB]:
    """Return history rows for one project only. Newest first. No date TTL — rows persist for the project."""
    resolved_project_id = _as_positive_int(project_id)
    if not resolved_project_id:
        return []
    clamped_limit = max(1, min(int(limit or 200), 500))
    clamped_offset = max(0, int(offset or 0))
    statement = (
        select(ProjectHealRollbackHistoryDB)
        .where(*_history_filters(resolved_project_id, platform, action))
        .order_by(
            ProjectHealRollbackHistoryDB.created_at.desc(),
            ProjectHealRollbackHistoryDB.id.desc(),
        )
        .offset(clamped_offset)
        .limit(clamped_limit)
    )
    return list(session.exec(statement).all())


def count_project_heal_history(
    session: Session,
    project_id: int,
    *,
    platform: Optional[str] = None,
    action: Optional[str] = None,
) -> int:
    resolved_project_id = _as_positive_int(project_id)
    if not resolved_project_id:
        return 0
    statement = (
        select(func.count())
        .select_from(ProjectHealRollbackHistoryDB)
        .where(*_history_filters(resolved_project_id, platform, action))
    )
    result = session.exec(statement).one()
    return int(result or 0)


def record_from_config(
    config: Any,
    *,
    platform: str,
    action: str,
    status: str,
    implementation_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    row_keys: Optional[list] = None,
    scenario_ids: Optional[list] = None,
    execution_details: Optional[dict] = None,
    page_url: Optional[str] = None,
    session: Optional[Session] = None,
) -> None:
    """Dual-write helper that reads project/config ids off an autotag config object."""
    if config is None:
        return
    record_project_heal_event(
        project_id=_as_positive_int(getattr(config, "project_id", None)) or 0,
        config_id=_as_optional_int(getattr(config, "id", None)),
        platform=platform,
        action=action,
        status=status,
        implementation_id=implementation_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        row_keys=row_keys,
        scenario_ids=scenario_ids,
        execution_details=execution_details,
        page_url=page_url,
        session=session,
        config=config,
    )


def _history_filters(
    project_id: int,
    platform: Optional[str],
    action: Optional[str],
) -> list:
    filters = [ProjectHealRollbackHistoryDB.project_id == project_id]
    platform_value = str(platform or "").strip()
    if platform_value:
        filters.append(ProjectHealRollbackHistoryDB.platform == platform_value)
    action_value = str(action or "").strip()
    if action_value:
        filters.append(ProjectHealRollbackHistoryDB.action == action_value)
    return filters


def _persist_row(
    row: ProjectHealRollbackHistoryDB,
    *,
    session: Optional[Session],
    config: Any,
) -> None:
    active = session
    if active is None and config is not None:
        try:
            active = object_session(config)
        except Exception:
            logger.warning("Could not resolve object_session for heal history write", exc_info=True)
            active = None
    if active is not None:
        try:
            _insert_with_savepoint(active, row)
            return
        except Exception:
            logger.warning(
                "Shared-session heal history insert failed; retrying with a dedicated session",
                exc_info=True,
            )
    from database import get_db_session

    with get_db_session() as db:
        db.add(row)
        db.flush()


def _insert_with_savepoint(session: Session, row: ProjectHealRollbackHistoryDB) -> None:
    """Keep history failures from poisoning the caller's heal/rollback transaction."""
    with session.begin_nested():
        session.add(row)
        session.flush()


def _as_positive_int(value: Any) -> Optional[int]:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _as_optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _clip(value: Any, max_len: int) -> str:
    text = str(value or "").strip()
    return text[:max_len]


def _url_from_row_keys(row_keys: Optional[list]) -> Optional[str]:
    if not isinstance(row_keys, list) or not row_keys:
        return None
    first = str(row_keys[0] or "")
    parts = first.split("::", 1)
    url = parts[0].strip()
    return url if url.startswith(("http://", "https://")) else None


def _jsonable_list(value: Optional[list]) -> Optional[List[Any]]:
    if not isinstance(value, list):
        return None
    compact = [_compact_value(item, depth=1) for item in value[:_MAX_LIST_LEN]]
    return compact or None


def _compact_execution_details(details: Optional[dict]) -> Optional[Dict[str, Any]]:
    if not isinstance(details, dict):
        return None
    compact: Dict[str, Any] = {}
    for key, value in details.items():
        if key in _DROP_KEYS:
            continue
        if key in _COUNT_BUCKETS:
            counts = _bucket_counts(value)
            if counts:
                compact[f"{key}_counts"] = counts
            continue
        if key == "verification" and isinstance(value, dict):
            compact["verification"] = _compact_verification(value)
            continue
        compact[key] = _compact_value(value, depth=1)
    try:
        json.dumps(compact)
    except (TypeError, ValueError):
        return {"note": "execution_details omitted (not JSON-serializable)"}
    return compact or None


def _bucket_counts(value: Any) -> Optional[Dict[str, int]]:
    if isinstance(value, dict):
        counts = {
            str(name): len(items) if isinstance(items, list) else (1 if items else 0)
            for name, items in value.items()
        }
        return counts or None
    if isinstance(value, list):
        return {"items": len(value)}
    return None


def _compact_verification(verification: Dict[str, Any]) -> Dict[str, Any]:
    keep = (
        "verified_at",
        "original_audit_id",
        "before_health_score",
        "after_health_score",
        "score_delta",
        "scenario_count",
        "status",
    )
    out: Dict[str, Any] = {}
    for key in keep:
        if key in verification:
            out[key] = _compact_value(verification[key], depth=1)
    return out


def _compact_value(value: Any, *, depth: int) -> Any:
    if depth > _MAX_DEPTH:
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:_MAX_STR_LEN]
    if isinstance(value, list):
        if value and all(isinstance(item, str) for item in value):
            return [item[:_MAX_STR_LEN] for item in value[:_MAX_LIST_LEN]]
        if len(value) > _MAX_ERROR_ITEMS and depth > 1:
            return {"count": len(value)}
        return [_compact_value(item, depth=depth + 1) for item in value[:_MAX_LIST_LEN]]
    if isinstance(value, dict):
        return {
            str(key): _compact_value(item, depth=depth + 1)
            for key, item in list(value.items())[:40]
            if str(key) not in _DROP_KEYS
        }
    try:
        return str(value)[:_MAX_STR_LEN]
    except Exception:
        return None
