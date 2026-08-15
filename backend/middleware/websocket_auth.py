#!/usr/bin/env python3
"""
WebSocket Authentication Middleware
Validates JWT tokens for browser WebSocket connections (token via query param).
"""

import logging
from typing import Optional, Dict, Any

from fastapi import WebSocket, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlmodel import Session, select

from middleware.jwt_auth import get_current_user
from models import UserDB, ProjectDB, AnalyticsPresenceAuditDB

logger = logging.getLogger(__name__)


def _is_admin_user(user: UserDB) -> bool:
    return str(getattr(user, "role", "") or "").strip().lower() == "admin"


def _user_has_project_access(user: UserDB, project: ProjectDB) -> bool:
    """Mirror REST project access: admin or matching project owner email."""
    if _is_admin_user(user):
        return True

    current_email = str(getattr(user, "email", "") or "").strip().lower()
    project_owner = str(getattr(project, "owner", "") or "").strip().lower()
    return bool(current_email and project_owner and current_email == project_owner)


class WebSocketAuthMiddleware:
    """Handles WebSocket authentication and authorization."""

    def __init__(self, db: Session):
        self.db = db

    async def authenticate_websocket(
        self,
        websocket: WebSocket,
        audit_session_id: str,
        token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Authenticate WebSocket connection.

        Validates:
        1. JWT bearer token
        2. Audit session exists
        3. User has access to the audit's project
        """
        try:
            if not token:
                raise HTTPException(status_code=403, detail="No token provided")

            user = get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
                self.db,
            )

            # Look up the real audit row (created when the scan starts), not
            # audit_session_logs which only appear after progress logs are written.
            audit_session = self.db.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
            ).first()
            if not audit_session:
                raise HTTPException(status_code=404, detail="Audit session not found")

            project = self.db.exec(
                select(ProjectDB).where(ProjectDB.id == audit_session.project_id)
            ).first()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            if not _user_has_project_access(user, project):
                raise HTTPException(status_code=403, detail="Insufficient project access")

            return {
                "user_id": user.id,
                "username": user.name or user.email,
                "project_id": project.id,
                "audit_session_id": audit_session_id,
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"WebSocket authentication error: {e}")
            raise

    async def validate_websocket_connection(
        self,
        websocket: WebSocket,
        audit_session_id: str,
    ) -> Dict[str, Any]:
        """Validate WebSocket connection using JWT from header or query param."""
        try:
            token: Optional[str] = None

            auth_header = websocket.headers.get("authorization") or websocket.headers.get(
                "Authorization"
            )
            if auth_header and auth_header.lower().startswith("bearer "):
                token = auth_header[7:].strip()

            if not token:
                try:
                    query_params = websocket.query_params  # type: ignore[attr-defined]
                    if query_params:
                        token = query_params.get("token")
                except Exception:
                    token = None

            return await self.authenticate_websocket(
                websocket,
                audit_session_id,
                token,
            )

        except HTTPException as e:
            logger.warning(f"WebSocket authentication failed: {e.detail}")
            raise
        except Exception as e:
            logger.error(f"Unexpected WebSocket authentication error: {e}")
            raise


def get_websocket_auth_middleware(db: Session) -> WebSocketAuthMiddleware:
    """Get or create WebSocket authentication middleware."""
    return WebSocketAuthMiddleware(db)
