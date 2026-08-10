#!/usr/bin/env python3
"""
WebSocket Manager for Real-Time Audit Tracking
Manages WebSocket connections and broadcasts audit status updates
"""

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, TypeVar

from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

logger = logging.getLogger(__name__)

T = TypeVar("T")


class AuditWebSocketManager:
    """Manages WebSocket connections for audit tracking"""

    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}
        # Event loop that accepted WebSocket connections (Uvicorn main loop).
        self._main_loop: Optional[asyncio.AbstractEventLoop] = None

    def register_main_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Record the server event loop (optional; also set on first WebSocket connect)."""
        if loop.is_closed():
            return
        self._main_loop = loop

    def _capture_main_loop(self) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if loop.is_closed():
            return
        self._main_loop = loop

    def _resolve_main_loop(self) -> Optional[asyncio.AbstractEventLoop]:
        loop = self._main_loop
        if loop is not None and not loop.is_closed():
            return loop
        return None

    async def _run_on_main_loop(self, coro_factory: Callable[[], Awaitable[T]]) -> Optional[T]:
        """
        Run a coroutine on the loop that owns WebSocket connections.

        Audits run in a worker thread with a separate event loop (for Playwright on
        Windows). WebSocket objects must be read/written only on the loop that
        accepted them, so cross-loop callers are marshalled via run_coroutine_threadsafe.

        Accepts a zero-arg factory so the coroutine is only created when a runnable
        main loop exists (Celery / workers have no API WebSocket loop).
        """
        main_loop = self._resolve_main_loop()
        if main_loop is None:
            logger.debug("No main event loop available for WebSocket dispatch; skipping")
            return None

        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        if current_loop is main_loop:
            return await coro_factory()

        if not main_loop.is_running():
            logger.debug("Main event loop is not running; skipping WebSocket dispatch")
            return None

        future = asyncio.run_coroutine_threadsafe(coro_factory(), main_loop)
        if current_loop is not None:
            return await asyncio.wrap_future(future)

        return future.result()

    def notify_broadcast(self, audit_session_id: str, message: Dict[str, Any]) -> None:
        """
        Fire-and-forget broadcast from synchronous code or a non-main event loop.

        Used by audit_logger, which logs from the audit worker thread.
        """
        main_loop = self._resolve_main_loop()
        if main_loop is None or not main_loop.is_running():
            return

        try:
            asyncio.run_coroutine_threadsafe(
                self._do_broadcast(audit_session_id, message),
                main_loop,
            )
        except Exception as exc:
            logger.error(f"Failed to schedule WebSocket broadcast: {exc}")

    async def connect(self, websocket: WebSocket, audit_session_id: str):
        """
        Register a WebSocket for a specific audit session.
        Caller must have already accepted the connection (await websocket.accept()).
        """
        self._capture_main_loop()

        if audit_session_id not in self.active_connections:
            self.active_connections[audit_session_id] = []

        self.active_connections[audit_session_id].append(websocket)
        logger.info(f"WebSocket connected to audit session: {audit_session_id}")

    def disconnect(self, websocket: WebSocket, audit_session_id: str):
        """
        Disconnect a WebSocket from a specific audit session
        """
        if audit_session_id in self.active_connections:
            try:
                self.active_connections[audit_session_id].remove(websocket)
            except ValueError:
                return

            if not self.active_connections[audit_session_id]:
                del self.active_connections[audit_session_id]

            logger.info(f"WebSocket disconnected from audit session: {audit_session_id}")

    async def broadcast(self, audit_session_id: str, message: Dict[str, Any]):
        """
        Broadcast a message to all WebSocket connections for a specific audit session.
        Safe to call from the main loop or the audit worker thread loop.
        """
        await self._run_on_main_loop(
            lambda: self._do_broadcast(audit_session_id, message)
        )

    @staticmethod
    def _socket_is_connected(websocket: WebSocket) -> bool:
        """True when the socket is ready to send; unknown state defaults to connected."""
        try:
            state = websocket.client_state
        except AttributeError:
            return True
        if not isinstance(state, WebSocketState):
            return True
        return state == WebSocketState.CONNECTED

    async def _do_broadcast(self, audit_session_id: str, message: Dict[str, Any]):
        if audit_session_id not in self.active_connections:
            return

        disconnected_sockets = []

        for websocket in self.active_connections[audit_session_id]:
            if not self._socket_is_connected(websocket):
                disconnected_sockets.append(websocket)
                continue
            try:
                await websocket.send_json(message)
            except WebSocketDisconnect:
                disconnected_sockets.append(websocket)
            except Exception as e:
                detail = str(e).strip() or type(e).__name__
                logger.debug(
                    "WebSocket client disconnected during broadcast (%s)",
                    detail,
                )
                disconnected_sockets.append(websocket)

        for socket in disconnected_sockets:
            self.disconnect(socket, audit_session_id)

    async def handle_websocket(
        self,
        websocket: WebSocket,
        audit_session_id: str,
        *,
        already_connected: bool = False,
    ):
        """
        Handle WebSocket connection lifecycle
        """
        try:
            if not already_connected:
                await self.connect(websocket, audit_session_id)

            while True:
                data = await websocket.receive_json()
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
            "payload": status,
        }
        await self.broadcast(audit_session_id, message)

    async def send_scenario_update(self, audit_session_id: str, scenario: Dict[str, Any]):
        """
        Send scenario update to all connected WebSockets for a specific session
        """
        message = {
            "type": "scenario_update",
            "payload": scenario,
        }
        await self.broadcast(audit_session_id, message)

    async def send_audit_completed(self, audit_session_id: str, final_results: Dict[str, Any]):
        """
        Send audit completion message to all connected WebSockets for a specific session
        """
        message = {
            "type": "audit_completed",
            "payload": final_results,
        }
        await self.broadcast(audit_session_id, message)


# Global WebSocket manager instance
websocket_manager = AuditWebSocketManager()
