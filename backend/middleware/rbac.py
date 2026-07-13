"""FastAPI Depends wrappers for RBAC (Phase 3.4).

Imperative helpers live in ``core.governance.deploy_authz``; this module only
adapts them for ``Depends(...)`` / router ``dependencies=[...]``.
"""

from __future__ import annotations

from fastapi import Depends

from core.governance.deploy_authz import (
    CONNECT_ADMIN_ONLY_DETAIL,
    require_admin,
)
from middleware.jwt_auth import get_current_user
from models import UserDB


def require_admin_user(current_user: UserDB = Depends(get_current_user)) -> UserDB:
    """JWT + admin (default admin-only detail)."""
    require_admin(current_user)
    return current_user


def require_connect_admin_user(
    current_user: UserDB = Depends(get_current_user),
) -> UserDB:
    """JWT + admin for platform-connection / autotag mutate surfaces."""
    require_admin(current_user, CONNECT_ADMIN_ONLY_DETAIL)
    return current_user
