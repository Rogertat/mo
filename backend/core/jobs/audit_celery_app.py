"""Dedicated Celery app for durable audit Deep Scan (Phase 4 / E4-S1).

Separate from deploy-recheck ``celery_app`` in ``core.deploy.recheck_tasks``.
Not imported by FastAPI startup by default — operators start workers explicitly::

    celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1

Enable durable orchestration with ``AUDIT_DEEP_DURABLE_ORCHESTRATION=1``.
"""

from __future__ import annotations

from celery import Celery

from core.jobs.audit_task_config import (
    AUDIT_QUEUES,
    audit_broker_url,
    audit_result_backend,
    celery_eager_mode,
    load_audit_task_limits,
)

_limits = load_audit_task_limits()

audit_celery_app = Celery(
    "audit_deep_scan",
    broker=audit_broker_url(),
    backend=audit_result_backend(),
    include=["core.jobs.audit_tasks"],
)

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
        "audit.orchestrate_deep_scan": {"queue": "audit-orchestrator"},
        "audit.discover_urls": {"queue": "audit-discovery"},
        "audit.scan_page": {"queue": "audit-page"},
        "audit.aggregate_scan": {"queue": "audit-aggregate"},
    },
    task_annotations={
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
