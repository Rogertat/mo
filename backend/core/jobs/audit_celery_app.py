"""Dedicated Celery app for durable audit Deep Scan (Phase 4 / E4-S1).

Separate from deploy-recheck ``celery_app`` in ``core.deploy.recheck_tasks``.
Not imported by FastAPI startup by default — operators start workers via
``run-audit-worker.bat`` (control / discovery / page processes) + Beat::

    celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-aggregate -l info -c 1 -n audit-control@%h
    celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-discovery -l info -c 1 -n audit-discovery@%h
    celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info -c 1 -n audit-page-1@%h
    celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info

``backend/.env`` is loaded via ``audit_task_config.load_backend_dotenv`` so
``REDIS_URL`` / durable flags apply without exporting them in the shell.

Enable durable orchestration with ``AUDIT_DEEP_DURABLE_ORCHESTRATION=1``.
Schedule timer: Beat runs ``audit.sweep_due_schedules`` only when
``AUDIT_SCHEDULE_BEAT_ENABLED=1`` (API loop optional).
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import schedule as celery_schedule
from celery.signals import (
    after_setup_logger,
    after_setup_task_logger,
    beat_init,
    worker_ready,
)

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
from util.utc_time import ensure_process_utc  # noqa: E402

ensure_process_utc()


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


@worker_ready.connect
def _audit_celery_log_runtime_mode_worker(**kwargs):
    import logging

    try:
        from core.jobs.audit_runtime_mode import (
            PROCESS_CELERY_WORKER,
            log_audit_runtime_mode,
        )

        log_audit_runtime_mode(process=PROCESS_CELERY_WORKER)
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "AUDIT_RUNTIME_MODE worker log failed: %s", exc
        )


@beat_init.connect
def _audit_celery_log_runtime_mode_beat(sender=None, **kwargs):
    import logging

    log = logging.getLogger(__name__)
    try:
        from core.jobs.audit_runtime_mode import (
            PROCESS_CELERY_BEAT,
            log_audit_runtime_mode,
        )

        log_audit_runtime_mode(process=PROCESS_CELERY_BEAT)
    except Exception as exc:
        log.warning("AUDIT_RUNTIME_MODE beat log failed: %s", exc)

    # PersistentScheduler may keep obsolete entries from celerybeat-schedule.*
    # after AUDIT_SCHEDULE_BEAT_ENABLED flips to 0 — purge so control is not
    # flooded with no-op audit.sweep_due_schedules.
    try:
        purge_stale_beat_schedule_entries(sender)
    except Exception as exc:
        log.warning("Beat stale-schedule purge failed: %s", exc)

    # Explicitly drop the sweep entry by name when the flag is off (covers
    # rename/merge edge cases where wanted-set purge alone is not enough).
    if not schedule_beat_enabled():
        try:
            sched = getattr(sender, "scheduler", None)
            live = dict(getattr(sched, "schedule", None) or {}) if sched else {}
            if "audit-sweep-due-schedules" in live:
                purge_stale_beat_schedule_entries(
                    sender,
                    wanted_names=set(live) - {"audit-sweep-due-schedules"},
                )
        except Exception as exc:
            log.warning("Beat sweep-disable purge failed: %s", exc)


def purge_stale_beat_schedule_entries(
    sender=None,
    *,
    wanted_names: set[str] | None = None,
) -> list[str]:
    """Drop Beat entries that are no longer in ``conf.beat_schedule``.

    Returns the list of removed entry names (empty if nothing to purge).
    ``wanted_names`` is for tests; production uses ``audit_celery_app.conf``.
    """
    import logging

    log = logging.getLogger(__name__)
    removed: list[str] = []
    sched = getattr(sender, "scheduler", None)
    if sched is None:
        return removed
    live = dict(getattr(sched, "schedule", None) or {})
    if wanted_names is None:
        wanted = set(getattr(audit_celery_app.conf, "beat_schedule", None) or {})
    else:
        wanted = set(wanted_names)
    for name in list(live):
        if name in wanted:
            continue
        live.pop(name, None)
        removed.append(name)
    if not removed:
        return removed
    try:
        sched.schedule = live
    except Exception:
        for name in removed:
            try:
                sched.schedule.pop(name, None)
            except Exception:
                pass
    if hasattr(sched, "sync"):
        try:
            sched.sync()
        except Exception as exc:
            log.warning("Beat schedule sync after purge failed: %s", exc)
    log.warning(
        "Purged stale Celery Beat entries %s (not in conf.beat_schedule). "
        "If floods persist, delete backend/celerybeat-schedule.* and restart Beat.",
        removed,
    )
    return removed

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
    # Logging already uses handlers; redirecting stdout/stderr makes print() and
    # StreamHandler INFO lines appear as celery.redirected WARNING noise.
    worker_redirect_stdouts=False,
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
        "audit.orchestrate_tag_scan": {"queue": "audit-orchestrator"},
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
        "audit.orchestrate_tag_scan": {
            "soft_time_limit": 600,
            "time_limit": 900,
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
