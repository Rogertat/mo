"""In-memory job queue wiring (Story 1.9.8)."""
from __future__ import annotations

from typing import Any, List

from core.jobs.queue import InMemoryJobQueue
from core.jobs.types import JOB_HEAL, JOB_TYPE_ORCHESTRATORS
from core.jobs.worker import JobWorker


def test_job_type_orchestrator_map_covers_heal():
    assert JOB_HEAL in JOB_TYPE_ORCHESTRATORS
    assert "HealOrchestrator" in JOB_TYPE_ORCHESTRATORS[JOB_HEAL]


def test_enqueue_worker_calls_stub_orchestrator_and_status_readable():
    queue = InMemoryJobQueue()
    worker = JobWorker(queue=queue)
    calls: List[Any] = []

    def stub_orchestrator(job):
        calls.append(job.payload)
        return {"status": "ok", "platform": job.payload.get("platform")}

    worker.register(JOB_HEAL, stub_orchestrator)

    job_id = queue.enqueue(
        JOB_HEAL,
        {
            "platform": "gtm",
            "heal_rows": [{"row_key": "r1"}],
            "config": {"implementation_id": "impl_test"},
            "implementation_id": "impl_test",
        },
    )

    processed = worker.process_one(timeout=1.0)
    assert processed is not None
    assert processed.job_id == job_id
    assert len(calls) == 1
    assert calls[0]["platform"] == "gtm"

    stored = queue.get_job(job_id)
    assert stored is not None
    assert stored.status == "completed"
    assert stored.result == {"status": "ok", "platform": "gtm"}


def test_worker_marks_failed_when_handler_raises():
    queue = InMemoryJobQueue()
    worker = JobWorker(queue=queue)

    def boom(_job):
        raise RuntimeError("orchestrator down")

    worker.register(JOB_HEAL, boom)
    job_id = queue.enqueue(JOB_HEAL, {"platform": "launch"})
    processed = worker.process_one(timeout=1.0)
    assert processed is not None
    job = queue.get_job(job_id)
    assert job is not None
    assert job.status == "failed"
    assert "orchestrator down" in (job.error or "")


def test_controllers_import_job_queue():
    """Acceptance: controllers reference the in-memory queue helpers."""
    import controllers.autotag_controller as mod

    src = open(mod.__file__, encoding="utf-8").read()
    assert "core.jobs" in src
    assert "enqueue_and_dispatch" in src
