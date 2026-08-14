"""Celery task for the scheduled post-deploy re-check (WBS 3.6).

Thin wrapper: the task delegates to ``deploy_scheduler.execute_scheduled_recheck_run``
(gated default-OFF). This module is intentionally NOT imported by ``main.py`` — the
FastAPI app never creates a Celery app or starts a worker/beat. An operator runs it
explicitly, e.g.::

    celery -A services.deploy_recheck_tasks worker -l info
    celery -A services.deploy_recheck_tasks beat   -l info   # periodic trigger

and enables it with ``SCHEDULED_RECHECK_ENABLED=true``. Nothing fires automatically.
"""

from __future__ import annotations

import os

from celery import Celery

from env_defaults import env_scheduled_recheck_interval_seconds
from core.governance.deploy_scheduler import execute_scheduled_recheck_run

_BROKER = (
    os.getenv("CELERY_BROKER_URL")
    or os.getenv("REDIS_URL")
    or "redis://localhost:6379/0"
)

celery_app = Celery("deploy_rechecks", broker=_BROKER, backend=_BROKER)
celery_app.conf.worker_redirect_stdouts = False

SCHEDULED_RECHECK_TASK = "deploy.scheduled_recheck"


@celery_app.task(name=SCHEDULED_RECHECK_TASK)
def scheduled_recheck_task():
    """Run one scheduled re-check sweep (no-op unless SCHEDULED_RECHECK_ENABLED)."""
    return execute_scheduled_recheck_run()


# Periodic trigger — only active when a beat process runs AND the feature flag is on.
celery_app.conf.beat_schedule = {
    "deploy-scheduled-recheck": {
        "task": SCHEDULED_RECHECK_TASK,
        "schedule": float(env_scheduled_recheck_interval_seconds()),
    }
}
