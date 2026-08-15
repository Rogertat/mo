"""Session-credential routes for the deploy approval gate.

Kept out of ``autotag_controller`` on purpose (that file is the platform
endpoint surface); the session store is a governance concern. The URL lives
under ``/api/autotag`` so the frontend's autotag API base serves it unchanged.

- POST   /api/autotag/deploy-credentials/session  (admin) store for this login
- GET    /api/autotag/deploy-credentials/session  (admin) presence probe
- DELETE /api/autotag/deploy-credentials/session  (any authed) logout hook

POST verifies Client ID/secret against Adobe IMS before storing so a bad
``invalid_client`` pair never becomes a "present" session that fails later
on Auto-Heal.
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException

from middleware.jwt_auth import get_current_user
from models import UserDB
from core.deploy.orchestrator import AutotagService
from core.governance.deploy_authz import ADMIN_ONLY_DETAIL, require_admin
from core.governance.deploy_credentials_session import (
    clear_deploy_credentials,
    deploy_credentials_status,
    is_ims_client_auth_failure,
    parse_deploy_credentials,
    store_deploy_credentials,
)

router = APIRouter(prefix="/api/autotag/deploy-credentials", tags=["Deploy Credentials Session"])

_ADMIN_CREDS_DETAIL = "Only admins hold deploy credentials. " + ADMIN_ONLY_DETAIL

_IMS_REJECTED_DETAIL = (
    "Adobe rejected these credentials (invalid Client ID or Client Secret). "
    "Use the OAuth Server-to-Server Client ID from Adobe Developer Console."
)


@router.post("/session", response_model=Dict[str, Any])
async def save_deploy_credentials_session(
    credentials: Dict[str, Any] = Body(...),
    current_user: UserDB = Depends(get_current_user),
):
    """Validate against IMS, then store Adobe credentials for this login (D4)."""
    require_admin(current_user, _ADMIN_CREDS_DETAIL)
    parsed = parse_deploy_credentials(credentials)
    try:
        await AutotagService().authenticate(parsed)
    except HTTPException as exc:
        if is_ims_client_auth_failure(exc):
            raise HTTPException(status_code=422, detail=_IMS_REJECTED_DETAIL) from exc
        raise
    saved_at = store_deploy_credentials(current_user.id, parsed)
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
