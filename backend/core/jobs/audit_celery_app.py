"""Dedicated Celery app for durable audit Deep Scan (Phase 4 / E4-S1).

Separate from deploy-recheck ``celery_app`` in ``core.deploy.recheck_tasks``.
Not imported by FastAPI startup by default — operators start workers explicitly::

    celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1
    celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info

``backend/.env`` is loaded via ``audit_task_config.load_backend_dotenv`` so
``REDIS_URL`` / durable flags apply without exporting them in the shell.

Enable durable orchestration with ``AUDIT_DEEP_DURABLE_ORCHESTRATION=1``.
Schedule timer: Beat runs ``audit.sweep_due_schedules`` (API loop optional).
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import schedule as celery_schedule
from celery.signals import after_setup_logger, after_setup_task_logger

# Load .env before reading broker / feature flags.
from core.jobs.audit_task_config import (  # noqa: E402
    AUDIT_QUEUES,
    audit_broker_url,
    audit_result_backend,
    audit_watchdog_interval_seconds,
    celery_eager_mode,
    durable_orchestration_enabled,
    load_audit_task_limits,
    load_backend_dotenv,
    schedule_beat_enabled,
    schedule_beat_interval_seconds,
)
from monitoring.logging_config import attach_celery_file_handler  # noqa: E402


TASK_AUDIT_WATCHDOG = "audit.watchdog"
TASK_AUDIT_SWEEP_DUE = "audit.sweep_due_schedules"

load_backend_dotenv()


@after_setup_logger.connect
def _audit_celery_setup_logger(logger, **kwargs):
    """Opt-in file logs under logs/celery/ (ENABLE_CELERY_LOGS, default false)."""
    attach_celery_file_handler(logger)


@after_setup_task_logger.connect
def _audit_celery_setup_task_logger(logger, **kwargs):
    attach_celery_file_handler(logger)

_limits = load_audit_task_limits()

audit_celery_app = Celery(
    "audit_deep_scan",
    broker=audit_broker_url(),
    backend=audit_result_backend(),
    include=["core.jobs.audit_tasks"],
)

_beat_schedule = {}
if schedule_beat_enabled():
    _beat_schedule["audit-sweep-due-schedules"] = {
        "task": TASK_AUDIT_SWEEP_DUE,
        "schedule": celery_schedule(run_every=float(schedule_beat_interval_seconds())),
        "options": {"queue": "audit-orchestrator"},
    }
if durable_orchestration_enabled():
    _beat_schedule["audit-durable-watchdog"] = {
        "task": TASK_AUDIT_WATCHDOG,
        "schedule": celery_schedule(run_every=float(audit_watchdog_interval_seconds())),
        "options": {"queue": "audit-orchestrator"},
    }

audit_celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=_limits.worker_prefetch,
    broker_transport_options={
        "visibility_timeout": _limits.visibility_timeout,
        "queue_order_strategy": "priority",
    },
    task_default_queue=AUDIT_QUEUES[0],
    task_create_missing_queues=True,
    task_routes={
        TASK_AUDIT_SWEEP_DUE: {"queue": "audit-orchestrator"},
        TASK_AUDIT_WATCHDOG: {"queue": "audit-orchestrator"},
        "audit.orchestrate_page_scan": {"queue": "audit-orchestrator"},
        "audit.orchestrate_deep_scan": {"queue": "audit-orchestrator"},
        "audit.discover_urls": {"queue": "audit-discovery"},
        "audit.scan_page": {"queue": "audit-page"},
        "audit.aggregate_scan": {"queue": "audit-aggregate"},
    },
    task_annotations={
        TASK_AUDIT_SWEEP_DUE: {
            "soft_time_limit": 120,
            "time_limit": 180,
        },
        TASK_AUDIT_WATCHDOG: {
            "soft_time_limit": 120,
            "time_limit": 180,
        },
        "audit.orchestrate_page_scan": {
            "soft_time_limit": 120,
            "time_limit": 180,
        },
        "audit.orchestrate_deep_scan": {
            "soft_time_limit": _limits.orchestrator_soft,
            "time_limit": _limits.orchestrator_hard,
        },
        "audit.discover_urls": {
            "soft_time_limit": _limits.discovery_soft,
            "time_limit": _limits.discovery_hard,
        },
        "audit.scan_page": {
            "soft_time_limit": _limits.page_soft,
            "time_limit": _limits.page_hard,
            "max_retries": _limits.page_max_retries,
        },
        "audit.aggregate_scan": {
            "soft_time_limit": _limits.aggregate_soft,
            "time_limit": _limits.aggregate_hard,
        },
    },
    beat_schedule=_beat_schedule,
    task_always_eager=celery_eager_mode(),
    task_eager_propagates=True,
    task_track_started=True,
    result_expires=86400,
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)
