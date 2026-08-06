"""Audit Celery worker health helpers (Phase 4 / E4-S1)."""

from __future__ import annotations

import logging
from typing import Any, Dict

from core.jobs.audit_task_config import (
    AUDIT_QUEUES,
    audit_broker_url,
    durable_orchestration_enabled,
    load_audit_task_limits,
    load_backend_dotenv,
    resolve_optional_redis_url,
    schedule_beat_enabled,
)

logger = logging.getLogger(__name__)


def audit_worker_health() -> Dict[str, Any]:
    """Return a health snapshot operators can print from the worker process."""
    load_backend_dotenv()
    limits = load_audit_task_limits()
    redis_url = resolve_optional_redis_url()
    broker = audit_broker_url()
    broker_ok = False
    broker_error = ""
    if redis_url or broker:
        try:
            import redis

            client = redis.from_url(
                redis_url or broker, socket_connect_timeout=2, protocol=2
            )
            broker_ok = bool(client.ping())
        except Exception as exc:
            broker_error = str(exc)
            logger.warning("Redis/Celery broker ping failed: %s", exc)
    return {
        "app": "audit_deep_scan",
        "durable_orchestration_enabled": durable_orchestration_enabled(),
        "schedule_beat_enabled": schedule_beat_enabled(),
        "broker_url": broker,
        "broker_url_configured": bool(broker),
        "broker_reachable": broker_ok,
        "broker_error": broker_error,
        "queues": list(AUDIT_QUEUES),
        "limits": {
            "page_soft": limits.page_soft,
            "page_hard": limits.page_hard,
            "page_max_retries": limits.page_max_retries,
            "per_domain_concurrency": limits.per_domain_concurrency,
            "worker_prefetch": limits.worker_prefetch,
            "visibility_timeout": limits.visibility_timeout,
        },
        "status": "ok" if (not durable_orchestration_enabled() or broker_ok) else "degraded",
    }


def print_audit_worker_health() -> None:
    import json

    print(json.dumps(audit_worker_health(), indent=2))


if __name__ == "__main__":
    print_audit_worker_health()
