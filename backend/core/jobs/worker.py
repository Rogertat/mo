"""Job worker stub — Step 1 delegates to existing in-process behavior.

Wiring to audit/scan/heal orchestrators happens in later steps; this module
exists so ``core.jobs`` matches the target layout without changing runtime.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from core.jobs.queue import InMemoryJobQueue, Job, default_queue
from core.jobs.types import JOB_TYPES


class JobWorker:
    """Optional dispatcher; not started by default in Step 1."""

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

    def process_one(self, timeout: Optional[float] = None) -> Optional[Job]:
        job = self.queue.get(timeout=timeout)
        self.queue.set_status(job.job_id, "running")
        handler = self.handlers.get(job.job_type)
        if handler is None:
            self.queue.set_status(job.job_id, "skipped")
            return job
        handler(job)
        self.queue.set_status(job.job_id, "completed")
        return job
