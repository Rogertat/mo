#!/usr/bin/env python3
"""Create project_heal_rollback_history table (also created by SQLModel metadata on startup)."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

backend_dir = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(backend_dir))

from database import create_db_and_tables, get_db_session
from models import AutotagConfigureDB
from models.heal_history import ProjectHealRollbackHistoryDB
from sqlmodel import select

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _parse_schema(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_when(value: Any) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _already_present(
    session,
    *,
    project_id: int,
    implementation_id: Optional[str],
    action: str,
    created_at: Optional[datetime],
) -> bool:
    statement = select(ProjectHealRollbackHistoryDB).where(
        ProjectHealRollbackHistoryDB.project_id == project_id,
        ProjectHealRollbackHistoryDB.implementation_id == implementation_id,
        ProjectHealRollbackHistoryDB.action == action,
    )
    for row in session.exec(statement).all():
        if created_at is None or row.created_at is None:
            return True
        if row.created_at.replace(microsecond=0) == created_at.replace(microsecond=0):
            return True
    return False


def backfill_from_json_history() -> int:
    """Copy existing adobe/gtm JSON history into the project-scoped table. Idempotent."""
    inserted = 0
    with get_db_session() as session:
        configs = session.exec(select(AutotagConfigureDB)).all()
        for config in configs:
            project_id = int(getattr(config, "project_id", 0) or 0)
            if project_id <= 0:
                continue
            schema = _parse_schema(getattr(config, "auto_tag_schema_details", None))
            for key, platform, action in (
                ("adobe_heal_history", "adobe_launch", "heal"),
                ("gtm_heal_history", "gtm", "heal"),
            ):
                history = schema.get(key)
                if not isinstance(history, list):
                    continue
                for item in history:
                    if not isinstance(item, dict):
                        continue
                    implementation_id = str(item.get("implementation_id") or "").strip() or None
                    created_at = _parse_when(item.get("completed_at") or item.get("started_at"))
                    if _already_present(
                        session,
                        project_id=project_id,
                        implementation_id=implementation_id,
                        action=action,
                        created_at=created_at,
                    ):
                        continue
                    manifest = item.get("heal_manifest") or item.get("deploy_manifest") or {}
                    status = "completed"
                    if isinstance(manifest, dict):
                        if manifest.get("rolled_back"):
                            status = "rolled_back"
                        elif str(manifest.get("deploy_status") or "").strip().lower() == "failed":
                            status = "failed"
                        elif str(manifest.get("deploy_status") or "").strip().lower() == "running":
                            status = "running"
                    row = ProjectHealRollbackHistoryDB(
                        project_id=project_id,
                        config_id=getattr(config, "id", None),
                        platform=platform,
                        action=action,
                        status=status,
                        implementation_id=implementation_id,
                        actor_user_id=item.get("actor_user_id"),
                        actor_email=item.get("actor_email"),
                        row_keys=list(item.get("row_keys") or []),
                        scenario_ids=list(item.get("scenario_ids") or []),
                        execution_details={
                            "source": key,
                            "deploy_status": (manifest or {}).get("deploy_status") if isinstance(manifest, dict) else None,
                            "rolled_back": (manifest or {}).get("rolled_back") if isinstance(manifest, dict) else None,
                        },
                    )
                    if created_at is not None:
                        row.created_at = created_at
                    session.add(row)
                    inserted += 1
        logger.info("Backfill inserted %s history rows", inserted)
    return inserted


def main() -> int:
    logger.info("Creating project_heal_rollback_history table")
    create_db_and_tables()
    from core.heal.project_history import _ensure_project_heal_rollback_history_schema

    with get_db_session() as session:
        _ensure_project_heal_rollback_history_schema(session, force=True)
    try:
        inserted = backfill_from_json_history()
        logger.info("Optional JSON backfill complete (%s rows)", inserted)
    except Exception:
        logger.exception("Optional JSON history backfill failed; table is still ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
