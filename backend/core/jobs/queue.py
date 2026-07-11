"""In-memory job queue (Step 1 stub — no Redis)."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from queue import Queue
from typing import Any, Dict, Optional


@dataclass
class Job:
    job_id: str
    job_type: str
    payload: Dict[str, Any] = field(default_factory=dict)
    status: str = "queued"


class InMemoryJobQueue:
    """Thread-safe in-process queue. Step 1 does not replace existing thread runners."""

    def __init__(self) -> None:
        self._q: Queue[Job] = Queue()
        self._jobs: Dict[str, Job] = {}
        self._lock = threading.Lock()

    def enqueue(self, job_type: str, payload: Optional[Dict[str, Any]] = None) -> str:
        job_id = str(uuid.uuid4())
        job = Job(job_id=job_id, job_type=job_type, payload=dict(payload or {}))
        with self._lock:
            self._jobs[job_id] = job
        self._q.put(job)
        return job_id

    def get(self, timeout: Optional[float] = None) -> Job:
        return self._q.get(timeout=timeout)

    def get_job(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def set_status(self, job_id: str, status: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.status = status


# Process-wide default queue (not wired to routes in Step 1).
default_queue = InMemoryJobQueue()
