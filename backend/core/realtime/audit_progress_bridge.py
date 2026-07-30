"""Redis → API WebSocket progress bridge scaffolding (Phase 4 / E4-S5).

Workers publish progress events; the API process may subscribe and forward to
``AuditWebSocketManager``. Not started from ``main.py`` until durable
orchestration is enabled and reviewed.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, Optional

from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    progress_channel,
    resolve_optional_redis_url,
)

logger = logging.getLogger(__name__)


def publish_progress_event(
    audit_session_id: str,
    event: Dict[str, Any],
) -> bool:
    """Publish a progress event to Redis. Returns False if Redis unavailable."""
    if not durable_orchestration_enabled():
        return False
    url = resolve_optional_redis_url()
    if not url:
        return False
    try:
        import redis

        client = redis.from_url(url, decode_responses=True, socket_connect_timeout=2)
        channel = progress_channel(audit_session_id)
        client.publish(channel, json.dumps(event))
        return True
    except Exception as exc:
        logger.warning("audit progress publish failed: %s", exc)
        return False


def translate_progress_to_ws_message(event: Dict[str, Any]) -> Dict[str, Any]:
    """Map durable progress events onto existing WebSocket message shape."""
    return {
        "type": "audit_progress",
        "audit_session_id": event.get("audit_session_id"),
        "event": event.get("event") or "progress",
        "state": event.get("state"),
        "fencing_token": event.get("fencing_token"),
        "page_ledger": event.get("page_ledger") or {},
        "payload": event.get("payload") or {},
    }


class AuditProgressBridge:
    """Optional API-process subscriber. Start only when durable mode is on."""

    def __init__(
        self,
        *,
        on_message: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self._on_message = on_message
        self._pubsub = None
        self._client = None

    def start(self, audit_session_id: str) -> bool:
        if not durable_orchestration_enabled():
            return False
        url = resolve_optional_redis_url()
        if not url:
            return False
        try:
            import redis

            self._client = redis.from_url(
                url, decode_responses=True, socket_connect_timeout=2
            )
            self._pubsub = self._client.pubsub(ignore_subscribe_messages=True)
            self._pubsub.subscribe(progress_channel(audit_session_id))
            return True
        except Exception as exc:
            logger.warning("audit progress bridge start failed: %s", exc)
            return False

    def poll_once(self, timeout: float = 0.1) -> Optional[Dict[str, Any]]:
        if self._pubsub is None:
            return None
        msg = self._pubsub.get_message(timeout=timeout)
        if not msg or msg.get("type") != "message":
            return None
        try:
            raw = msg.get("data") or "{}"
            event = json.loads(raw) if isinstance(raw, str) else dict(raw)
        except Exception:
            return None
        ws_msg = translate_progress_to_ws_message(event)
        if self._on_message is not None:
            self._on_message(ws_msg)
        return ws_msg

    def stop(self) -> None:
        try:
            if self._pubsub is not None:
                self._pubsub.close()
        except Exception:
            pass
        self._pubsub = None
        self._client = None
