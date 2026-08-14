"""Unit tests for Phase 06 Celery worker correlation logging."""

from __future__ import annotations

from unittest.mock import MagicMock


def test_worker_trace_forces_celery_execution_source():
    from core.jobs.audit_worker_trace import WORKER_EXECUTION_SOURCE, worker_trace

    trace = worker_trace(
        audit_session_id="sess-1",
        audit_id=10,
        task_id="celery-abc",
        platform="gtm",
        scan_type="page_scan",
        schedule_id=7,
        trigger="scheduled",
        status="started",
    )
    assert trace["execution_source"] == WORKER_EXECUTION_SOURCE == "Celery"
    assert trace["scan_id"] == "sess-1"
    assert trace["schedule_id"] == 7
    assert trace["task_id"] == "celery-abc"
    assert trace["platform"] == "gtm"


def test_log_task_started_and_page_events(monkeypatch):
    from core.jobs import audit_worker_trace as mod

    events = []

    def _capture(event, trace, level=None):
        events.append((event, dict(trace), level))

    monkeypatch.setattr(mod, "log_audit_trace", _capture)
    monkeypatch.setattr(
        mod,
        "load_audit_worker_meta",
        lambda **kwargs: {
            "schedule_id": 99,
            "project_id": 5,
            "trigger": "scheduled",
            "scan_type": "deep_scan",
            "platform": "launch",
        },
    )

    meta = mod.log_task_started(
        audit_session_id="sess-deep",
        audit_id=42,
        task_id="t-1",
        platforms=["launch"],
        scan_type="deep_scan",
    )
    assert meta["schedule_id"] == 99
    assert events[0][0] == "task_started"
    assert events[0][1]["execution_source"] == "Celery"
    assert events[0][1]["status"] == "started"
    assert events[0][1]["schedule_id"] == 99

    mod.log_page_event(
        "page_started",
        audit_session_id="sess-deep",
        audit_id=42,
        task_id="t-1",
        page_url="https://example.com/a",
        page_status="started",
        platforms=["launch"],
        meta=meta,
    )
    mod.log_page_event(
        "page_failed",
        audit_session_id="sess-deep",
        audit_id=42,
        task_id="t-1",
        page_url="https://example.com/a",
        page_status="failed",
        platforms=["launch"],
        error="boom",
        meta=meta,
    )
    mod.log_page_event(
        "page_completed",
        audit_session_id="sess-deep",
        audit_id=42,
        task_id="t-2",
        page_url="https://example.com/b",
        page_status="passed",
        platforms=["launch"],
        meta=meta,
    )
    names = [e[0] for e in events]
    assert names == [
        "task_started",
        "page_started",
        "page_failed",
        "page_completed",
    ]
    assert events[2][1]["error"] == "boom"
    assert events[2][1]["page_status"] == "failed"
    assert events[3][1]["page_url"] == "https://example.com/b"


def test_log_pipeline_hop_emits_greppable_events(monkeypatch):
    from core.jobs import audit_worker_trace as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace), level)),
    )

    mod.log_pipeline_hop(
        mod.HOP_CLAIM,
        schedule_id=7,
        project_id=3,
        platforms=["launch"],
        scan_type="page_scan",
        trigger="scheduled",
        status="claimed",
        execution_source="scheduler",
        extras={"database_operation": "UPDATE"},
    )
    mod.log_pipeline_hop(
        mod.HOP_ENQUEUE,
        audit_session_id="sess-hop",
        audit_id=42,
        task_id="celery-1",
        platforms=["launch"],
        scan_type="page_scan",
        trigger="scheduled",
        status="queued",
        extras={"queue": "audit-orchestrator", "page_count": 3},
    )
    mod.log_pipeline_hop(
        mod.HOP_LEASE,
        audit_session_id="sess-hop",
        audit_id=42,
        task_id="celery-2",
        page_url="https://example.com/a",
        status="leased",
        extras={"page_id": "p1", "lease_token": "abc123", "attempt": 1},
        meta={"schedule_id": 7, "platform": "launch"},
    )
    mod.log_pipeline_hop(
        mod.HOP_COMPLETE,
        audit_session_id="sess-hop",
        audit_id=42,
        task_id="celery-2",
        page_url="https://example.com/a",
        status="completed",
        extras={"page_id": "p1", "collection_ok": True},
        meta={"schedule_id": 7},
    )
    mod.log_pipeline_hop(
        mod.HOP_AGGREGATE_DISPATCH,
        audit_session_id="sess-hop",
        audit_id=42,
        status="dispatched",
        extras={"queue": "audit-aggregate", "page_count": 3},
    )
    mod.log_pipeline_hop(
        mod.HOP_AGGREGATE,
        audit_session_id="sess-hop",
        audit_id=42,
        task_id="celery-agg",
        status="aggregating",
        extras={"queue": "audit-aggregate"},
    )

    names = [e[0] for e in events]
    assert names == [
        "hop_claim",
        "hop_enqueue",
        "hop_lease",
        "hop_complete",
        "hop_aggregate_dispatch",
        "hop_aggregate",
    ]
    assert events[0][1]["execution_source"] == "scheduler"
    assert events[0][1]["hop"] == "hop_claim"
    assert events[1][1]["queue"] == "audit-orchestrator"
    assert events[1][1]["page_count"] == 3
    assert events[2][1]["page_id"] == "p1"
    assert events[2][1]["lease_token"] == "abc123"
    assert events[3][1]["collection_ok"] is True
    assert events[4][1]["hop"] == "hop_aggregate_dispatch"
    assert events[5][1]["task_id"] == "celery-agg"


def test_platform_scan_result_matrix_and_handoff(monkeypatch):
    from core.jobs import audit_worker_trace as mod

    events = []
    monkeypatch.setattr(
        mod,
        "log_audit_trace",
        lambda event, trace, level=None: events.append((event, dict(trace))),
    )

    for platform in ("launch", "gtm", "aep_websdk"):
        mod.log_platform_scan_result(
            platform=platform,
            status="ok",
            audit_session_id="sess-m",
            audit_id=1,
            task_id="t",
            scan_type="tag_scan",
            summary={
                "parse_status": "ok",
                "rule_count": 2,
                "nested": {"drop": True},
                "body": "<html>nope</html>",
            },
            meta={"schedule_id": 3},
        )

    mod.log_task_finished_handoff(
        audit_session_id="sess-m",
        audit_id=1,
        task_id="t",
        status="aggregating",
        platforms=["gtm"],
        meta={"schedule_id": 3, "scan_type": "page_scan"},
    )
    mod.log_task_finished_handoff(
        audit_session_id="sess-m",
        audit_id=1,
        task_id="t",
        status="failed",
        error="tag_scan_failed",
        platforms=["aep_websdk"],
        meta={"schedule_id": 3},
    )

    platform_events = [e for e in events if e[0] == "platform_scan_result"]
    assert len(platform_events) == 3
    assert {e[1]["platform"] for e in platform_events} == {
        "launch",
        "gtm",
        "aep_websdk",
    }
    # Nested / HTML payloads must not leak into summary.
    for _, trace in platform_events:
        assert "nested" not in (trace.get("summary") or {})
        assert "body" not in (trace.get("summary") or {})
        assert trace["execution_source"] == "Celery"

    handoffs = [e for e in events if e[0] == "task_finished_handoff"]
    assert handoffs[0][1]["status"] == "aggregating"
    assert handoffs[1][1]["status"] == "failed"
    assert handoffs[1][1]["error"] == "tag_scan_failed"


def test_preserve_correlation_keys_restores_dropped_fields():
    from core.jobs.audit_worker_trace import preserve_correlation_keys

    previous = {
        "schedule_id": 11,
        "celery_task_id": "abc",
        "enqueue_trigger": "scheduled",
        "scan_type": "deep_scan",
        "platforms": ["gtm"],
        "durable_orchestration": True,
        "scheduled": True,
    }
    technical = {"durable_phase": "SCANNING_PAGES", "scan_type": "deep_scan"}
    restored = preserve_correlation_keys(technical, previous)
    assert restored["schedule_id"] == 11
    assert restored["celery_task_id"] == "abc"
    assert restored["enqueue_trigger"] == "scheduled"
    assert restored["platforms"] == ["gtm"]
    assert restored["durable_phase"] == "SCANNING_PAGES"


def test_collection_failure_persists_and_continues(monkeypatch):
    """Partial page failure is recorded; siblings continue via top-up / aggregate."""
    from core.jobs import audit_tasks as tasks

    persisted = []
    top_ups = []
    aggregates = []

    class _Ledger:
        def defer_to_end(self, page_id, lease_token=None, reason=None):
            return True

        def fail(self, *args, **kwargs):
            raise AssertionError("should defer first failure, not terminal-fail")

    monkeypatch.setattr(
        tasks,
        "_persist_page_result_to_db",
        lambda **kwargs: persisted.append(kwargs),
    )
    monkeypatch.setattr(
        tasks,
        "_top_up_page_dispatches",
        lambda *args, **kwargs: top_ups.append(kwargs) or {},
    )
    monkeypatch.setattr(
        tasks,
        "_dispatch_aggregate_if_drained",
        lambda *args, **kwargs: aggregates.append(kwargs) or False,
    )
    monkeypatch.setattr(tasks, "_defer_attempt_limit", lambda: 1)
    monkeypatch.setattr(
        tasks,
        "format_page_collection_error",
        lambda exc: str(exc),
    )

    events = []
    monkeypatch.setattr(
        "core.jobs.audit_worker_trace.log_audit_trace",
        lambda event, trace, level=None: events.append(event),
    )

    self = MagicMock()
    self.request.id = "task-page-1"
    out = tasks._handle_collection_failure(
        self=self,
        ledger=_Ledger(),
        audit_session_id="sess-partial",
        audit_id=77,
        page_id="p1",
        url="https://example.com/fail",
        attempt=1,
        token="tok",
        exc=RuntimeError("cdp_timeout"),
        platforms=["aep_websdk"],
        interaction_scope=None,
        meta={"schedule_id": 5, "scan_type": "page_scan"},
    )
    assert out["deferred"] is True
    assert out["reason"] == "collection_deferred"
    assert persisted and persisted[0]["status"] == "failed"
    assert top_ups, "remaining pages should continue via top-up"
    assert "page_failed" in events


def test_summarize_helpers_are_compact():
    from core.jobs.audit_worker_trace import (
        summarize_page_collection,
        summarize_tag_parse,
    )

    page = summarize_page_collection(
        {
            "ok": True,
            "mode": "stub_no_browser",
            "scenario_count": 3,
            "passed_count": 2,
            "failed_count": 1,
            "scenarios": [{"huge": True}],
        }
    )
    assert "scenarios" not in page
    assert page["scenario_count"] == 3

    class _Parse:
        parse_status = "ok"
        rule_details = [1, 2]
        tags = [1]
        event_markers = []
        deployment_pattern = "standalone"

    launch = summarize_tag_parse(platform="launch", launch_parse=_Parse())
    gtm = summarize_tag_parse(platform="gtm", gtm_parse=_Parse())
    aep = summarize_tag_parse(platform="aep", aep_parse=_Parse())
    assert launch["rule_count"] == 2
    assert gtm["tag_count"] == 1
    assert aep["deployment_pattern"] == "standalone"
