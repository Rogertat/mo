#!/usr/bin/env python3
"""
WebSocket Authentication Middleware
Provides secure authentication for WebSocket connections
"""

import logging
from typing import Optional, Dict, Any
from fastapi import WebSocket, HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlmodel import Session, select
from models import UserDB, ProjectDB, AuditSessionLogDB

logger = logging.getLogger(__name__)

class WebSocketAuthMiddleware:
    """
    Handles WebSocket authentication and authorization
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
    
    async def authenticate_websocket(
        self, 
        websocket: WebSocket, 
        audit_session_id: str, 
        api_key: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Authenticate WebSocket connection
        
        Validates:
        1. API Key
        2. Audit Session Ownership
        3. User Permissions
        """
        try:
            # 1. Validate API Key
            if not api_key:
                await websocket.close(code=1008, reason="Authentication required")
                raise HTTPException(status_code=403, detail="No API key provided")
            
            # Find user with matching API key
            user_statement = select(UserDB).where(UserDB.api_key == api_key)
            user = self.db.exec(user_statement).first()
            
            if not user:
                await websocket.close(code=1008, reason="Invalid API key")
                raise HTTPException(status_code=403, detail="Invalid API key")
            
            # 2. Validate Audit Session
            audit_session_statement = select(AuditSessionLogDB).where(
                AuditSessionLogDB.audit_session_id == audit_session_id
            )
            audit_session = self.db.exec(audit_session_statement).first()
            
            if not audit_session:
                await websocket.close(code=1008, reason="Invalid audit session")
                raise HTTPException(status_code=404, detail="Audit session not found")
            
            # 3. Check User Project Permissions
            project_statement = select(ProjectDB).where(
                ProjectDB.id == audit_session.project_id
            )
            project = self.db.exec(project_statement).first()
            
            if not project:
                await websocket.close(code=1008, reason="Project not found")
                raise HTTPException(status_code=404, detail="Project not found")
            
            # 4. Verify User's Access to Project
            if not self._user_has_project_access(user, project):
                await websocket.close(code=1008, reason="Insufficient permissions")
                raise HTTPException(status_code=403, detail="Insufficient project access")
            
            # Authentication successful
            return {
                "user_id": user.id,
                "username": user.username,
                "project_id": project.id,
                "audit_session_id": audit_session_id
            }
        
        except Exception as e:
            logger.error(f"WebSocket authentication error: {e}")
            await websocket.close(code=1011, reason="Internal authentication error")
            raise
    
    def _user_has_project_access(self, user: UserDB, project: ProjectDB) -> bool:
        """
        Check if user has access to the project
        
        Implement custom access control logic:
        - Admin users have full access
        - Project team members have access
        - Restricted users have limited access
        """
        # Admin users have full access
        if user.is_admin:
            return True
        
        # Check project team membership
        if project.team_members and user.id in project.team_members:
            return True
        
        # Optional: Add more granular permission checks
        return False
    
    async def validate_websocket_connection(
        self, 
        websocket: WebSocket, 
        audit_session_id: str
    ) -> Dict[str, Any]:
        """
        Validate WebSocket connection with API key from headers
        """
        try:
            # Extract API key from headers
            api_key = await self.api_key_header(websocket)

            # Fallback: allow API key via query parameter for browser WS clients
            if not api_key:
                try:
                    query_params = websocket.query_params  # type: ignore[attr-defined]
                    if query_params:
                        api_key = query_params.get("api_key")
                except Exception:
                    # If query params are not accessible, keep api_key as None
                    api_key = api_key or None

            # Authenticate WebSocket
            return await self.authenticate_websocket(
                websocket,
                audit_session_id,
                api_key
            )
        
        except HTTPException as e:
            logger.warning(f"WebSocket authentication failed: {e.detail}")
            await websocket.close(code=1008, reason=e.detail)
            raise
        except Exception as e:
            logger.error(f"Unexpected WebSocket authentication error: {e}")
            await websocket.close(code=1011, reason="Authentication error")
            raise

# Global WebSocket authentication middleware
def get_websocket_auth_middleware(db: Session) -> WebSocketAuthMiddleware:
    """
    Get or create WebSocket authentication middleware
    """
    return WebSocketAuthMiddleware(db)
