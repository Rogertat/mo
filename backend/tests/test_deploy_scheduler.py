"""Tests for the scheduled post-deploy re-check (WBS 3.6).

Unit: ``is_recheck_due`` (which approved requests are due). Integration:
``find_due_recheck_requests`` / ``run_scheduled_rechecks`` /
``execute_scheduled_recheck_run`` over in-memory SQLite with a STUBBED scanner
(no live scan). Live re-validation is deferred (no test URL).
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from models import DeployRequestDB, DeployRequestRecheckDB, ProjectDB
from core.governance.deploy_scheduler import (
    execute_scheduled_recheck_run,
    find_due_recheck_requests,
    is_recheck_due,
    run_scheduled_rechecks,
)

NOW = datetime(2026, 6, 25, 12, 0, 0, tzinfo=timezone.utc)
DAY = 86400


@pytest.fixture(autouse=True)
def _scan_path_only(monkeypatch):
    """Pin the AEP-heal branch OFF — these tests cover the Analytics/Launch SCAN re-check.

    ``_maybe_run_aep_heal_proof`` reads AEP_HEAL_RECHECK_ENABLED from the process env, so with
    that flag set in a developer's .env (WBS 5.1 enabled it) the branch fired inside these tests,
    hit ``AutotagConfigureDB`` — a table this in-memory SQLite never creates — and every request
    was skipped ("no such table: autotag_configure"), turning both integration tests red on an
    otherwise healthy tree. The AEP branch has its own coverage in
    tests/test_aep_heal_recheck_dispatch.py, which sets the flag explicitly.
    """
    monkeypatch.delenv("AEP_HEAL_RECHECK_ENABLED", raising=False)


# =========================================================================== #
# Unit — is_recheck_due
# =========================================================================== #
def test_approved_never_rechecked_is_due():
    assert is_recheck_due(status="approved", last_recheck_at=None, now=NOW, interval_seconds=DAY) is True


def test_approved_recent_recheck_not_due():
    last = NOW - timedelta(hours=1)
    assert is_recheck_due(status="approved", last_recheck_at=last, now=NOW, interval_seconds=DAY) is False


def test_approved_old_recheck_is_due():
    last = NOW - timedelta(days=2)
    assert is_recheck_due(status="approved", last_recheck_at=last, now=NOW, interval_seconds=DAY) is True


@pytest.mark.parametrize("status", ["pending", "rejected", "cancelled", "", None])
def test_non_approved_never_due(status):
    assert is_recheck_due(status=status, last_recheck_at=None, now=NOW, interval_seconds=DAY) is False


def test_naive_last_recheck_is_handled():
    naive = (NOW - timedelta(days=2)).replace(tzinfo=None)
    assert is_recheck_due(status="approved", last_recheck_at=naive, now=NOW, interval_seconds=DAY) is True


# =========================================================================== #
# Integration — batch over in-memory SQLite (stubbed scanner)
# =========================================================================== #
def _stub(result=None, raises=None):
    def runner(url, scan_session_id):
        if raises:
            raise RuntimeError(raises)
        return result or {"websdk_detected": True}
    return runner


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (ProjectDB, DeployRequestDB, DeployRequestRecheckDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="P1", project_domain_url="https://example.com"))
        s.add(ProjectDB(id=2, title="P2", project_domain_url=None))  # no URL -> skipped
        s.commit()
    yield eng
    eng.dispose()


def _add_request(engine, *, status="approved", project_id=1):
    with Session(engine) as s:
        req = DeployRequestDB(
            project_id=project_id, config_id=10, deployment_type="adobe", status=status
        )
        s.add(req)
        s.commit()
        s.refresh(req)
        return req.id


def test_find_due_only_returns_approved(engine):
    a = _add_request(engine, status="approved")
    _add_request(engine, status="pending")
    with Session(engine) as s:
        due = find_due_recheck_requests(s, now=NOW, interval_seconds=DAY)
    assert [r.id for r in due] == [a]


def test_run_scheduled_rechecks_creates_rows_then_not_due(engine):
    a = _add_request(engine, status="approved")
    with Session(engine) as s:
        results = run_scheduled_rechecks(s, scan_runner=_stub(), now=NOW, interval_seconds=DAY)
        assert len(results) == 1
        assert results[0].deploy_request_id == a
        assert results[0].status == "passed"
    # Immediately after, the fresh re-check makes it not-due (use real now).
    with Session(engine) as s:
        due = find_due_recheck_requests(s, now=datetime.now(timezone.utc), interval_seconds=DAY)
    assert due == []


def test_request_without_url_is_skipped(engine):
    _add_request(engine, status="approved", project_id=2)  # project 2 has no URL
    with Session(engine) as s:
        results = run_scheduled_rechecks(s, scan_runner=_stub(), now=NOW, interval_seconds=DAY)
    assert results == []  # skipped, no crash


def test_execute_disabled_by_default(monkeypatch, engine):
    monkeypatch.delenv("SCHEDULED_RECHECK_ENABLED", raising=False)
    out = execute_scheduled_recheck_run(
        db_factory=_make_factory(engine), scan_runner=_stub(), now=NOW, interval_seconds=DAY
    )
    assert out == {"enabled": False, "rechecked": 0, "statuses": []}


def test_execute_runs_when_enabled(monkeypatch, engine):
    monkeypatch.setenv("SCHEDULED_RECHECK_ENABLED", "true")
    _add_request(engine, status="approved")
    out = execute_scheduled_recheck_run(
        db_factory=_make_factory(engine), scan_runner=_stub(), now=NOW, interval_seconds=DAY
    )
    assert out["enabled"] is True
    assert out["rechecked"] == 1
    assert out["statuses"] == ["passed"]


def _make_factory(engine):
    @contextmanager
    def factory():
        with Session(engine) as s:
            yield s
    return factory


# =========================================================================== #
# Celery task (smoke) — guarded so a missing celery only skips this test
# =========================================================================== #
def test_celery_task_registered_and_noops_when_disabled(monkeypatch):
    pytest.importorskip("celery")
    monkeypatch.delenv("SCHEDULED_RECHECK_ENABLED", raising=False)
    from core.deploy.recheck_tasks import SCHEDULED_RECHECK_TASK, celery_app, scheduled_recheck_task

    assert SCHEDULED_RECHECK_TASK in celery_app.tasks
    # Disabled -> no DB access, returns the disabled summary.
    assert scheduled_recheck_task() == {"enabled": False, "rechecked": 0, "statuses": []}
