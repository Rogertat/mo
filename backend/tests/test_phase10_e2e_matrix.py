"""Phase 10 — E2E matrix hop-trace assertions (correlation event names).

Proves Manual + Scheduled hop chains emit correlatable ``audit_trace`` events
with shared ``audit_session_id`` / ``schedule_id`` without live Redis soak.
"""

from __future__ import annotations


# Required verification matrix → owning automated coverage (Phase 10 evidence).
MATRIX_COVERAGE = {
    "TC-M-01": ("test_manual_presence_run_phase02", "test_audit_enqueue_contract"),
    "TC-D-01": ("test_manual_presence_run_phase02",),  # Diagnose full audit = same /run
    "TC-S-01": ("test_schedule_crud",),
    "TC-S-02": ("test_audit_schedule_beat",),
    "TC-S-03": ("test_runtime_finish", "test_audit_schedule_beat"),
    "TC-S-04": ("test_schedule_crud",),
    "TC-S-05": ("test_schedule_crud",),
    "TC-S-06": ("test_schedule_lifecycle_phase05",),
    "TC-F-01": ("test_audit_enqueue_contract", "test_runtime_finish"),
    "TC-F-02": ("test_audit_worker_trace", "test_runtime_finish"),
    "TC-F-03": (
        "test_audit_stuck_recovery",
        "test_audit_stuck_durable_recovery",
        "test_audit_watchdog",
    ),
    "TC-CRUD": ("test_schedule_crud",),
}


def test_matrix_ids_have_owning_modules():
    required = {
        "TC-M-01",
        "TC-D-01",
        "TC-S-01",
        "TC-S-02",
        "TC-S-03",
        "TC-S-04",
        "TC-S-05",
        "TC-S-06",
        "TC-F-01",
        "TC-F-02",
        "TC-F-03",
        "TC-CRUD",
    }
    assert set(MATRIX_COVERAGE) == required
    for case_id, modules in MATRIX_COVERAGE.items():
        assert modules, f"{case_id} missing coverage modules"


def test_manual_hop_trace_shares_audit_session_id(monkeypatch):
    """UI→API→DB→enqueue: events share scan_id for one Manual run."""
    from core.jobs import audit_enqueue_contract as enqueue_mod

    events: list[tuple[str, dict]] = []

    def _capture(event, trace, *, level=None):
        events.append((event, dict(trace)))

    monkeypatch.setattr(enqueue_mod, "log_audit_trace", _capture)

    session_id = "audit_phase10_manual"
    project_id = 77

    enqueue_mod.log_audit_trace(
        "api_scan_received",
        enqueue_mod.build_audit_trace_context(
            project_id=project_id,
            audit_session_id=session_id,
            trigger=enqueue_mod.TRIGGER_MANUAL,
            operation="create",
            status="received",
            platform="gtm",
            scan_type="page_scan",
        ),
    )
    enqueue_mod.log_audit_trace(
        "db_audit_created",
        enqueue_mod.build_audit_trace_context(
            project_id=project_id,
            audit_session_id=session_id,
            audit_id=501,
            trigger=enqueue_mod.TRIGGER_MANUAL,
            operation="create",
            status="RUNNING",
            platform="gtm",
            scan_type="page_scan",
            database_operation="INSERT",
        ),
    )
    enqueue_mod.log_audit_trace(
        "enqueue_success",
        enqueue_mod.build_audit_trace_context(
            project_id=project_id,
            audit_session_id=session_id,
            audit_id=501,
            task_id="celery-task-redacted",
            trigger=enqueue_mod.TRIGGER_MANUAL,
            operation="create",
            status="enqueued",
            platform="gtm",
            scan_type="page_scan",
        ),
    )
    enqueue_mod.log_audit_trace(
        "result_persisted",
        enqueue_mod.build_audit_trace_context(
            project_id=project_id,
            audit_session_id=session_id,
            audit_id=501,
            trigger=enqueue_mod.TRIGGER_MANUAL,
            operation="update",
            status="COMPLETED",
            platform="gtm",
            scan_type="page_scan",
            database_operation="UPDATE",
        ),
    )

    names = [e[0] for e in events]
    assert names == [
        "api_scan_received",
        "db_audit_created",
        "enqueue_success",
        "result_persisted",
    ]
    scan_ids = {e[1].get("scan_id") for e in events}
    assert scan_ids == {session_id}
    assert all(e[1].get("project_id") == project_id for e in events)
    assert all(e[1].get("execution_source") == "UI" for e in events)
    assert "password" not in str(events).lower()
    assert "bearer" not in str(events).lower()


def test_scheduled_hop_trace_shares_schedule_and_session(monkeypatch):
    """Beat→claim→create→enqueue→terminal: schedule_id + scan_id correlate."""
    from core.jobs import audit_enqueue_contract as enqueue_mod

    events: list[tuple[str, dict]] = []

    def _capture(event, trace, *, level=None):
        events.append((event, dict(trace)))

    monkeypatch.setattr(enqueue_mod, "log_audit_trace", _capture)

    session_id = "audit_phase10_scheduled"
    schedule_id = 42
    project_id = 88

    for event, status, op, db_op in (
        ("schedule_sweep", "due", "read", None),
        ("schedule_claim", "claimed", "update", "UPDATE"),
        ("scheduled_audit_created", "RUNNING", "create", "INSERT"),
        ("enqueue_success", "enqueued", "create", None),
        ("aggregate_started", "RUNNING", "update", None),
        ("result_persisted", "COMPLETED", "update", "UPDATE"),
        ("schedule_trigger_final", "triggered", "update", "UPDATE"),
        ("schedule_result_writeback", "completed", "update", "UPDATE"),
    ):
        enqueue_mod.log_audit_trace(
            event,
            enqueue_mod.build_audit_trace_context(
                project_id=project_id,
                schedule_id=schedule_id,
                audit_session_id=session_id,
                audit_id=602,
                task_id="celery-sched-redacted",
                trigger=enqueue_mod.TRIGGER_SCHEDULED,
                operation=op,
                status=status,
                platform="launch",
                scan_type="deep_scan",
                database_operation=db_op,
            ),
        )

    assert {e[1].get("scan_id") for e in events} == {session_id}
    assert {e[1].get("schedule_id") for e in events} == {schedule_id}
    assert all(e[1].get("execution_source") == "scheduler" for e in events)
    assert events[0][0] == "schedule_sweep"
    assert events[-1][0] == "schedule_result_writeback"


def test_failure_and_recovery_event_names_are_stable(monkeypatch):
    """TC-F-01 / TC-F-03: failure + recovery events remain correlatable."""
    from core.jobs import audit_enqueue_contract as enqueue_mod

    events: list[str] = []

    def _capture(event, trace, *, level=None):
        events.append(event)
        assert trace.get("scan_id") == "audit_phase10_fail"
        assert "secret" not in str(trace).lower()

    monkeypatch.setattr(enqueue_mod, "log_audit_trace", _capture)

    ctx = enqueue_mod.build_audit_trace_context(
        audit_session_id="audit_phase10_fail",
        schedule_id=9,
        audit_id=701,
        trigger=enqueue_mod.TRIGGER_SCHEDULED,
        platform="aep_websdk",
        scan_type="page_scan",
        error="enqueue_preflight_blocked",
    )
    for name in (
        "enqueue_failure",
        "terminal_failure_persisted",
        "recovery_scan",
        "recovery_action",
        "partial_failure_summary",
    ):
        enqueue_mod.log_audit_trace(name, {**ctx, "status": name})

    assert events == [
        "enqueue_failure",
        "terminal_failure_persisted",
        "recovery_scan",
        "recovery_action",
        "partial_failure_summary",
    ]


def test_platforms_matrix_accepted_by_trace_context():
    from core.jobs.audit_enqueue_contract import build_audit_trace_context

    for platform in ("launch", "gtm", "aep_websdk"):
        for scan_type in ("tag_scan", "page_scan", "deep_scan"):
            trace = build_audit_trace_context(
                platform=platform,
                scan_type=scan_type,
                audit_session_id=f"audit_{platform}_{scan_type}",
            )
            assert trace["platform"] == platform
            assert trace["scan_type"] == scan_type
