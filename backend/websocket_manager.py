#!/usr/bin/env python3
"""
WebSocket Manager for Real-Time Audit Tracking
Manages WebSocket connections and broadcasts audit status updates
"""

import asyncio
import json
import logging
from typing import Dict, Any, List
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

class AuditWebSocketManager:
    """Manages WebSocket connections for audit tracking"""
    
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, audit_session_id: str):
        """
        Register a WebSocket for a specific audit session.
        Caller must have already accepted the connection (await websocket.accept()).
        """
        if audit_session_id not in self.active_connections:
            self.active_connections[audit_session_id] = []
        
        self.active_connections[audit_session_id].append(websocket)
        logger.info(f"WebSocket connected to audit session: {audit_session_id}")
    
    def disconnect(self, websocket: WebSocket, audit_session_id: str):
        """
        Disconnect a WebSocket from a specific audit session
        """
        if audit_session_id in self.active_connections:
            self.active_connections[audit_session_id].remove(websocket)
            
            # Remove the session if no connections remain
            if not self.active_connections[audit_session_id]:
                del self.active_connections[audit_session_id]
            
            logger.info(f"WebSocket disconnected from audit session: {audit_session_id}")
    
    async def broadcast(self, audit_session_id: str, message: Dict[str, Any]):
        """
        Broadcast a message to all WebSocket connections for a specific audit session
        """
        if audit_session_id in self.active_connections:
            disconnected_sockets = []
            
            for websocket in self.active_connections[audit_session_id]:
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    logger.error(f"Error sending WebSocket message: {e}")
                    disconnected_sockets.append(websocket)
            
            # Remove disconnected sockets
            for socket in disconnected_sockets:
                self.disconnect(socket, audit_session_id)
    
    async def handle_websocket(self, websocket: WebSocket, audit_session_id: str):
        """
        Handle WebSocket connection lifecycle
        """
        try:
            await self.connect(websocket, audit_session_id)
            
            while True:
                # Keep connection alive and handle potential client messages
                data = await websocket.receive_json()
                # Optional: Add custom message handling logic here
                logger.info(f"Received WebSocket message: {data}")
        
        except WebSocketDisconnect:
            self.disconnect(websocket, audit_session_id)
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
            self.disconnect(websocket, audit_session_id)
    
    async def send_audit_status_update(self, audit_session_id: str, status: Dict[str, Any]):
        """
        Send audit status update to all connected WebSockets for a specific session
        """
        message = {
            "type": "audit_status_update",
            "payload": status
        }
        await self.broadcast(audit_session_id, message)
    
    async def send_scenario_update(self, audit_session_id: str, scenario: Dict[str, Any]):
        """
        Send scenario update to all connected WebSockets for a specific session
        """
        message = {
            "type": "scenario_update",
            "payload": scenario
        }
        await self.broadcast(audit_session_id, message)
    
    async def send_audit_completed(self, audit_session_id: str, final_results: Dict[str, Any]):
        """
        Send audit completion message to all connected WebSockets for a specific session
        """
        message = {
            "type": "audit_completed",
            "payload": final_results
        }
        await self.broadcast(audit_session_id, message)

# Global WebSocket manager instance
websocket_manager = AuditWebSocketManager()
