"""Session-credential routes for the deploy approval gate.

Kept out of ``autotag_controller`` on purpose (that file is the platform
endpoint surface); the session store is a governance concern. The URL lives
under ``/api/autotag`` so the frontend's autotag API base serves it unchanged.

- POST   /api/autotag/deploy-credentials/session  (admin) store for this login
- GET    /api/autotag/deploy-credentials/session  (admin) presence probe
- DELETE /api/autotag/deploy-credentials/session  (any authed) logout hook
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Body, Depends

from middleware.jwt_auth import get_current_user
from models import UserDB
from core.governance.deploy_authz import ADMIN_ONLY_DETAIL, require_admin
from core.governance.deploy_credentials_session import (
    clear_deploy_credentials,
    deploy_credentials_status,
    store_deploy_credentials,
)

router = APIRouter(prefix="/api/autotag/deploy-credentials", tags=["Deploy Credentials Session"])

_ADMIN_CREDS_DETAIL = "Only admins hold deploy credentials. " + ADMIN_ONLY_DETAIL


@router.post("/session", response_model=Dict[str, Any])
def save_deploy_credentials_session(
    credentials: Dict[str, Any] = Body(...),
    current_user: UserDB = Depends(get_current_user),
):
    """Store the admin's Adobe credentials in memory for this login (D4)."""
    require_admin(current_user, _ADMIN_CREDS_DETAIL)
    saved_at = store_deploy_credentials(current_user.id, credentials)
    return {"present": True, "saved_at": saved_at.isoformat()}


@router.get("/session", response_model=Dict[str, Any])
def get_deploy_credentials_session(
    current_user: UserDB = Depends(get_current_user),
):
    """``{present, saved_at}`` for the admin's own entry — secrets never echo."""
    require_admin(current_user, _ADMIN_CREDS_DETAIL)
    return deploy_credentials_status(current_user.id)


@router.delete("/session", response_model=Dict[str, Any])
def clear_deploy_credentials_session(
    current_user: UserDB = Depends(get_current_user),
):
    """Clear the caller's own entry (fired by logout; any authed role)."""
    return {"cleared": clear_deploy_credentials(current_user.id)}
