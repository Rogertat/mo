"""API routes for project-scoped Heal and Rollback history."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from database import get_db
from middleware.jwt_auth import get_current_user
from models import ProjectDB, UserDB
from core.heal.project_history import (
    count_project_heal_history,
    list_project_heal_history,
)

router = APIRouter(prefix="/api/projects", tags=["Heal Rollback History"])


@router.get("/{project_id}/heal-rollback-history")
def get_project_heal_rollback_history(
    project_id: int,
    platform: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    _ = current_user
    project = db.get(ProjectDB, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    items = list_project_heal_history(
        db,
        project_id,
        platform=platform,
        action=action,
        limit=limit,
        offset=offset,
    )
    total = count_project_heal_history(
        db,
        project_id,
        platform=platform,
        action=action,
    )
    return {
        "project_id": project_id,
        "total": total,
        "items": [_history_item(row) for row in items],
    }


def _history_item(row: Any) -> Dict[str, Any]:
    created_at = getattr(row, "created_at", None)
    return {
        "id": row.id,
        "project_id": row.project_id,
        "config_id": row.config_id,
        "platform": row.platform,
        "action": row.action,
        "status": row.status,
        "implementation_id": row.implementation_id,
        "actor_user_id": row.actor_user_id,
        "actor_email": row.actor_email,
        "row_keys": row.row_keys or [],
        "scenario_ids": row.scenario_ids or [],
        "execution_details": row.execution_details or {},
        "page_url": getattr(row, "page_url", None),
        "created_at": created_at.isoformat() if created_at else None,
    }
