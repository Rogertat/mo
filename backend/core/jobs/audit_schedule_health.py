"""Detect missing schedule timers / Celery Beat+worker when schedules need them.

Operators need exactly one working schedule timer:

- FastAPI-only: ``AUDIT_SCHEDULE_API_LOOP_ENABLED=1`` (see
  ``OPERATOR_FASTAPI_ONLY_AUDITS.md`` next to ``run-backend.bat``).
- Celery path: ``AUDIT_SCHEDULE_BEAT_ENABLED=1`` plus Beat + worker on
  ``audit-orchestrator``.

Both timers off is always a hard misconfiguration (``no_schedule_timer``).
When the API loop is off, this module also probes Beat heartbeat and workers.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

_MONITOR_POLL_SECONDS = 60
_last_logged_issues: Optional[frozenset[str]] = None


def count_active_schedules_sync() -> int:
    from database import engine
    from sqlmodel import Session

    from db.query.audit_queries import count_active_audit_schedules

    with Session(engine) as session:
        return count_active_audit_schedules(session)


def ping_audit_celery_workers(timeout: float = 2.0) -> Dict[str, Any]:
    try:
        from core.jobs.audit_celery_app import audit_celery_app

        inspector = audit_celery_app.control.inspect(timeout=timeout)
        if inspector is None:
            return {"ok": False, "workers": [], "error": "inspect_unavailable"}
        ping = inspector.ping() or {}
        workers = sorted(ping.keys())
        return {"ok": bool(workers), "workers": workers, "ping": ping}
    except Exception as exc:
        return {"ok": False, "workers": [], "error": str(exc)}


def orchestrator_queue_depth() -> int:
    try:
        from core.jobs.audit_celery_app import audit_celery_app
        from core.jobs.audit_task_config import QUEUE_ORCHESTRATOR

        with audit_celery_app.connection_or_acquire() as conn:
            bound = conn.default_channel.queue_declare(
                queue=QUEUE_ORCHESTRATOR,
                passive=True,
            )
            return int(bound.message_count)
    except Exception:
        return -1


def _stale_sweep_threshold_seconds() -> float:
    from core.jobs.audit_task_config import schedule_beat_interval_seconds

    return float(max(90, schedule_beat_interval_seconds() * 2 + 30))


def assess_schedule_runtime_health() -> Dict[str, Any]:
    """Return a health snapshot for scheduled-audit runtime dependencies."""
    from core.jobs.audit_task_config import (
        audit_broker_url,
        durable_orchestration_enabled,
        read_schedule_sweep_heartbeat_age_seconds,
        resolve_optional_redis_url,
        schedule_api_loop_enabled,
        schedule_beat_enabled,
        schedule_beat_interval_seconds,
    )

    api_loop = schedule_api_loop_enabled()
    beat_enabled = schedule_beat_enabled()
    active_schedules = count_active_schedules_sync()
    sweep_age = read_schedule_sweep_heartbeat_age_seconds()
    queue_depth = orchestrator_queue_depth()
    worker_ping = ping_audit_celery_workers()
    stale_threshold = _stale_sweep_threshold_seconds()

    issues: List[str] = []
    # Both timers off = fail loud (misconfig even with zero active schedules).
    if not api_loop and not beat_enabled:
        issues.append("no_schedule_timer")
    elif active_schedules > 0 and not api_loop:
        if sweep_age is None:
            issues.append("beat_not_running")
        elif sweep_age > stale_threshold:
            issues.append("beat_stale")
        if not worker_ping.get("ok"):
            issues.append("worker_not_running")
        if queue_depth > 0 and not worker_ping.get("ok"):
            issues.append("orchestrator_queue_backlog")

    status = "ok"
    if issues:
        status = "error"
    elif active_schedules > 0 and not api_loop:
        status = "ok_external_celery"
    elif api_loop:
        status = "ok_api_loop"

    return {
        "status": status,
        "issues": issues,
        "active_schedules": active_schedules,
        "api_loop_enabled": api_loop,
        "beat_enabled": beat_enabled,
        "beat_interval_seconds": schedule_beat_interval_seconds(),
        "durable_orchestration_enabled": durable_orchestration_enabled(),
        "sweep_heartbeat_age_seconds": sweep_age,
        "sweep_stale_threshold_seconds": stale_threshold,
        "orchestrator_queue_depth": queue_depth,
        "celery_workers": worker_ping.get("workers") or [],
        "celery_worker_ping_ok": bool(worker_ping.get("ok")),
        "celery_worker_ping_error": worker_ping.get("error"),
        "broker_url": audit_broker_url(),
        "redis_configured": bool(resolve_optional_redis_url()),
    }


def _issue_message(issue: str, report: Dict[str, Any]) -> str:
    active = report.get("active_schedules", 0)
    if issue == "no_schedule_timer":
        return (
            f"AUDIT_SCHEDULE_RUNTIME_ERROR code=no_schedule_timer active_schedules={active} — "
            "Both schedule timers are off (AUDIT_SCHEDULE_API_LOOP_ENABLED=0 and "
            "AUDIT_SCHEDULE_BEAT_ENABLED=0). Scheduled audits will never fire. "
            "FastAPI-only: set AUDIT_SCHEDULE_API_LOOP_ENABLED=1 "
            "(see OPERATOR_FASTAPI_ONLY_AUDITS.md / run-backend-fastapi-only.bat). "
            "Or enable Beat and run run-audit-beat.bat + run-audit-worker.bat."
        )
    if issue == "beat_not_running":
        return (
            f"AUDIT_SCHEDULE_RUNTIME_ERROR code=beat_not_running active_schedules={active} "
            f"beat_interval_s={report.get('beat_interval_seconds')} — "
            "No Celery Beat sweep heartbeat in Redis. Start run-audit-beat.bat "
            "(audit.sweep_due_schedules on audit-orchestrator)."
        )
    if issue == "beat_stale":
        age = report.get("sweep_heartbeat_age_seconds")
        threshold = report.get("sweep_stale_threshold_seconds")
        return (
            f"AUDIT_SCHEDULE_RUNTIME_ERROR code=beat_stale active_schedules={active} "
            f"last_sweep_age_s={age} stale_threshold_s={threshold} — "
            "Celery Beat heartbeat is stale. Ensure run-audit-beat.bat is running."
        )
    if issue == "worker_not_running":
        err = report.get("celery_worker_ping_error") or "no_workers_responded"
        return (
            f"AUDIT_SCHEDULE_RUNTIME_ERROR code=worker_not_running active_schedules={active} "
            f"ping_error={err} — "
            "No audit Celery worker responded. Start run-audit-worker.bat "
            "(queues: audit-orchestrator, audit-discovery, audit-page, audit-aggregate)."
        )
    if issue == "orchestrator_queue_backlog":
        depth = report.get("orchestrator_queue_depth")
        return (
            f"AUDIT_SCHEDULE_RUNTIME_ERROR code=orchestrator_queue_backlog active_schedules={active} "
            f"queue_depth={depth} — "
            "Tasks are queued on audit-orchestrator but no worker is consuming them."
        )
    return f"AUDIT_SCHEDULE_RUNTIME_ERROR code={issue} active_schedules={active}"


def log_schedule_runtime_health(*, force: bool = False) -> Dict[str, Any]:
    """Log errors when external Celery is required but missing; de-duplicate repeats."""
    global _last_logged_issues

    report = assess_schedule_runtime_health()
    issues: Set[str] = set(report.get("issues") or [])
    issue_frozen = frozenset(issues)

    if issues:
        if force or issue_frozen != _last_logged_issues:
            for issue in sorted(issues):
                logger.error(_issue_message(issue, report))
            hint = (
                "AUDIT_SCHEDULE_RUNTIME_HINT FastAPI-only: OPERATOR_FASTAPI_ONLY_AUDITS.md "
                "or run-backend-fastapi-only.bat (API loop on, Beat off, durable off). "
                "Celery path: backend/core/jobs/README.md — run-audit-worker.bat + "
                "run-audit-beat.bat while API loop is disabled."
            )
            logger.error(hint)
        _last_logged_issues = issue_frozen
    else:
        if _last_logged_issues:
            logger.info(
                "AUDIT_SCHEDULE_RUNTIME_OK active_schedules=%s mode=%s celery_workers=%s",
                report.get("active_schedules"),
                report.get("status"),
                report.get("celery_workers"),
            )
        elif force and report.get("active_schedules", 0) == 0:
            logger.info(
                "AUDIT_SCHEDULE_RUNTIME_OK no active schedules (external Celery not required yet)"
            )
        elif force and report.get("api_loop_enabled"):
            logger.info(
                "AUDIT_SCHEDULE_RUNTIME_OK API schedule loop enabled — "
                "in-process scheduler will fire due schedules"
            )
        _last_logged_issues = None

    return report


async def schedule_runtime_monitor_loop(stop_event: asyncio.Event) -> None:
    """Periodic health probe when schedules depend on Celery Beat/worker."""
    logger.info("Audit schedule runtime monitor started (poll=%ss)", _MONITOR_POLL_SECONDS)
    while not stop_event.is_set():
        try:
            await asyncio.to_thread(log_schedule_runtime_health)
        except Exception as exc:
            logger.exception("Audit schedule runtime monitor failed: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=_MONITOR_POLL_SECONDS)
        except asyncio.TimeoutError:
            continue
    logger.info("Audit schedule runtime monitor stopped")
