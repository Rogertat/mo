"""Unit tests for core.governance.deploy_authz (roles & manager-approval gate).

In-memory SQLite over the real models (StaticPool, the established queue-test
pattern). Covers the role guards, the platform-connection probe, run-time
config resolution, the ATOMIC consume-once binding (including a simulated
stale-read race), release, and run-outcome recording.
"""

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from models import AutotagConfigureDB, DeployRequestDB, UserDB
from core.governance.deploy_authz import (
    RUN_COMPLETED,
    RUN_FAILED,
    RUN_RUNNING,
    assert_project_read_access,
    consume_approved_request,
    deny_viewer_write,
    is_config_connected,
    record_deploy_request_run_outcome,
    release_consumed_request,
    require_admin,
    require_admin_deployer,
    require_audit_operator,
    resolve_runnable_config,
)


def _user(role, email="user@example.com", uid=1):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


ADMIN = _user("admin", "admin@example.com", 1)
EDITOR = _user("editor", "editor@example.com", 2)
VIEWER = _user("viewer", "viewer@example.com", 3)


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    DeployRequestDB.__table__.create(bind=eng)
    AutotagConfigureDB.__table__.create(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


def _config(session, project_id=1, schema=None, **overrides):
    cfg = AutotagConfigureDB(
        project_id=project_id,
        auto_tag_schema_details=json.dumps(schema) if schema is not None else None,
        **overrides,
    )
    session.add(cfg)
    session.commit()
    session.refresh(cfg)
    return cfg


def _request(session, *, config_id, status="approved", action="heal", **overrides):
    req = DeployRequestDB(
        project_id=overrides.pop("project_id", 1),
        config_id=config_id,
        status=status,
        action=action,
        requested_by_email="editor@example.com",
        **overrides,
    )
    session.add(req)
    session.commit()
    session.refresh(req)
    return req


def _status(excinfo):
    return excinfo.value.status_code


# --------------------------------------------------------------------------- #
# Role guards
# --------------------------------------------------------------------------- #
def test_require_admin_allows_admin_only():
    require_admin(ADMIN)  # no raise
    for user in (EDITOR, VIEWER, None):
        with pytest.raises(HTTPException) as exc:
            require_admin(user)
        assert _status(exc) == 403


def test_require_admin_deployer_directs_editors_to_the_queue():
    require_admin_deployer(ADMIN)  # no raise
    with pytest.raises(HTTPException) as exc:
        require_admin_deployer(EDITOR)
    assert _status(exc) == 403
    assert "deploy request" in exc.value.detail.lower()


def test_require_deploy_executor_respects_approval_flag(monkeypatch):
    from core.governance import deploy_authz

    monkeypatch.setattr(deploy_authz, "is_approval_enabled", lambda: True)
    deploy_authz.require_deploy_executor(ADMIN)
    with pytest.raises(HTTPException) as exc:
        deploy_authz.require_deploy_executor(EDITOR)
    assert _status(exc) == 403
    assert "deploy request" in exc.value.detail.lower()

    monkeypatch.setattr(deploy_authz, "is_approval_enabled", lambda: False)
    deploy_authz.require_deploy_executor(ADMIN)
    deploy_authz.require_deploy_executor(EDITOR)  # direct execute when gate off
    with pytest.raises(HTTPException) as exc:
        deploy_authz.require_deploy_executor(VIEWER)
    assert _status(exc) == 403
    assert "read-only" in exc.value.detail.lower()


def test_deny_viewer_write_blocks_only_viewers():
    deny_viewer_write(ADMIN)
    deny_viewer_write(EDITOR)
    with pytest.raises(HTTPException) as exc:
        deny_viewer_write(VIEWER)
    assert _status(exc) == 403
    assert "read-only" in exc.value.detail.lower()


def test_require_audit_operator_allows_admin_editor_viewer():
    require_audit_operator(ADMIN)
    require_audit_operator(EDITOR)
    require_audit_operator(VIEWER)
    with pytest.raises(HTTPException) as exc:
        require_audit_operator(_user("publisher", "pub@example.com", 9))
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        require_audit_operator(None)
    assert _status(exc) == 403


def test_role_check_is_case_insensitive():
    require_admin(_user("  Admin "))
    with pytest.raises(HTTPException):
        deny_viewer_write(_user("VIEWER"))


def test_project_read_access_matrix():
    project = SimpleNamespace(owner="Editor@Example.com")
    assert_project_read_access(project, ADMIN)  # admin reads everything
    assert_project_read_access(project, VIEWER)  # viewer reads everything
    assert_project_read_access(project, EDITOR)  # owner (case-insensitive)
    with pytest.raises(HTTPException) as exc:
        assert_project_read_access(project, _user("editor", "other@example.com", 9))
    assert _status(exc) == 403
    with pytest.raises(HTTPException) as exc:
        assert_project_read_access(None, ADMIN)
    assert _status(exc) == 404


# --------------------------------------------------------------------------- #
# Connection probe + run-time config resolution
# --------------------------------------------------------------------------- #
def test_is_config_connected_matrix(session):
    assert is_config_connected(None) is False
    assert is_config_connected(_config(session)) is False  # no schema
    assert is_config_connected(_config(session, schema={})) is False
    assert is_config_connected(_config(session, schema={"client_secret": "  "})) is False
    assert is_config_connected(_config(session, schema={"client_secret": "s3cret"})) is True
    assert is_config_connected(_config(session, schema={"secret": "s3cret"})) is True
    assert is_config_connected(_config(session, schema={"gtm_refresh_token": "tok"})) is True
    broken = AutotagConfigureDB(project_id=1, auto_tag_schema_details="{not json")
    assert is_config_connected(broken) is False


def test_resolve_runnable_config_prefers_requested_when_connected(session):
    connected = _config(session, schema={"client_secret": "a"})
    resolved, changed = resolve_runnable_config(session, 1, connected.id)
    assert resolved.id == connected.id
    assert changed is False


def test_resolve_runnable_config_repoints_placeholder_to_newest_connected(session):
    placeholder = _config(session, auto_tag_status="pending_connection")
    older = _config(session, schema={"client_secret": "old"})
    newest = _config(session, schema={"client_secret": "new"})
    resolved, changed = resolve_runnable_config(session, 1, placeholder.id)
    assert resolved.id == newest.id
    assert changed is True
    assert older.id != newest.id


def test_resolve_runnable_config_returns_requested_when_nothing_connected(session):
    placeholder = _config(session, auto_tag_status="pending_connection")
    resolved, changed = resolve_runnable_config(session, 1, placeholder.id)
    assert resolved.id == placeholder.id
    assert changed is False


def test_resolve_runnable_config_without_requested_id(session):
    connected = _config(session, schema={"gtm_refresh_token": "tok"})
    resolved, changed = resolve_runnable_config(session, 1, None)
    assert resolved.id == connected.id
    assert changed is True

    resolved, changed = resolve_runnable_config(session, 99, None)
    assert resolved is None
    assert changed is False


# --------------------------------------------------------------------------- #
# Consume-once
# --------------------------------------------------------------------------- #
def test_consume_stamps_run_and_marks_running(session):
    req = _request(session, config_id=10)
    out = consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_1"
    )
    assert out.implementation_id == "impl_1"
    assert out.run_status == RUN_RUNNING
    assert out.run_completed_at is None
    assert out.run_error is None


def test_consume_twice_is_409(session):
    req = _request(session, config_id=10)
    consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_1"
    )
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=10, action="heal", implementation_id="impl_2"
        )
    assert _status(exc) == 409
    assert "impl_1" in exc.value.detail


@pytest.mark.parametrize("status", ["pending", "rejected", "cancelled"])
def test_consume_requires_approved_status(session, status):
    req = _request(session, config_id=10, status=status)
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=10, action="heal", implementation_id="impl_1"
        )
    assert _status(exc) == 409
    assert status in exc.value.detail


def test_consume_rejects_wrong_action_and_config(session):
    req = _request(session, config_id=10, action="heal")
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=10, action="rollback", implementation_id="impl_1"
        )
    assert _status(exc) == 409
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=11, action="heal", implementation_id="impl_1"
        )
    assert _status(exc) == 409
    # Nothing consumed by the failed attempts.
    session.refresh(req)
    assert not req.implementation_id


def test_consume_rejects_legacy_actionless_rows(session):
    req = _request(session, config_id=10, action=None)
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=10, action="heal", implementation_id="impl_1"
        )
    assert _status(exc) == 409
    assert "new request" in exc.value.detail


def test_consume_rejects_blank_run_id(session):
    req = _request(session, config_id=10)
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, req.id, config_id=10, action="heal", implementation_id="   "
        )
    assert _status(exc) == 422
    session.refresh(req)
    assert not req.implementation_id


def test_consume_missing_request_is_404(session):
    with pytest.raises(HTTPException) as exc:
        consume_approved_request(
            session, 999, config_id=10, action="heal", implementation_id="impl_1"
        )
    assert _status(exc) == 404


def test_consume_race_second_caller_loses_even_with_stale_read(engine):
    """TOCTOU guard: caller A pre-reads the row, caller B consumes, then A's
    consume must 409 off the atomic UPDATE despite A's stale cached row."""
    with Session(engine) as setup:
        req = _request(setup, config_id=10)
        req_id = req.id

    session_a = Session(engine)
    session_b = Session(engine)
    try:
        session_a.get(DeployRequestDB, req_id)  # warm A's identity map (stale later)
        consume_approved_request(
            session_b, req_id, config_id=10, action="heal", implementation_id="impl_b"
        )
        with pytest.raises(HTTPException) as exc:
            consume_approved_request(
                session_a, req_id, config_id=10, action="heal", implementation_id="impl_a"
            )
        assert _status(exc) == 409
        assert "impl_b" in exc.value.detail
        with Session(engine) as check:
            row = check.get(DeployRequestDB, req_id)
            assert row.implementation_id == "impl_b"  # loser never overwrote the winner
    finally:
        session_a.close()
        session_b.close()


# --------------------------------------------------------------------------- #
# Release (consume→dispatch failure compensation)
# --------------------------------------------------------------------------- #
def test_release_unconsumes_only_matching_run(session):
    req = _request(session, config_id=10)
    consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_1"
    )
    assert release_consumed_request(session, req.id, "impl_other") is False
    session.refresh(req)
    assert req.implementation_id == "impl_1"

    assert release_consumed_request(session, req.id, "impl_1") is True
    session.refresh(req)
    assert req.implementation_id is None
    assert req.run_status is None
    assert req.run_completed_at is None

    # Released approval is consumable again (it was never run).
    out = consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_2"
    )
    assert out.implementation_id == "impl_2"


def test_release_with_blank_run_id_is_noop(session):
    req = _request(session, config_id=10)
    assert release_consumed_request(session, req.id, "") is False


# --------------------------------------------------------------------------- #
# Run-outcome recording (P4: persisted truth, not a live join)
# --------------------------------------------------------------------------- #
def test_record_outcome_completed_sets_timestamp(session):
    req = _request(session, config_id=10)
    consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_1"
    )
    assert (
        record_deploy_request_run_outcome(req.id, run_status=RUN_COMPLETED, db=session)
        is True
    )
    session.refresh(req)
    assert req.run_status == RUN_COMPLETED
    assert req.run_completed_at is not None
    assert req.run_error is None


def test_record_outcome_failed_stores_truncated_error(session):
    req = _request(session, config_id=10)
    assert (
        record_deploy_request_run_outcome(
            req.id, run_status=RUN_FAILED, error="x" * 2000, db=session
        )
        is True
    )
    session.refresh(req)
    assert req.run_status == RUN_FAILED
    assert len(req.run_error) == 1000


def test_record_outcome_running_clears_completion(session):
    req = _request(session, config_id=10)
    record_deploy_request_run_outcome(req.id, run_status=RUN_RUNNING, db=session)
    session.refresh(req)
    assert req.run_status == RUN_RUNNING
    assert req.run_completed_at is None


def test_record_outcome_rejects_unknown_status_and_missing_row(session):
    req = _request(session, config_id=10)
    assert (
        record_deploy_request_run_outcome(req.id, run_status="exploded", db=session)
        is False
    )
    assert (
        record_deploy_request_run_outcome(999, run_status=RUN_COMPLETED, db=session)
        is False
    )
    assert record_deploy_request_run_outcome(None, run_status=RUN_COMPLETED) is False


def test_record_outcome_stale_writer_guard(session):
    req = _request(session, config_id=10)
    consume_approved_request(
        session, req.id, config_id=10, action="heal", implementation_id="impl_current"
    )
    assert (
        record_deploy_request_run_outcome(
            req.id,
            run_status=RUN_COMPLETED,
            implementation_id="impl_stale",
            db=session,
        )
        is False
    )
    session.refresh(req)
    assert req.run_status == RUN_RUNNING  # untouched by the stale writer
