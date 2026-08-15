"""REST API for Configuration → App Integrations."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from core.configuration import app_integrations as svc
from core.configuration.app_integrations import AppIntegrationError
from core.governance.deploy_authz import require_admin
from database import get_db
from middleware.jwt_auth import get_current_user
from models import UserDB
from models.app_integration_api_schemas import (
    ConnectDrupalRequest,
    ConnectIntegrationRequest,
    ConnectPostgresRequest,
    ConnectPrometheusRequest,
    ConnectTrueNasRequest,
    EnsureHealConfigRequest,
    SetIntegrationEnabledRequest,
)

router = APIRouter(prefix="/api/configuration/integrations", tags=["App Integrations"])


@router.get("/catalog")
def read_catalog(
    q: Optional[str] = Query(default=None, description="Search integrations"),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    return svc.get_catalog(db, query=q, category=category)


@router.get("/platform-status")
def read_platform_status(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Compact connected/disconnected flags for GTM / Launch / AEP gates."""
    from core.configuration.platform_credentials import platform_connection_status

    return platform_connection_status(db)


@router.post("/ensure-heal-config")
def ensure_heal_config(
    payload: EnsureHealConfigRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Create or reuse the project AutotagConfigure row needed for Auto Heal.

    Credentials come from App Integrations; this only ensures a project run-config id exists.
    """
    from core.configuration.platform_credentials import ensure_autotag_configure_for_heal

    require_admin(current_user)
    platform = str(payload.platform or "adobe_launch").strip() or "adobe_launch"
    row = ensure_autotag_configure_for_heal(
        db, project_id=int(payload.project_id), platform=platform
    )
    return {
        "ok": True,
        "config_id": row.id,
        "project_id": row.project_id,
        "status": row.auto_tag_status,
        "platform": platform,
    }


@router.get("/connections")
def read_connections(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    return svc.list_connections(db)


@router.get("/logs")
def read_logs(
    integration: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    return svc.list_logs(db, integration=integration, limit=limit)


# Special-case connect routes MUST be registered before /{integration}/connect.
@router.post("/postgres/connect")
def connect_postgres(
    payload: ConnectPostgresRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.connect_postgres(db, url=payload.url, user=current_user)
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/drupal/connect")
def connect_drupal(
    payload: ConnectDrupalRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.connect_drupal(
            db,
            login_url=payload.login_url,
            username=payload.username,
            password=payload.password,
            user=current_user,
        )
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/truenas/connect")
def connect_truenas(
    payload: ConnectTrueNasRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.connect_truenas(
            db,
            base_url=payload.base_url,
            api_key=payload.api_key,
            user=current_user,
        )
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/prometheus/connect")
def connect_prometheus(
    payload: ConnectPrometheusRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.connect_prometheus(
            db,
            base_url=payload.base_url,
            api_key=payload.api_key,
            user=current_user,
        )
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{integration}/credentials")
def read_credentials(
    integration: str,
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    return svc.get_credentials(db, integration)


@router.post("/{integration}/connect")
async def connect_generic(
    integration: str,
    payload: ConnectIntegrationRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return await svc.connect_integration_async(
            db,
            integration_key=integration,
            credentials=payload.credentials or {},
            user=current_user,
        )
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — AEP live API failures
        # Unexpected Adobe/AEP errors during cloud setup should not be opaque 500s with no detail.
        if str(integration or "").strip().lower() == "adobe_experience_platform":
            raise HTTPException(
                status_code=502,
                detail=f"AEP cloud setup failed during Connect & Save. {exc}",
            ) from exc
        raise

@router.post("/{integration}/disconnect")
def disconnect(
    integration: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.disconnect_integration(db, integration_key=integration, user=current_user)
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{integration}/enabled")
def set_enabled(
    integration: str,
    payload: SetIntegrationEnabledRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return svc.set_integration_enabled(
            db,
            integration_key=integration,
            enabled=payload.enabled,
            user=current_user,
        )
    except AppIntegrationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
