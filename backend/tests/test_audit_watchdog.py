"""Phase 13 — durable watchdog: redispatch, aggregate, deadline, domain retry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.page_ledger import (
    clear_page_ledger,
    get_page_ledger,
)
from core.jobs.audit_watchdog import (
    _platforms_from_audit,
    _snapshot_audit_for_watchdog,
    abort_if_no_page_worker,
    check_orchestrate_task_failure,
    enforce_run_deadline,
    maybe_dispatch_aggregate,
    redispatch_queued_pages,
    run_watchdog_once,
)


@pytest.fixture(autouse=True)
def _memory_ledger(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    monkeypatch.delenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", raising=False)
    clear_page_ledger("wd-sess")
    yield
    clear_page_ledger("wd-sess")


@pytest.mark.unit
def test_watchdog_redispatches_queued_pages():
    ledger = get_page_ledger("wd-sess", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/1", "https://a.example/2"])
    # Simulate fail(requeue=True) leaving pages queued with no Celery task.
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    ledger.fail(leased.page_id, lease_token=leased.lease_token, requeue=True)

    dispatched_urls = []

    def fake_dispatch(page):
        dispatched_urls.append(page.url)
        return f"task-{page.page_id}"

    result = redispatch_queued_pages(
        audit_session_id="wd-sess",
        audit_id=9,
        cooldown_s=0.0,
        dispatch_fn=fake_dispatch,
    )
    assert result["dispatched"] >= 2
    assert "https://a.example/1" in dispatched_urls
    assert "https://a.example/2" in dispatched_urls
    snap = ledger.snapshot()
    assert all(
        p.celery_task_id for p in snap.pages if p.status == "queued"
    )


@pytest.mark.unit
def test_watchdog_triggers_aggregate_on_drain():
    ledger = get_page_ledger("wd-sess", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/done"])
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    assert ledger.complete(leased.page_id, lease_token=leased.lease_token)
    assert ledger.is_drain_complete()

    calls = []
    out = maybe_dispatch_aggregate(
        audit_session_id="wd-sess",
        audit_id=3,
        dispatch_fn=lambda: calls.append("agg"),
    )
    assert out["dispatched"] is True
    assert calls == ["agg"]
    # Second call is idempotent.
    out2 = maybe_dispatch_aggregate(
        audit_session_id="wd-sess",
        audit_id=3,
        dispatch_fn=lambda: calls.append("agg2"),
    )
    assert out2["dispatched"] is False
    assert "agg2" not in calls


@pytest.mark.unit
def test_watchdog_force_aggregate_redispatch_clears_flag():
    ledger = get_page_ledger("wd-sess", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/done"])
    leased = ledger.lease_next(worker_id="w")
    assert leased is not None
    assert ledger.complete(leased.page_id, lease_token=leased.lease_token)
    ledger.mark_aggregate_dispatched()
    assert ledger.is_aggregate_dispatched()

    calls = []
    out = maybe_dispatch_aggregate(
        audit_session_id="wd-sess",
        audit_id=3,
        force=True,
        dispatch_fn=lambda: calls.append("forced"),
    )
    assert out["dispatched"] is True
    assert out.get("forced") is True
    assert calls == ["forced"]
    assert ledger.is_aggregate_dispatched() is True


@pytest.mark.unit
def test_snapshot_audit_survives_session_close():
    """Regression: watchdog must not keep bound ORM rows after get_db_session exits."""
    bound = SimpleNamespace(
        id=42,
        audit_session_id="wd-snap",
        created_date=datetime.now(timezone.utc),
        overall_status="RUNNING",
        technical_details={"durable_orchestration": True, "platforms": ["ga4"]},
        evidence_summary={"durable_orchestration": True},
        interaction_scope=["click"],
    )
    snap = _snapshot_audit_for_watchdog(bound)
    bound.technical_details["platforms"] = ["mutated"]
    assert snap.audit_session_id == "wd-snap"
    assert snap.id == 42
    assert snap.technical_details["platforms"] == ["ga4"]
    assert snap.interaction_scope == ["click"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "technical,expected",
    [
        ({"platforms": ["gtm"]}, ["gtm"]),
        ({"audit_type": "adobe_launch"}, ["launch"]),
        ({"platforms": ["aep"]}, ["aep_websdk"]),
        ({"audit_type": "ga4"}, ["gtm"]),
        ({"durable_progress": {"payload": {"platforms": ["websdk"]}}}, ["aep_websdk"]),
        ({}, []),
    ],
)
def test_platforms_from_audit_normalizes_aliases(technical, expected):
    audit = SimpleNamespace(technical_details=technical)
    assert _platforms_from_audit(audit) == expected


@pytest.mark.unit
def test_run_watchdog_once_uses_detached_snapshots():
    """Ensure run_watchdog_once does not touch ORM after the DB session closes."""
    audit_row = SimpleNamespace(
        id=7,
        audit_session_id="wd-sess",
        created_date=datetime.now(timezone.utc),
        overall_status="RUNNING",
        technical_details={"durable_orchestration": True, "platforms": ["adobe"]},
        evidence_summary={},
        interaction_scope=None,
    )

    class _FakeSessionCM:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    with patch(
        "database.get_db_session",
        return_value=_FakeSessionCM(),
    ), patch(
        "core.jobs.audit_watchdog.list_running_durable_audits",
        return_value=[audit_row],
    ), patch(
        "core.jobs.audit_watchdog.check_orchestrate_task_failure",
        return_value={"aborted": False},
    ), patch(
        "core.jobs.audit_watchdog.enforce_run_deadline",
        return_value={"enforced": False},
    ) as enforce, patch(
        "core.jobs.audit_watchdog.redispatch_queued_pages",
        return_value={"dispatched": 0},
    ), patch(
        "core.jobs.audit_watchdog.maybe_dispatch_aggregate",
        return_value={"dispatched": False},
    ):
        summary = run_watchdog_once()

    assert summary["audits"] == 1
    assert summary.get("orchestrate_failures", 0) == 0
    passed = enforce.call_args.kwargs["audit"]
    assert passed.audit_session_id == "wd-sess"
    assert passed is not audit_row
    assert passed.technical_details["platforms"] == ["adobe"]


@pytest.mark.unit
def test_check_orchestrate_task_failure_aborts_on_failure():
    audit = SimpleNamespace(
        id=21,
        audit_session_id="wd-orch-fail",
        overall_status="RUNNING",
        technical_details={
            "durable_orchestration": True,
            "celery_task_id": "task-dead",
        },
    )
    fake_result = SimpleNamespace(
        state="FAILURE",
        info=TypeError(
            "orchestrate_deep_scan_task() got an unexpected keyword argument "
            "'requested_page_target'"
        ),
    )
    with patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        abort.return_value = {"ok": True}
        out = check_orchestrate_task_failure(
            audit=audit,
            result_factory=lambda _tid: fake_result,
        )
    assert out["aborted"] is True
    assert out["task_id"] == "task-dead"
    assert "requested_page_target" in out["reason"]
    abort.assert_called_once()
    assert abort.call_args.kwargs["audit_session_id"] == "wd-orch-fail"
    assert abort.call_args.kwargs["audit_id"] == 21


@pytest.mark.unit
def test_check_orchestrate_task_failure_skips_pending_and_success():
    audit = SimpleNamespace(
        id=22,
        audit_session_id="wd-orch-ok",
        overall_status="RUNNING",
        technical_details={
            "durable_orchestration": True,
            "celery_task_id": "task-ok",
        },
    )
    for state in ("PENDING", "STARTED", "SUCCESS", "RETRY"):
        fake_result = SimpleNamespace(state=state, info=None)
        with patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
            out = check_orchestrate_task_failure(
                audit=audit,
                result_factory=lambda _tid: fake_result,
            )
        assert out["aborted"] is False
        abort.assert_not_called()


@pytest.mark.unit
def test_check_orchestrate_task_failure_skips_without_task_id():
    audit = SimpleNamespace(
        id=23,
        audit_session_id="wd-orch-none",
        overall_status="RUNNING",
        technical_details={"durable_orchestration": True},
    )
    with patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        out = check_orchestrate_task_failure(audit=audit)
    assert out["aborted"] is False
    assert out["reason"] == "no_celery_task_id"
    abort.assert_not_called()


@pytest.mark.unit
def test_run_watchdog_once_aborts_failed_orchestrate():
    audit_row = SimpleNamespace(
        id=24,
        audit_session_id="wd-orch-run",
        created_date=datetime.now(timezone.utc),
        overall_status="RUNNING",
        technical_details={
            "durable_orchestration": True,
            "celery_task_id": "task-x",
            "platforms": ["adobe"],
        },
        evidence_summary={},
        interaction_scope=None,
    )

    class _FakeSessionCM:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    with patch(
        "database.get_db_session",
        return_value=_FakeSessionCM(),
    ), patch(
        "core.jobs.audit_watchdog.list_running_durable_audits",
        return_value=[audit_row],
    ), patch(
        "core.jobs.audit_watchdog.check_orchestrate_task_failure",
        return_value={"aborted": True, "reason": "orchestrate_task_failed"},
    ) as orch, patch(
        "core.jobs.audit_watchdog.enforce_run_deadline",
    ) as enforce, patch(
        "core.jobs.audit_watchdog.redispatch_queued_pages",
    ) as redisp, patch(
        "core.jobs.audit_watchdog.maybe_dispatch_aggregate",
    ) as agg:
        summary = run_watchdog_once()

    assert summary["audits"] == 1
    assert summary["orchestrate_failures"] == 1
    orch.assert_called_once()
    enforce.assert_not_called()
    redisp.assert_not_called()
    agg.assert_not_called()


@pytest.mark.unit
def test_watchdog_enforces_run_deadline(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_DEADLINE_S", "60")
    clear_page_ledger("wd-dead")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    ledger = get_page_ledger("wd-dead", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/x"])

    audit = SimpleNamespace(
        id=11,
        audit_session_id="wd-dead",
        created_date=datetime.now(timezone.utc) - timedelta(seconds=120),
        technical_details={"durable_orchestration": True},
        overall_status="RUNNING",
    )
    with patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        abort.return_value = {"ok": True}
        result = enforce_run_deadline(audit=audit)
    assert result["enforced"] is True
    assert result["reason"] == "run_deadline_exceeded"
    abort.assert_called_once()
    clear_page_ledger("wd-dead")


@pytest.mark.unit
def test_domain_busy_retries_instead_of_losing_task(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    clear_page_ledger("wd-busy")
    ledger = get_page_ledger("wd-busy", lease_ttl_seconds=120)
    ledger.enqueue_urls(["https://busy.example/p"])

    from celery.exceptions import Retry
    from core.jobs.audit_tasks import scan_page_task
    from core.jobs.domain_concurrency import reset_domain_concurrency_gate_for_tests

    reset_domain_concurrency_gate_for_tests()
    gate = MagicMock()
    gate.acquire.return_value = False  # immediate busy — no wait
    gate.release.return_value = None

    with patch(
        "core.jobs.audit_tasks.get_domain_concurrency_gate",
        return_value=gate,
    ), patch(
        "core.jobs.audit_tasks.durable_orchestration_enabled",
        return_value=True,
    ), patch(
        "core.jobs.audit_tasks.is_cancel_requested",
        return_value=False,
    ), patch(
        "core.audit.deep_scan.page_ledger.get_page_ledger",
        return_value=ledger,
    ), patch(
        "core.jobs.audit_task_config.domain_busy_retry_countdown_seconds",
        return_value=0.01,
    ):
        raised = None
        try:
            scan_page_task.run(
                "wd-busy",
                1,
                "",
                "https://busy.example/p",
            )
        except (Retry, RuntimeError) as exc:
            raised = exc
        assert raised is not None
        assert "domain_concurrency_busy" in str(raised)

    # Lease must still be held (not silently failed/dropped).
    snap = ledger.snapshot()
    assert snap.leased_count == 1
    assert snap.queued_count == 0
    reset_domain_concurrency_gate_for_tests()
    clear_page_ledger("wd-busy")


@pytest.mark.unit
def test_abort_if_no_page_worker_fails_queued_pages(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_PAGE_WORKER", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    clear_page_ledger("wd-no-page")
    ledger = get_page_ledger("wd-no-page", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/queued"])

    with patch(
        "core.jobs.audit_worker_health.page_workers_available",
        return_value={
            "inspect_ok": True,
            "has_page_worker": False,
            "page_consumers": [],
        },
    ), patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        abort.return_value = {"ok": True, "reason": "no_audit_page_worker"}
        out = abort_if_no_page_worker(
            audit_session_id="wd-no-page",
            audit_id=850,
        )
    assert out is not None
    abort.assert_called_once()
    assert abort.call_args.kwargs["audit_session_id"] == "wd-no-page"
    assert "no_audit_page_worker" in abort.call_args.kwargs["reason"]
    clear_page_ledger("wd-no-page")


@pytest.mark.unit
def test_abort_if_no_page_worker_skips_when_consumers_present(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_REQUIRE_PAGE_WORKER", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    clear_page_ledger("wd-has-page")
    ledger = get_page_ledger("wd-has-page", lease_ttl_seconds=60)
    ledger.enqueue_urls(["https://a.example/queued"])

    with patch(
        "core.jobs.audit_worker_health.page_workers_available",
        return_value={
            "inspect_ok": True,
            "has_page_worker": True,
            "page_consumers": ["audit-page-1@HOST"],
        },
    ), patch("core.jobs.audit_watchdog.abort_durable_run") as abort:
        out = abort_if_no_page_worker(
            audit_session_id="wd-has-page",
            audit_id=851,
        )
    assert out is None
    abort.assert_not_called()
    clear_page_ledger("wd-has-page")


@pytest.mark.unit
def test_run_watchdog_once_aborts_when_page_worker_missing():
    audit_row = SimpleNamespace(
        id=850,
        audit_session_id="wd-sess",
        created_date=datetime.now(timezone.utc),
        overall_status="RUNNING",
        technical_details={"durable_orchestration": True, "platforms": ["aep"]},
        evidence_summary={},
        interaction_scope=None,
    )

    class _FakeSessionCM:
        def __enter__(self):
            return object()

        def __exit__(self, *args):
            return False

    with patch(
        "database.get_db_session",
        return_value=_FakeSessionCM(),
    ), patch(
        "core.jobs.audit_watchdog.list_running_durable_audits",
        return_value=[audit_row],
    ), patch(
        "core.jobs.audit_watchdog.check_orchestrate_task_failure",
        return_value={"aborted": False},
    ), patch(
        "core.jobs.audit_watchdog.enforce_run_deadline",
        return_value={"enforced": False},
    ), patch(
        "core.jobs.audit_watchdog.abort_if_no_page_worker",
        return_value={"ok": True, "reason": "no_audit_page_worker"},
    ) as missing, patch(
        "core.jobs.audit_watchdog.redispatch_queued_pages",
    ) as redisp, patch(
        "core.jobs.audit_watchdog.maybe_dispatch_aggregate",
    ) as agg:
        summary = run_watchdog_once()

    assert summary["audits"] == 1
    assert summary["page_worker_missing"] == 1
    missing.assert_called_once()
    redisp.assert_not_called()
    agg.assert_not_called()
