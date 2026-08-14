"""Redis → API WebSocket progress bridge scaffolding (Phase 4 / E4-S5).

Workers publish progress events; the API process may subscribe and forward to
``AuditWebSocketManager``. Not started from ``main.py`` until durable
orchestration is enabled and reviewed.

Phase 13.4: reuse one Redis publish client; touch ``last_progress_at``.
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any, Awaitable, Callable, Dict, Optional

from core.jobs.audit_task_config import (
    durable_orchestration_enabled,
    make_redis_client,
    persist_progress_snapshot,
    progress_channel,
    progress_snapshot_key,
    resolve_optional_redis_url,
)


STATUS_PREPARING_REPORT = "Preparing report"

logger = logging.getLogger(__name__)

_PUBLISH_CLIENT = None
_PUBLISH_CLIENT_LOCK = threading.Lock()


def _shared_publish_client():
    """Reuse one Redis client for progress publishes (Phase 13.4)."""
    global _PUBLISH_CLIENT
    with _PUBLISH_CLIENT_LOCK:
        if _PUBLISH_CLIENT is not None:
            return _PUBLISH_CLIENT
        url = resolve_optional_redis_url()
        if not url:
            return None
        client = make_redis_client(url)
        if client is None:
            return None
        _PUBLISH_CLIENT = client
        return _PUBLISH_CLIENT


def reset_publish_client_for_tests() -> None:
    global _PUBLISH_CLIENT
    with _PUBLISH_CLIENT_LOCK:
        _PUBLISH_CLIENT = None


def touch_audit_progress(audit_session_id: str) -> bool:
    """Stamp ``last_progress_at`` on the audit row (Phase 13.5 heartbeat)."""
    if not audit_session_id:
        return False
    try:
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB
        from models.base import utc_now

        with get_db_session() as session:
            row = session.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
            ).first()
            if row is None:
                return False
            if hasattr(row, "last_progress_at"):
                row.last_progress_at = utc_now()
                session.add(row)
                session.commit()
            return True
    except Exception as exc:
        logger.debug("touch_audit_progress failed for %s: %s", audit_session_id, exc)
        return False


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
        touch_audit_progress(audit_session_id)
        client = _shared_publish_client()
        if client is None:
            return False
        channel = progress_channel(audit_session_id)
        client.publish(channel, json.dumps(event))
        return True
    except Exception as exc:
        logger.warning("audit progress publish failed: %s", exc)
        # Drop cached client so the next publish re-resolves connectivity.
        reset_publish_client_for_tests()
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
        "COMPLETED": STATUS_PREPARING_REPORT,
        "FAILED": STATUS_PREPARING_REPORT,
        "PARTIAL": STATUS_PREPARING_REPORT,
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
        from models.base import utc_now
        from core.audit.deep_scan.durable_status import apply_progress_event_to_evidence
        from core.jobs.audit_task_config import load_audit_task_limits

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
            max_inflight = int(load_audit_task_limits().max_inflight_pages_per_audit)
            row.evidence_summary = apply_progress_event_to_evidence(
                row.evidence_summary if isinstance(row.evidence_summary, dict) else {},
                event,
                max_inflight=max_inflight,
            )
            try:
                from sqlalchemy.orm.attributes import flag_modified

                flag_modified(row, "technical_details")
                flag_modified(row, "evidence_summary")
            except Exception:
                pass
            if hasattr(row, "last_progress_at"):
                row.last_progress_at = utc_now()
            session.add(row)
            session.commit()
            return True
    except Exception as exc:
        logger.error(
            "audit progress DB persistence FAILED for %s: %s",
            audit_session_id,
            exc,
        )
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
        raw = msg.get("data")
        if raw is None:
            return None
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            event = json.loads(raw)
        except Exception:
            return None
        if self._on_message is not None:
            try:
                self._on_message(event)
            except Exception:
                pass
        return translate_progress_to_ws_message(event)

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
        client = _shared_publish_client() or make_redis_client(url)
        if client is None:
            return None
        raw = client.get(progress_snapshot_key(audit_session_id))
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        return None
