"""Job worker — dispatches in-memory queue jobs to orchestrators.

HEAL is wired to ``HealOrchestrator`` for production routes. Progress is
published via ``core.realtime.websocket_manager`` (no Redis).
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable, Dict, Optional

from fastapi import BackgroundTasks

from core.jobs.queue import InMemoryJobQueue, Job, default_queue
from core.jobs.types import JOB_HEAL, JOB_PROOF, JOB_TYPES

logger = logging.getLogger(__name__)


def _notify_job_progress(job: Job, status: str, **extra: Any) -> None:
    try:
        from core.realtime.websocket_manager import websocket_manager

        session_key = str(
            job.payload.get("implementation_id")
            or job.payload.get("audit_session_id")
            or job.job_id
        )
        websocket_manager.notify_broadcast(
            session_key,
            {
                "type": "job_progress",
                "job_id": job.job_id,
                "job_type": job.job_type,
                "status": status,
                **extra,
            },
        )
    except Exception as exc:  # pragma: no cover - never break the worker
        logger.debug("Job progress notify skipped: %s", exc)


def handle_heal_job(job: Job) -> Any:
    """Default HEAL handler — delegates to HealOrchestrator.start_heal."""
    from core.heal.orchestrator import HealOrchestrator

    platform = job.payload.get("platform") or "launch"
    heal_rows = job.payload.get("heal_rows")
    config = dict(job.payload.get("config") or {})
    bound = job.payload.get("deploy_request_bound")

    def _run() -> Any:
        return HealOrchestrator().start_heal(
            platform=platform,
            heal_rows=heal_rows,
            config=config,
        )

    if bound:
        from core.governance.deploy_authz import run_deploy_request_bound_task

        return run_deploy_request_bound_task(
            bound["deploy_request_id"],
            bound["implementation_id"],
            bound["config_id"],
            _run,
        )
    return _run()


def handle_proof_job(job: Job) -> Any:
    """PROOF handler — delegates to the canonical proof orchestrator."""
    from core.heal.launch.core.status_logging import log_heal_proof_job_result
    from core.proof.orchestrator import run_proof_sync
    from core.proof.scheduler import proof_request_from_payload

    request = proof_request_from_payload(dict(job.payload or {}))
    result = run_proof_sync(request)
    result_dict = result.to_dict()
    log_heal_proof_job_result(
        job_id=job.job_id,
        project_id=request.project_id,
        config_id=request.config_id,
        implementation_id=request.implementation_id,
        heal_url=request.heal_url,
        verification_status=result.verification_status,
        driver_result=result.driver_result,
    )
    return result_dict


class JobWorker:
    """Dispatcher over ``InMemoryJobQueue``."""

    def __init__(
        self,
        queue: Optional[InMemoryJobQueue] = None,
        handlers: Optional[Dict[str, Callable[[Job], Any]]] = None,
    ) -> None:
        self.queue = queue or default_queue
        self.handlers = handlers or {}

    def register(self, job_type: str, handler: Callable[[Job], Any]) -> None:
        if job_type not in JOB_TYPES:
            raise ValueError(f"Unknown job type: {job_type}")
        self.handlers[job_type] = handler

    def ensure_default_handlers(self) -> None:
        if JOB_HEAL not in self.handlers:
            self.register(JOB_HEAL, handle_heal_job)
        if JOB_PROOF not in self.handlers:
            self.register(JOB_PROOF, handle_proof_job)

    def process_one(self, timeout: Optional[float] = None) -> Optional[Job]:
        job = self.queue.try_get(timeout=timeout)
        if job is None:
            return None

        self.queue.set_status(job.job_id, "running")
        _notify_job_progress(job, "running")

        handler = self.handlers.get(job.job_type)
        if handler is None:
            self.queue.set_status(job.job_id, "skipped")
            _notify_job_progress(job, "skipped")
            return job

        try:
            result = handler(job)
            self.queue.set_status(job.job_id, "completed", result=result)
            _notify_job_progress(job, "completed")
        except Exception as exc:
            logger.exception("Job %s (%s) failed", job.job_id, job.job_type)
            self.queue.set_status(job.job_id, "failed", error=str(exc))
            _notify_job_progress(job, "failed", error=str(exc))
        return job


default_worker = JobWorker()


def enqueue_and_dispatch(
    job_type: str,
    payload: Optional[Dict[str, Any]] = None,
    *,
    background_tasks: Optional[BackgroundTasks] = None,
    worker: Optional[JobWorker] = None,
    queue: Optional[InMemoryJobQueue] = None,
) -> str:
    """Enqueue a job and schedule one worker tick (API response shape unchanged)."""
    q = queue or default_queue
    w = worker or default_worker
    w.ensure_default_handlers()
    job_id = q.enqueue(job_type, payload)

    def _tick() -> None:
        w.process_one(timeout=1.0)

    if background_tasks is not None:
        background_tasks.add_task(_tick)
    else:
        threading.Thread(target=_tick, daemon=True).start()
    return job_id
