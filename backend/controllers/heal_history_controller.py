"""API routes for project-scoped Heal and Rollback history."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from database import get_db
from middleware.jwt_auth import get_current_user
from models import ProjectDB, UserDB
from core.heal.project_history import list_project_heal_history_items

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

    items, total = list_project_heal_history_items(
        db,
        project_id,
        platform=platform,
        action=action,
        limit=limit,
        offset=offset,
    )
    return {
        "project_id": project_id,
        "total": total,
        "items": items,
    }
