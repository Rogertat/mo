"""Startup logs for FastAPI / Celery / Redis durable audit runtime mode."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

PROCESS_FASTAPI = "fastapi"
PROCESS_CELERY_WORKER = "celery_worker"
PROCESS_CELERY_BEAT = "celery_beat"


def build_audit_runtime_mode_snapshot(
    *,
    process: str,
    redis_ping: Optional[bool] = None,
) -> Dict[str, Any]:
    """Collect durable-orchestration runtime flags for startup diagnostics."""
    from core.audit.deep_scan.page_ledger import page_ledger_redis_enabled
    from core.jobs.audit_task_config import (
        audit_broker_url,
        durable_orchestration_enabled,
        resolve_optional_redis_url,
        schedule_api_loop_enabled,
        schedule_beat_enabled,
    )

    redis_url = (resolve_optional_redis_url() or "").strip()
    broker = (audit_broker_url() or "").strip()
    ping = redis_ping
    if ping is None and redis_url:
        try:
            from core.jobs.audit_task_config import make_redis_client

            client = make_redis_client(redis_url)
            if client is None:
                ping = False
            else:
                ping = bool(client.ping())
        except Exception:
            ping = False

    return {
        "process": str(process or "unknown"),
        "durable_orchestration": bool(durable_orchestration_enabled()),
        "redis_url_configured": bool(redis_url),
        "redis_ping": ping,
        "celery_broker_configured": bool(broker),
        "schedule_api_loop": bool(schedule_api_loop_enabled()),
        "schedule_beat": bool(schedule_beat_enabled()),
        "page_ledger": "redis" if page_ledger_redis_enabled() else "memory",
        # Durable Deep Scan path is shared across Launch / GTM / AEP platforms.
        "platforms_supported": ["launch", "gtm", "aep"],
    }


def log_audit_runtime_mode(
    *,
    process: str,
    redis_ping: Optional[bool] = None,
) -> Dict[str, Any]:
    """Emit a single structured startup line for operators."""
    snap = build_audit_runtime_mode_snapshot(process=process, redis_ping=redis_ping)
    ping_label = "skipped"
    if snap["redis_ping"] is True:
        ping_label = "ok"
    elif snap["redis_ping"] is False:
        ping_label = "fail"
    logger.info(
        "AUDIT_RUNTIME_MODE process=%s durable=%s redis_configured=%s "
        "redis_ping=%s celery_broker=%s schedule_api_loop=%s schedule_beat=%s "
        "page_ledger=%s platforms=%s",
        snap["process"],
        "on" if snap["durable_orchestration"] else "off",
        "yes" if snap["redis_url_configured"] else "no",
        ping_label,
        "yes" if snap["celery_broker_configured"] else "no",
        "on" if snap["schedule_api_loop"] else "off",
        "on" if snap["schedule_beat"] else "off",
        snap["page_ledger"],
        ",".join(snap["platforms_supported"]),
    )
    return snap
