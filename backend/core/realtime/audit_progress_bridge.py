"""Redis → API WebSocket progress bridge scaffolding (Phase 4 / E4-S5).

Workers publish progress events; the API process may subscribe and forward to
``AuditWebSocketManager``. Not started from ``main.py`` until durable
orchestration is enabled and reviewed.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Awaitable, Callable, Dict, Optional

from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    make_redis_client,
    persist_progress_snapshot,
    progress_channel,
    progress_snapshot_key,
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
        persist_progress_snapshot(audit_session_id, event)
        _persist_progress_to_db(audit_session_id, event)
        client = make_redis_client(url)
        if client is None:
            return False
        channel = progress_channel(audit_session_id)
        client.publish(channel, json.dumps(event))
        return True
    except Exception as exc:
        logger.warning("audit progress publish failed: %s", exc)
        return False


def translate_progress_to_ws_message(event: Dict[str, Any]) -> Dict[str, Any]:
    """Map durable progress events onto existing WebSocket message shape."""
    page_ledger = event.get("page_ledger") or {}
    payload = event.get("payload") or {}
    state = str(event.get("state") or "").upper()
    stage_label = {
        "CREATED": "Preparing scan",
        "DISCOVERING": "Discovering pages",
        "QUEUING_PAGES": "Checking pages",
        "SCANNING_PAGES": "Checking pages",
        "AGGREGATING": "Checking important journeys",
        "VERIFYING": "Verifying results",
        "COMPLETED": "Preparing report",
        "FAILED": "Preparing report",
        "PARTIAL": "Preparing report",
    }.get(state, "Preparing scan")
    pages_found = int(page_ledger.get("page_count") or 0)
    pages_checked = int(page_ledger.get("completed") or 0)
    pages_needing_retry = int(page_ledger.get("failed") or 0)
    progress_percentage = payload.get("progress_percentage")
    if progress_percentage is None and pages_found > 0:
        progress_percentage = round(
            ((pages_checked + pages_needing_retry) / max(1, pages_found)) * 100, 1
        )
    return {
        "type": "audit_status_update",
        "audit_session_id": event.get("audit_session_id"),
        "event": event.get("event") or "progress",
        "state": event.get("state"),
        "stage": state.lower(),
        "stage_label": stage_label,
        "current_stage": stage_label,
        "current_activity": stage_label,
        "fencing_token": event.get("fencing_token"),
        "page_ledger": page_ledger,
        "payload": payload,
        "progress_percentage": progress_percentage,
        "urls_discovered": pages_found,
        "urls_completed": pages_checked,
        "urls_failed": pages_needing_retry,
        "pages_found": pages_found,
        "pages_checked": pages_checked,
        "pages_needing_retry": pages_needing_retry,
    }


def _persist_progress_to_db(audit_session_id: str, event: Dict[str, Any]) -> bool:
    try:
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            row = session.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
            ).first()
            if row is None:
                return False
            details = dict(row.technical_details or {})
            details["durable_progress"] = {
                "event": event.get("event") or "progress",
                "state": event.get("state"),
                "fencing_token": event.get("fencing_token"),
                "page_ledger": dict(event.get("page_ledger") or {}),
                "payload": dict(event.get("payload") or {}),
            }
            row.technical_details = details
            session.add(row)
            session.commit()
            return True
    except Exception as exc:
        logger.debug("audit progress DB persistence skipped for %s: %s", audit_session_id, exc)
        return False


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

    def start(self, audit_session_id: Optional[str] = None) -> bool:
        if not durable_orchestration_enabled():
            return False
        url = resolve_optional_redis_url()
        if not url:
            return False
        try:
            self._client = make_redis_client(url)
            if self._client is None:
                return False
            self._pubsub = self._client.pubsub(ignore_subscribe_messages=True)
            if audit_session_id:
                self._pubsub.subscribe(progress_channel(audit_session_id))
            else:
                self._pubsub.psubscribe("xdr:audit:progress:*")
            return True
        except Exception as exc:
            logger.warning("audit progress bridge start failed: %s", exc)
            return False

    def poll_once(self, timeout: float = 0.1) -> Optional[Dict[str, Any]]:
        if self._pubsub is None:
            return None
        msg = self._pubsub.get_message(timeout=timeout)
        if not msg or msg.get("type") not in {"message", "pmessage"}:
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

    async def run_forever(
        self,
        stop_event,
        *,
        on_message_async: Optional[Callable[[Dict[str, Any]], Awaitable[None]]] = None,
        poll_interval: float = 0.25,
    ) -> None:
        import asyncio

        while not stop_event.is_set():
            # Redis pubsub.get_message is blocking; keep it off the event loop.
            msg = await asyncio.to_thread(self.poll_once, poll_interval)
            if msg is None:
                await asyncio.sleep(0)
                continue
            if on_message_async is not None:
                try:
                    await on_message_async(msg)
                except Exception as exc:
                    logger.debug("audit progress async dispatch failed: %s", exc)

    def stop(self) -> None:
        try:
            if self._pubsub is not None:
                self._pubsub.close()
        except Exception:
            pass
        self._pubsub = None
        self._client = None


def load_progress_snapshot(audit_session_id: str) -> Optional[Dict[str, Any]]:
    url = resolve_optional_redis_url()
    if not url:
        return None
    try:
        client = make_redis_client(url)
        if client is None:
            return None
        raw = client.get(progress_snapshot_key(audit_session_id))
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        return None
