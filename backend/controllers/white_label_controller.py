"""REST API for Settings → White Labeling."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import Session

from core.configuration import white_label as svc
from core.configuration.white_label import WhiteLabelError
from core.governance.deploy_authz import require_admin
from database import get_db
from middleware.jwt_auth import get_current_user
from models import UserDB
from models.white_label_api_schemas import WhiteLabelPreviewRequest, WhiteLabelUpdateRequest

router = APIRouter(tags=["White Labeling"])


@router.get("/api/public/white-labeling")
def read_public_config(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Unauthenticated branding payload for login / favicon / title."""
    return {"config": svc.get_public_config(db)}


@router.get("/api/public/white-labeling/assets/{asset_key}")
def read_public_asset(asset_key: str, db: Session = Depends(get_db)):
    try:
        path, content_type = svc.resolve_asset_path(db, asset_key)
    except WhiteLabelError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type=content_type)


@router.get("/api/settings/white-labeling")
def read_config(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    return {"config": svc.get_config(db)}


@router.put("/api/settings/white-labeling")
def update_config(
    payload: WhiteLabelUpdateRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        config = svc.update_config(
            db, patch=payload.config or {}, notes=payload.notes, user=current_user
        )
    except WhiteLabelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "config": config}


@router.post("/api/settings/white-labeling/preview")
def preview_config(
    payload: WhiteLabelPreviewRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    _ = db  # auth + session established; preview does not persist
    try:
        config = svc.preview_config(payload.config or {})
    except WhiteLabelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "config": config}


@router.post("/api/settings/white-labeling/reset")
def reset_config(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    config = svc.reset_config(db, user=current_user)
    return {"ok": True, "config": config}


@router.post("/api/settings/white-labeling/assets/{asset_key}")
async def upload_asset(
    asset_key: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    data = await file.read()
    try:
        config = svc.save_asset(
            db,
            asset_key=asset_key,
            filename=file.filename or asset_key,
            content_type=file.content_type or "",
            data=data,
            user=current_user,
        )
    except WhiteLabelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "config": config}


@router.delete("/api/settings/white-labeling/assets/{asset_key}")
def delete_asset(
    asset_key: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        config = svc.clear_asset(db, asset_key=asset_key, user=current_user)
    except WhiteLabelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "config": config}
