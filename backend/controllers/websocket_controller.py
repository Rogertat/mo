#!/usr/bin/env python3
"""
WebSocket Routes for Real-Time Audit Tracking
Provides WebSocket endpoints for real-time audit progress updates
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from sqlmodel import Session
from typing import Dict, Any
import logging
import json
from datetime import datetime

from database import get_db, get_db_session
from models.base import utc_now
from core.realtime.websocket_manager import websocket_manager
from core.audit.logger import AuditLogManager
from middleware.websocket_auth import get_websocket_auth_middleware

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/ws", tags=["WebSocket"])

@router.websocket("/audit/{audit_session_id}")
async def websocket_audit_endpoint(
    websocket: WebSocket,
    audit_session_id: str,
):
    """
    WebSocket endpoint for real-time audit progress tracking
    
    Connects clients to specific audit sessions for live updates
    """
    try:
        # Accept WebSocket connection first
        await websocket.accept()
        logger.info(f"WebSocket connection accepted for audit session: {audit_session_id}")

        # Register immediately so audit broadcasts can reach this client while auth runs.
        await websocket_manager.connect(websocket, audit_session_id)

        # Use a short-lived DB session for auth only — holding get_db() for the
        # full WebSocket lifetime keeps a pooled MySQL connection open for minutes
        # and triggers 2013 "Lost connection" errors on teardown.
        try:
            with get_db_session() as db:
                auth_middleware = get_websocket_auth_middleware(db)
                await auth_middleware.validate_websocket_connection(
                    websocket, audit_session_id
                )
            logger.info(f"WebSocket authenticated for audit session: {audit_session_id}")
        except Exception as auth_error:
            logger.warning(f"WebSocket authentication failed, continuing without auth: {auth_error}")

        # Handle WebSocket connection lifecycle (receive loop; already registered)
        await websocket_manager.handle_websocket(websocket, audit_session_id, already_connected=True)
        
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for audit session: {audit_session_id}")
        websocket_manager.disconnect(websocket, audit_session_id)
    except HTTPException as e:
        logger.warning(f"WebSocket HTTP error: {e.detail}")
        websocket_manager.disconnect(websocket, audit_session_id)
    except Exception as e:
        logger.error(f"WebSocket error for audit session {audit_session_id}: {e}")
        websocket_manager.disconnect(websocket, audit_session_id)
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except Exception as e:
            # WebSocket may already be closed, ignore error
            logger.debug(f"Error closing websocket: {e}")
            pass

@router.get("/audit/{audit_session_id}/status")
async def get_audit_websocket_status(
    audit_session_id: str,
    db: Session = Depends(get_db)
):
    """
    Get WebSocket connection status for an audit session
    """
    try:
        # Check if there are active WebSocket connections for this audit session
        active_connections = audit_session_id in websocket_manager.active_connections
        connection_count = len(websocket_manager.active_connections.get(audit_session_id, []))
        
        return {
            "audit_session_id": audit_session_id,
            "websocket_active": active_connections,
            "connection_count": connection_count,
            "status": "connected" if active_connections else "disconnected"
        }
        
    except Exception as e:
        logger.error(f"Error getting WebSocket status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get WebSocket status: {str(e)}")

@router.post("/audit/{audit_session_id}/broadcast")
async def broadcast_audit_update(
    audit_session_id: str,
    message: Dict[str, Any],
    db: Session = Depends(get_db)
):
    """
    Manually broadcast a message to all WebSocket connections for an audit session
    """
    try:
        await websocket_manager.broadcast(audit_session_id, message)
        
        return {
            "status": "success",
            "message": "Broadcast sent successfully",
            "audit_session_id": audit_session_id,
            "recipients": len(websocket_manager.active_connections.get(audit_session_id, []))
        }
        
    except Exception as e:
        logger.error(f"Error broadcasting message: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to broadcast message: {str(e)}")

@router.get("/connections")
async def get_all_websocket_connections():
    """
    Get information about all active WebSocket connections
    """
    try:
        connections_info = {}
        
        for audit_session_id, connections in websocket_manager.active_connections.items():
            connections_info[audit_session_id] = {
                "connection_count": len(connections),
                "status": "active"
            }
        
        return {
            "total_sessions": len(connections_info),
            "total_connections": sum(info["connection_count"] for info in connections_info.values()),
            "sessions": connections_info
        }
        
    except Exception as e:
        logger.error(f"Error getting WebSocket connections: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get connections: {str(e)}")

@router.get("/audit/{audit_session_id}/logs")
async def get_audit_logs_http(audit_session_id: str, db: Session = Depends(get_db)):
    """
    Fetch audit logs for a session via HTTP as a fallback to WebSocket streaming
    """
    try:
        logs = AuditLogManager.get_audit_logs(audit_session_id)
        return {
            "audit_session_id": audit_session_id,
            "count": len(logs),
            "logs": logs,
        }
    except Exception as e:
        logger.error(f"Error getting audit logs for {audit_session_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get audit logs: {str(e)}")

@router.get("/test")
async def test_websocket_endpoint():
    """
    Simple test endpoint to verify WebSocket routes are working
    """
    return {
        "status": "success",
        "message": "WebSocket routes are working",
            "timestamp": utc_now().isoformat()
    }

@router.websocket("/test")
async def test_websocket_connection(websocket: WebSocket):
    """
    Simple WebSocket test endpoint for debugging connectivity
    """
    try:
        await websocket.accept()
        await websocket.send_text("WebSocket connection successful!")
        
        # Keep connection alive for 10 seconds
        import asyncio
        await asyncio.sleep(10)
        
    except WebSocketDisconnect:
        logger.info("Test WebSocket disconnected")
    except Exception as e:
        logger.error(f"Test WebSocket error: {e}")
    finally:
        await websocket.close()