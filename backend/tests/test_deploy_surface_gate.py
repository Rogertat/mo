"""Approval-gate tests over the deploy surface (roles & manager-approval gate).

Covers, endpoint-level (main.app + dependency overrides, in-memory sqlite):
- admin-only role gate on every trigger/rollback route (+401 for anonymous);
- consume-once ordering: validation failures, lock conflicts and 428s happen
  BEFORE consume and never burn an approval;
- run-outcome truth (P4): the bound-task wrapper reads the config row, so a
  swallowed executor failure records run_status='failed', never 'completed';
- P3 run-time re-pointing: a placeholder config is swapped for the project's
  newest connected config and the queue row follows.
"""

import json
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

import database
from database import get_db
from main import app
from middleware.jwt_auth import get_current_user
from models import (
    ActivityLogDB,
    AutotagConfigureDB,
    DeployRequestDB,
    ProjectCompleteDetailsDB,
    UserDB,
)
from controllers import autotag_controller as routes
from core.governance.deploy_credentials_session import (
    reset_deploy_credentials_store_for_tests,
    store_deploy_credentials,
)

BASE = "/api/autotag"

ADMIN = UserDB(id=1, name="admin", email="admin@example.com", role="admin", hashed_password="x")
EDITOR = UserDB(id=2, name="editor", email="editor@example.com", role="editor", hashed_password="x")
VIEWER = UserDB(id=3, name="viewer", email="viewer@example.com", role="viewer", hashed_password="x")

SESSION_CREDS = {
    "client_id": "cid-sess",
    "client_secret": "sec-sess",
    "ims_org": "ORG@AdobeOrg",
    "technical_account_id": "ta@techacct.adobe.com",
    "company_id": "CO123",
}

GTM_SCHEMA = {
    "gtm_refresh_token": "tok",
    "gtm_client_id": "gcid",
    "gtm_client_secret": "gsec",
    "gtm_account_id": "1",
    "gtm_container_id": "2",
}


@pytest.fixture
def engine(monkeypatch):
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (DeployRequestDB, AutotagConfigureDB, ActivityLogDB, ProjectCompleteDetailsDB):
        model.__table__.create(bind=eng)

    # Fresh-session helpers (run-outcome writer, config probe) must hit sqlite.
    @contextmanager
    def _session_ctx():
        with Session(eng) as s:
            yield s

    monkeypatch.setattr(database, "get_db_session", _session_ctx)
    monkeypatch.setattr(routes, "log_activity_fresh_session", lambda **kwargs: None)
    reset_deploy_credentials_store_for_tests()
    yield eng
    reset_deploy_credentials_store_for_tests()
    eng.dispose()


@pytest.fixture
def gtm_completing_orchestrator(engine, monkeypatch):
    """Fake HealOrchestrator that finishes like the real GTM executor: writes
    the terminal config status and returns the orchestrator result dict."""

    class _FakeHealOrchestrator:
        def start_heal(self, **kwargs):
            cfg_id = kwargs["config"]["config_id"]
            with Session(engine) as s:
                cfg = s.get(AutotagConfigureDB, cfg_id)
                cfg.auto_tag_status = "completed"
                s.add(cfg)
                s.commit()
            return {"status": "completed"}

    # GTM trigger dispatches via the job worker, which imports HealOrchestrator
    # from core.heal.orchestrator (not the controller module).
    monkeypatch.setattr(routes, "HealOrchestrator", _FakeHealOrchestrator)
    monkeypatch.setattr(
        "core.heal.orchestrator.HealOrchestrator", _FakeHealOrchestrator
    )
    return _FakeHealOrchestrator


def _client(engine, user):
    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    else:
        app.dependency_overrides.pop(get_current_user, None)
    return TestClient(app, base_url="http://testserver")


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _config(engine, project_id=1, schema=None, **overrides):
    with Session(engine) as s:
        cfg = AutotagConfigureDB(
            project_id=project_id,
            auto_tag_schema_details=json.dumps(schema) if schema is not None else None,
            **overrides,
        )
        s.add(cfg)
        s.commit()
        s.refresh(cfg)
        return cfg


def _request_row(engine, *, config_id, status="approved", action="heal", project_id=1):
    with Session(engine) as s:
        req = DeployRequestDB(
            project_id=project_id,
            config_id=config_id,
            status=status,
            action=action,
            requested_by_email="editor@example.com",
        )
        s.add(req)
        s.commit()
        s.refresh(req)
        return req


def _reload(engine, model, row_id):
    with Session(engine) as s:
        return s.get(model, row_id)


# --------------------------------------------------------------------------- #
# Role gate on the whole surface
# --------------------------------------------------------------------------- #
GATED_CALLS = [
    ("/gtm/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/adobe/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/aep/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/gtm/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
    ("/adobe/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
    ("/aep/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
    ("/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/dynamic-implementations", {"xdr_config": {}, "credentials": {}}),
]


@pytest.mark.parametrize("path,body", GATED_CALLS)
@pytest.mark.parametrize("user", [EDITOR, VIEWER])
def test_non_admin_gets_403_on_every_deploy_route(engine, path, body, user, monkeypatch):
    # Approval gate ON (default product mode): editors must use the queue for
    # heal/rollback; greenfield/admin surfaces stay admin-only either way.
    monkeypatch.setenv("APPROVAL_ENABLED", "true")
    resp = _client(engine, user).post(f"{BASE}{path}", json=body)
    assert resp.status_code == 403, f"{path}: {resp.text}"
    assert "admin" in resp.json()["detail"].lower() or "read-only" in resp.json()["detail"].lower()


HEAL_ROLLBACK_CALLS = [
    ("/gtm/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/adobe/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/aep/trigger-implementation", {"config_id": 1, "project_id": 1}),
    ("/gtm/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
    ("/adobe/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
    ("/aep/rollback", {"implementation_id": "i", "config_id": 1, "project_id": 1}),
]


@pytest.mark.parametrize("path,body", HEAL_ROLLBACK_CALLS)
def test_editor_not_role_blocked_when_approval_disabled(engine, path, body, monkeypatch):
    """With APPROVAL_ENABLED=false, editors may hit heal/rollback (not 403-for-role)."""
    monkeypatch.setenv("APPROVAL_ENABLED", "false")
    resp = _client(engine, EDITOR).post(f"{BASE}{path}", json=body)
    assert resp.status_code != 403, f"{path}: unexpectedly role-blocked: {resp.text}"


@pytest.mark.parametrize("path,body", HEAL_ROLLBACK_CALLS)
def test_viewer_still_blocked_when_approval_disabled(engine, path, body, monkeypatch):
    monkeypatch.setenv("APPROVAL_ENABLED", "false")
    resp = _client(engine, VIEWER).post(f"{BASE}{path}", json=body)
    assert resp.status_code == 403, f"{path}: {resp.text}"
    assert "read-only" in resp.json()["detail"].lower()


def test_anonymous_gets_401_on_dynamic_implementations(engine):
    resp = _client(engine, None).post(
        f"{BASE}/dynamic-implementations", json={"xdr_config": {}, "credentials": {}}
    )
    assert resp.status_code == 401


# --------------------------------------------------------------------------- #
# GTM heal: consume flow + run-outcome truth + P3 re-pointing
# --------------------------------------------------------------------------- #
def _gtm_trigger(engine, user, config_id, deploy_request_id=None):
    body = {"config_id": config_id, "project_id": 1}
    if deploy_request_id is not None:
        body["deploy_request_id"] = deploy_request_id
    return _client(engine, user).post(f"{BASE}/gtm/trigger-implementation", json=body)


def test_gtm_approved_request_runs_and_records_completed(engine, gtm_completing_orchestrator):
    cfg = _config(engine, schema=GTM_SCHEMA)
    req = _request_row(engine, config_id=cfg.id)

    resp = _gtm_trigger(engine, ADMIN, cfg.id, req.id)

    assert resp.status_code == 200, resp.text
    impl_id = resp.json()["implementation_id"]
    row = _reload(engine, DeployRequestDB, req.id)
    assert row.implementation_id == impl_id  # consumed exactly once
    # TestClient runs the background task synchronously — outcome persisted.
    assert row.run_status == "completed"
    assert row.run_completed_at is not None
    assert row.run_error is None


def test_gtm_swallowed_executor_failure_records_failed_not_completed(engine, monkeypatch):
    """P4 headline: the legacy executor swallows errors and the orchestrator
    coerces its None return to 'completed' — the wrapper must read the config
    row's truth instead."""

    class _SwallowingOrchestrator:
        def start_heal(self, **kwargs):
            cfg_id = kwargs["config"]["config_id"]
            with Session(engine) as s:
                cfg = s.get(AutotagConfigureDB, cfg_id)
                cfg.auto_tag_status = "error"
                cfg.error_details = json.dumps({"error": "Adobe exploded mid-deploy"})
                s.add(cfg)
                s.commit()
            return {"status": "completed", "legacy_result": None}

    monkeypatch.setattr(routes, "HealOrchestrator", _SwallowingOrchestrator)
    monkeypatch.setattr(
        "core.heal.orchestrator.HealOrchestrator", _SwallowingOrchestrator
    )
    cfg = _config(engine, schema=GTM_SCHEMA)
    req = _request_row(engine, config_id=cfg.id)

    resp = _gtm_trigger(engine, ADMIN, cfg.id, req.id)

    assert resp.status_code == 200, resp.text
    row = _reload(engine, DeployRequestDB, req.id)
    assert row.run_status == "failed"
    assert "Adobe exploded mid-deploy" in row.run_error


@pytest.mark.parametrize("status", ["pending", "rejected", "cancelled"])
def test_gtm_unapproved_request_409s_before_any_stamping(engine, gtm_completing_orchestrator, status):
    cfg = _config(engine, schema=GTM_SCHEMA, auto_tag_status="configured")
    req = _request_row(engine, config_id=cfg.id, status=status)

    resp = _gtm_trigger(engine, ADMIN, cfg.id, req.id)

    assert resp.status_code == 409
    row = _reload(engine, DeployRequestDB, req.id)
    assert not row.implementation_id
    # Consume ran BEFORE stamping: the config was never flipped to implementing.
    assert _reload(engine, AutotagConfigureDB, cfg.id).auto_tag_status == "configured"


def test_gtm_wrong_action_approval_409s(engine, gtm_completing_orchestrator):
    cfg = _config(engine, schema=GTM_SCHEMA)
    req = _request_row(engine, config_id=cfg.id, action="rollback")

    resp = _gtm_trigger(engine, ADMIN, cfg.id, req.id)

    assert resp.status_code == 409
    assert "'rollback'" in resp.json()["detail"]


def test_gtm_approval_is_consume_once_across_two_runs(engine, gtm_completing_orchestrator):
    cfg = _config(engine, schema=GTM_SCHEMA)
    req = _request_row(engine, config_id=cfg.id)

    first = _gtm_trigger(engine, ADMIN, cfg.id, req.id)
    assert first.status_code == 200
    second = _gtm_trigger(engine, ADMIN, cfg.id, req.id)
    assert second.status_code == 409
    assert "already used" in second.json()["detail"]


def test_gtm_placeholder_config_repoints_to_newest_connected(engine, gtm_completing_orchestrator):
    placeholder = _config(engine, auto_tag_status="pending_connection")
    connected = _config(engine, schema=GTM_SCHEMA)
    req = _request_row(engine, config_id=placeholder.id)

    resp = _gtm_trigger(engine, ADMIN, placeholder.id, req.id)

    assert resp.status_code == 200, resp.text
    assert resp.json()["config_id"] == connected.id
    row = _reload(engine, DeployRequestDB, req.id)
    assert row.config_id == connected.id  # queue row follows the real config
    assert row.run_status == "completed"


def test_gtm_direct_admin_run_without_request_stays_untracked(engine, gtm_completing_orchestrator):
    cfg = _config(engine, schema=GTM_SCHEMA)
    resp = _gtm_trigger(engine, ADMIN, cfg.id)
    assert resp.status_code == 200, resp.text
    assert _reload(engine, AutotagConfigureDB, cfg.id).auto_tag_status == "completed"


# --------------------------------------------------------------------------- #
# AEP heal: 428 before consume/stamping
# --------------------------------------------------------------------------- #
def test_aep_heal_without_session_credentials_is_428_and_burns_nothing(engine):
    cfg = _config(engine, schema={"client_secret": "stored"}, auto_tag_status="configured")
    req = _request_row(engine, config_id=cfg.id)

    resp = _client(engine, ADMIN).post(
        f"{BASE}/aep/trigger-implementation",
        json={"config_id": cfg.id, "project_id": 1, "deploy_request_id": req.id},
    )

    assert resp.status_code == 428
    row = _reload(engine, DeployRequestDB, req.id)
    assert not row.implementation_id  # approval untouched
    assert _reload(engine, AutotagConfigureDB, cfg.id).auto_tag_status == "configured"


# --------------------------------------------------------------------------- #
# Adobe heal: deploy-lock conflict and pre-dispatch failures never burn approvals
# --------------------------------------------------------------------------- #
ADOBE_SCHEMA = {"property_id": "PRtest123", "client_secret": "stored"}


@pytest.fixture
def adobe_heal_mocks(engine, monkeypatch):
    """Stub the Adobe verification/plan stages so the handler reaches the
    deploy-lock + consume section without any network calls."""

    async def _ok(self, *args, **kwargs):
        return "tok-test"

    monkeypatch.setattr(routes.AutotagService, "verify_launch_deploy_access", _ok)
    monkeypatch.setattr(routes.AutotagService, "verify_launch_heal_publish_readiness", _ok)
    monkeypatch.setattr(routes, "heal_selection_requires_tracking_rules", lambda ctx: False)
    monkeypatch.setattr(
        routes,
        "build_adobe_deploy_plan",
        lambda project_data, heal_context: {"scenario_ids": [], "scoped_project_data": {}},
    )
    monkeypatch.setattr(routes, "validate_heal_deploy_project_data", lambda data, ctx: None)
    import core.audit.step_tracker as step_tracker

    monkeypatch.setattr(
        step_tracker, "resolve_audit_logger_for_original_audit", lambda *a, **k: None
    )

    @contextmanager
    def _write_session():
        with Session(engine) as s:
            yield s

    monkeypatch.setattr(routes, "DatabaseSessionManager", _write_session)

    from core.platform.launch.deploy_lock import reset_launch_deploy_locks_for_tests

    reset_launch_deploy_locks_for_tests()
    yield
    reset_launch_deploy_locks_for_tests()


def _adobe_trigger(engine, config_id, deploy_request_id):
    return _client(engine, ADMIN).post(
        f"{BASE}/adobe/trigger-implementation",
        json={
            "config_id": config_id,
            "project_id": 1,
            "deploy_request_id": deploy_request_id,
        },
    )


def test_adobe_heal_lock_conflict_409s_before_consume(engine, adobe_heal_mocks):
    from core.platform.launch.deploy_lock import acquire_launch_property_deploy_lock

    store_deploy_credentials(ADMIN.id, SESSION_CREDS)
    cfg = _config(engine, schema=ADOBE_SCHEMA, auto_tag_status="configured")
    req = _request_row(engine, config_id=cfg.id)
    # Another deploy holds the property lock — exactly the scenario that used
    # to burn the approval.
    assert acquire_launch_property_deploy_lock("PRtest123", "someone_elses_run")

    resp = _adobe_trigger(engine, cfg.id, req.id)

    assert resp.status_code == 409, resp.text
    row = _reload(engine, DeployRequestDB, req.id)
    assert not row.implementation_id  # approval untouched, retryable
    assert row.status == "approved"
    assert _reload(engine, AutotagConfigureDB, cfg.id).auto_tag_status == "configured"


def test_adobe_heal_pre_dispatch_failure_releases_the_consumed_approval(
    engine, adobe_heal_mocks, monkeypatch
):
    def _boom(*args, **kwargs):
        raise RuntimeError("write_db exploded before dispatch")

    monkeypatch.setattr(routes, "register_adobe_heal_deploy_started", _boom)
    store_deploy_credentials(ADMIN.id, SESSION_CREDS)
    cfg = _config(engine, schema=ADOBE_SCHEMA)
    req = _request_row(engine, config_id=cfg.id)

    resp = _adobe_trigger(engine, cfg.id, req.id)

    assert resp.status_code == 500
    row = _reload(engine, DeployRequestDB, req.id)
    # The compensating release gave the approval back: consumable again.
    assert not row.implementation_id
    assert row.run_status is None
    assert row.status == "approved"


# --------------------------------------------------------------------------- #
# Adobe rollback: validate → 428 → consume ordering + outcome truth
# --------------------------------------------------------------------------- #
def _adobe_rollback(engine, config_id, deploy_request_id):
    return _client(engine, ADMIN).post(
        f"{BASE}/adobe/rollback",
        json={
            "implementation_id": "adobe_impl_1",
            "config_id": config_id,
            "project_id": 1,
            "deploy_request_id": deploy_request_id,
        },
    )


def test_adobe_rollback_validation_failure_never_burns_the_approval(engine, monkeypatch):
    from middleware.exceptions import NotFoundError

    def _boom(db, **kwargs):
        raise NotFoundError("Implementation 'adobe_impl_1' was not found.")

    monkeypatch.setattr(routes, "validate_adobe_rollback_request", _boom)
    store_deploy_credentials(ADMIN.id, SESSION_CREDS)
    cfg = _config(engine, schema={"client_secret": "stored"})
    req = _request_row(engine, config_id=cfg.id, action="rollback")

    resp = _adobe_rollback(engine, cfg.id, req.id)

    assert resp.status_code == 404, resp.text
    row = _reload(engine, DeployRequestDB, req.id)
    assert not row.implementation_id
    assert row.run_status is None


def test_adobe_rollback_without_session_credentials_is_428_before_consume(engine, monkeypatch):
    monkeypatch.setattr(routes, "validate_adobe_rollback_request", lambda db, **kw: None)
    cfg = _config(engine, schema={"client_secret": "stored"})
    req = _request_row(engine, config_id=cfg.id, action="rollback")

    resp = _adobe_rollback(engine, cfg.id, req.id)

    assert resp.status_code == 428
    assert not _reload(engine, DeployRequestDB, req.id).implementation_id


def test_adobe_rollback_success_records_rolled_back_with_own_timestamp(engine, monkeypatch):
    monkeypatch.setattr(routes, "validate_adobe_rollback_request", lambda db, **kw: None)
    store_deploy_credentials(ADMIN.id, SESSION_CREDS)

    captured = {}

    class _FakeRollbackOrchestrator:
        async def rollback_async(self, **kwargs):
            captured["scope"] = kwargs.get("scope") or {}
            return {"status": "completed", "adobe_rollback_status": "completed"}

    monkeypatch.setattr(routes, "RollbackOrchestrator", _FakeRollbackOrchestrator)
    cfg = _config(engine, schema={"client_secret": "stored"})
    req = _request_row(engine, config_id=cfg.id, action="rollback")

    resp = _adobe_rollback(engine, cfg.id, req.id)

    assert resp.status_code == 200, resp.text
    row = _reload(engine, DeployRequestDB, req.id)
    assert str(row.implementation_id or "").startswith("rollback_")  # fresh run id
    assert row.run_status == "rolled_back"
    assert row.run_completed_at is not None
    # The admin's SESSION credentials were threaded into the rollback engine.
    assert captured["scope"]["credentials_override"].client_secret == "sec-sess"


def test_adobe_rollback_failure_after_consume_records_failed(engine, monkeypatch):
    monkeypatch.setattr(routes, "validate_adobe_rollback_request", lambda db, **kw: None)
    store_deploy_credentials(ADMIN.id, SESSION_CREDS)

    class _ExplodingRollbackOrchestrator:
        async def rollback_async(self, **kwargs):
            raise RuntimeError("Adobe 500 mid-rollback")

    monkeypatch.setattr(routes, "RollbackOrchestrator", _ExplodingRollbackOrchestrator)
    cfg = _config(engine, schema={"client_secret": "stored"})
    req = _request_row(engine, config_id=cfg.id, action="rollback")

    resp = _adobe_rollback(engine, cfg.id, req.id)

    assert resp.status_code == 500
    row = _reload(engine, DeployRequestDB, req.id)
    assert row.run_status == "failed"  # P4: never shows as success
    assert "Adobe 500 mid-rollback" in row.run_error
