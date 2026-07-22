"""Integration tests for the deploy request queue routes (WBS 3.1 + 3.2).

FastAPI ``TestClient`` over a minimal app that mounts only the deploy-request
router, with ``get_db`` overridden to in-memory SQLite (StaticPool, the WBS 1.1
pattern) and ``get_current_user`` overridden to a fake user. Covers
submit -> pending, approve, reject, cancel, plus the WBS 3.2 role gates
(submit = non-viewer; approve/reject = admin/reviewer) and separation of duties
(no one, incl. admin, may review their own request).

Roles use the REAL production vocabulary: admin, reviewer, auditor, editor,
publisher, viewer.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from database import get_db
from middleware.jwt_auth import get_current_user
from models import ActivityLogDB, AutotagConfigureDB, DeployRequestDB, ProjectDB, UserDB
from controllers import deploy_request_controller as deploy_request_routes

BASE = "/api/deploy-requests"


def _user(uid, role, email):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


ADMIN = _user(1, "admin", "admin@example.com")
REVIEWER = _user(2, "reviewer", "rev@example.com")
REVIEWER2 = _user(3, "reviewer", "rev2@example.com")
AUDITOR = _user(4, "auditor", "auditor@example.com")
EDITOR = _user(5, "editor", "editor@example.com")
PUBLISHER = _user(6, "publisher", "pub@example.com")
VIEWER = _user(7, "viewer", "viewer@example.com")


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    # Only the tables these routes touch (FKs to users/projects/autotag are unenforced on SQLite).
    DeployRequestDB.__table__.create(bind=eng)
    ActivityLogDB.__table__.create(bind=eng)
    yield eng
    eng.dispose()


def _client(engine, user):
    app = FastAPI()
    app.include_router(deploy_request_routes.router)

    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _submit(engine, user=AUDITOR, **overrides):
    body = {"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    body.update(overrides)
    resp = _client(engine, user).post(BASE, json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


# --------------------------------------------------------------------------- #
# Submit (WBS 3.2: non-viewer roles only)
# --------------------------------------------------------------------------- #
def test_submit_creates_pending_request(engine):
    data = _submit(engine)
    assert data["status"] == "pending"
    assert data["project_id"] == 1
    assert data["config_id"] == 10
    assert data["deployment_type"] == "adobe"
    assert data["requested_by_email"] == AUDITOR.email
    assert data["requested_by_user_id"] == AUDITOR.id
    assert data["requested_by_role"] == "auditor"  # captured from current_user.role
    assert set(data["available_actions"]) == {"approve", "reject", "cancel"}
    assert data["reviewed_by_email"] is None


def test_submit_writes_activity_log(engine):
    _submit(engine)
    with Session(engine) as s:
        logs = s.query(ActivityLogDB).all()
    assert any(l.action == "DEPLOY_REQUEST_SUBMIT" and l.category == "deploy" for l in logs)


def test_viewer_cannot_submit(engine):
    resp = _client(engine, VIEWER).post(
        BASE, json={"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    )
    assert resp.status_code == 403


@pytest.mark.parametrize("user", [ADMIN, REVIEWER, AUDITOR, EDITOR, PUBLISHER])
def test_submitter_roles_can_submit(engine, user):
    resp = _client(engine, user).post(
        BASE, json={"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    )
    assert resp.status_code == 200, resp.text


def test_submit_requires_config_id(engine):
    # config_id is NOT NULL in the DB -> the API requires it (422, not a DB error).
    resp = _client(engine, AUDITOR).post(BASE, json={"project_id": 1, "deployment_type": "adobe"})
    assert resp.status_code == 422


# --------------------------------------------------------------------------- #
# Approve / reject (WBS 3.2: admin + reviewer only)
# --------------------------------------------------------------------------- #
def test_reviewer_can_approve(engine):
    req = _submit(engine)  # submitted by AUDITOR
    resp = _client(engine, REVIEWER).post(f"{BASE}/{req['id']}/approve", json={"comment": "ok"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "approved"
    assert data["reviewed_by_email"] == REVIEWER.email
    assert data["reviewed_by_user_id"] == REVIEWER.id
    assert data["review_comment"] == "ok"
    assert data["available_actions"] == []  # terminal


def test_admin_can_approve(engine):
    req = _submit(engine)
    resp = _client(engine, ADMIN).post(f"{BASE}/{req['id']}/approve", json={"comment": "ok"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"


def test_admin_can_reject_with_reason(engine):
    req = _submit(engine)
    resp = _client(engine, ADMIN).post(f"{BASE}/{req['id']}/reject", json={"comment": "missing creds"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "rejected"
    assert data["review_comment"] == "missing creds"


@pytest.mark.parametrize("user", [EDITOR, PUBLISHER, VIEWER])
def test_non_approver_roles_cannot_approve(engine, user):
    req = _submit(engine)  # submitted by AUDITOR (so `user` is not the owner)
    resp = _client(engine, user).post(f"{BASE}/{req['id']}/approve", json={})
    assert resp.status_code == 403


def test_auditor_cannot_approve_even_others(engine):
    req = _submit(engine, user=EDITOR)  # EDITOR submits; AUDITOR is not owner and not approver
    resp = _client(engine, AUDITOR).post(f"{BASE}/{req['id']}/approve", json={})
    assert resp.status_code == 403


def test_cannot_re_decide_terminal_request(engine):
    req = _submit(engine)
    admin = _client(engine, ADMIN)
    assert admin.post(f"{BASE}/{req['id']}/approve", json={}).status_code == 200
    again = admin.post(f"{BASE}/{req['id']}/reject", json={})
    assert again.status_code == 409


def test_approve_missing_request_404(engine):
    resp = _client(engine, ADMIN).post(f"{BASE}/9999/approve", json={})
    assert resp.status_code == 404


def test_approve_without_body_defaults_comment_none(engine):
    req = _submit(engine)
    resp = _client(engine, ADMIN).post(f"{BASE}/{req['id']}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["review_comment"] is None


def test_review_comment_over_1000_chars_rejected(engine):
    # DB review_comment is varchar(1000) under strict sql_mode -> cap at the API (422).
    req = _submit(engine)
    resp = _client(engine, ADMIN).post(f"{BASE}/{req['id']}/reject", json={"comment": "x" * 1001})
    assert resp.status_code == 422
    # A comment exactly at the limit is accepted.
    req2 = _submit(engine)
    ok = _client(engine, ADMIN).post(f"{BASE}/{req2['id']}/reject", json={"comment": "x" * 1000})
    assert ok.status_code == 200, ok.text
    assert ok.json()["review_comment"] == "x" * 1000


# --------------------------------------------------------------------------- #
# Separation of duties (WBS 3.2: no one may review their OWN request)
# --------------------------------------------------------------------------- #
def test_reviewer_cannot_review_own_request(engine):
    req = _submit(engine, user=REVIEWER)  # a reviewer submits their own request
    own = _client(engine, REVIEWER).post(f"{BASE}/{req['id']}/approve", json={})
    assert own.status_code == 403  # separation of duties
    # A different approver can review it.
    other = _client(engine, REVIEWER2).post(f"{BASE}/{req['id']}/approve", json={})
    assert other.status_code == 200, other.text
    assert other.json()["status"] == "approved"


def test_admin_cannot_review_own_request(engine):
    req = _submit(engine, user=ADMIN)  # SoD binds admin too
    own = _client(engine, ADMIN).post(f"{BASE}/{req['id']}/reject", json={"comment": "no"})
    assert own.status_code == 403
    # Approval gate: a reject must carry a reason (the requester sees it).
    bare = _client(engine, REVIEWER).post(f"{BASE}/{req['id']}/reject", json={})
    assert bare.status_code == 422
    other = _client(engine, REVIEWER).post(
        f"{BASE}/{req['id']}/reject", json={"comment": "not now"}
    )
    assert other.status_code == 200, other.text
    assert other.json()["status"] == "rejected"
    assert other.json()["review_comment"] == "not now"


# --------------------------------------------------------------------------- #
# Cancel (submitter or approver)
# --------------------------------------------------------------------------- #
def test_owner_can_cancel(engine):
    req = _submit(engine, user=AUDITOR)
    resp = _client(engine, AUDITOR).post(f"{BASE}/{req['id']}/cancel", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"


def test_approver_can_cancel_others_request(engine):
    req = _submit(engine, user=AUDITOR)
    resp = _client(engine, REVIEWER).post(f"{BASE}/{req['id']}/cancel", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "cancelled"


def test_unrelated_non_approver_cannot_cancel(engine):
    req = _submit(engine, user=AUDITOR)
    resp = _client(engine, VIEWER).post(f"{BASE}/{req['id']}/cancel", json={})
    assert resp.status_code == 403


# --------------------------------------------------------------------------- #
# List + get scoping
# --------------------------------------------------------------------------- #
def test_list_scopes_to_own_for_non_approver(engine):
    _submit(engine, user=AUDITOR)
    _submit(engine, user=EDITOR)
    # Approver (admin/reviewer) sees both.
    assert len(_client(engine, ADMIN).get(BASE).json()) == 2
    assert len(_client(engine, REVIEWER).get(BASE).json()) == 2
    # Non-approver submitter sees only their own.
    auditor_list = _client(engine, AUDITOR).get(BASE).json()
    assert len(auditor_list) == 1
    assert auditor_list[0]["requested_by_email"] == AUDITOR.email


def test_list_filters_by_status_and_project(engine):
    r1 = _submit(engine, user=AUDITOR, project_id=1)
    _submit(engine, user=AUDITOR, project_id=2)
    _client(engine, REVIEWER).post(f"{BASE}/{r1['id']}/approve", json={})

    approved = _client(engine, ADMIN).get(BASE, params={"status": "approved"}).json()
    assert len(approved) == 1 and approved[0]["status"] == "approved"

    proj2 = _client(engine, ADMIN).get(BASE, params={"project_id": 2}).json()
    assert len(proj2) == 1 and proj2[0]["project_id"] == 2


def test_get_one_access_control(engine):
    req = _submit(engine, user=AUDITOR)
    assert _client(engine, AUDITOR).get(f"{BASE}/{req['id']}").status_code == 200   # owner
    assert _client(engine, ADMIN).get(f"{BASE}/{req['id']}").status_code == 200     # approver
    assert _client(engine, REVIEWER).get(f"{BASE}/{req['id']}").status_code == 200  # approver
    # Viewers observe the whole system read-only (approval gate, product
    # decision 2026-07-11) — they can read any request but never act on it.
    assert _client(engine, VIEWER).get(f"{BASE}/{req['id']}").status_code == 200
    others = _client(engine, PUBLISHER).get(f"{BASE}/{req['id']}")
    assert others.status_code == 403  # non-approver, non-owner, non-viewer


def test_characterization_heal_payload_preserved_for_approval_replay(engine):
    """Release 0 — submit stores the verbatim heal trigger body for Approve & Run."""
    ProjectDB.__table__.create(bind=engine, checkfirst=True)
    AutotagConfigureDB.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as s:
        s.add(ProjectDB(id=1, title="P1", owner=EDITOR.email, project_domain_url="https://example.com"))
        s.add(AutotagConfigureDB(id=10, project_id=1, auto_tag_status="connected"))
        s.commit()

    heal_payload = {
        "row_keys": ["https://example.com::row1"],
        "scenario_ids": ["form_start"],
        "categories": ["Form"],
        "issue_types": ["Form"],
        "heal_url": "https://example.com/apply",
        "publish_environment": "staging",
        "deploy_all_goals": False,
        "original_audit_id": 42,
        "heal_rows": [{"scenario_id": "form_start", "row_key": "row1"}],
    }
    data = _submit(
        engine,
        user=EDITOR,
        action="heal",
        payload=heal_payload,
        deployment_type="adobe",
    )
    assert data["action"] == "heal"
    assert data["runnable"] is True
    assert data["payload"] == heal_payload
    assert data["payload_summary"]["heal_url"] == "https://example.com/apply"
    assert data["payload_summary"]["scenario_ids"] == ["form_start"]

    fetched = _client(engine, ADMIN).get(f"{BASE}/{data['id']}").json()
    assert fetched["payload"] == heal_payload
    assert fetched["payload"]["heal_rows"][0]["scenario_id"] == "form_start"


def test_release2_editor_submit_admin_approve_then_run_outcome(engine):
    """Release 2 — editor files heal → admin approves → consume/run stamps outcome."""
    from core.governance.deploy_authz import (
        RUN_COMPLETED,
        consume_approved_request,
        record_deploy_request_run_outcome,
    )

    ProjectDB.__table__.create(bind=engine, checkfirst=True)
    AutotagConfigureDB.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as s:
        s.add(ProjectDB(id=1, title="P1", owner=EDITOR.email, project_domain_url="https://example.com"))
        s.add(AutotagConfigureDB(id=10, project_id=1, auto_tag_status="connected"))
        s.commit()

    heal_payload = {
        "row_keys": ["https://example.com::row1"],
        "scenario_ids": ["form_start"],
        "categories": ["Form"],
        "issue_types": ["Form"],
        "heal_url": "https://example.com/apply",
    }
    pending = _submit(
        engine,
        user=EDITOR,
        action="heal",
        payload=heal_payload,
        deployment_type="adobe",
    )
    assert pending["status"] == "pending"
    assert pending["action"] == "heal"
    assert pending["runnable"] is True
    assert pending["run_status"] is None

    approved = _client(engine, ADMIN).post(f"{BASE}/{pending['id']}/approve", json={"comment": "ok"})
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "approved"
    assert body["reviewed_by_email"] == ADMIN.email
    assert body["run_status"] is None

    with Session(engine) as s:
        consumed = consume_approved_request(
            s,
            pending["id"],
            config_id=10,
            action="heal",
            implementation_id="adobe_impl_run_1",
        )
        assert consumed.implementation_id == "adobe_impl_run_1"
        assert consumed.run_status == "running"

    with Session(engine) as s:
        ok = record_deploy_request_run_outcome(
            pending["id"],
            run_status=RUN_COMPLETED,
            implementation_id="adobe_impl_run_1",
            db=s,
        )
        assert ok is True
        row = s.get(DeployRequestDB, pending["id"])
        assert row.run_status == RUN_COMPLETED
        assert row.implementation_id == "adobe_impl_run_1"
        assert row.run_completed_at is not None

    fetched = _client(engine, ADMIN).get(f"{BASE}/{pending['id']}").json()
    assert fetched["status"] == "approved"
    assert fetched["run_status"] == "completed"
    assert fetched["implementation_id"] == "adobe_impl_run_1"


def test_release2_rollback_request_follows_same_approval_gate(engine):
    ProjectDB.__table__.create(bind=engine, checkfirst=True)
    AutotagConfigureDB.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as s:
        s.add(ProjectDB(id=1, title="P1", owner=EDITOR.email, project_domain_url="https://example.com"))
        s.add(AutotagConfigureDB(id=10, project_id=1, auto_tag_status="connected"))
        s.commit()

    pending = _submit(
        engine,
        user=EDITOR,
        action="rollback",
        payload={"implementation_id": "adobe_impl_1", "include_base": False},
        deployment_type="adobe",
    )
    assert pending["status"] == "pending"
    assert pending["action"] == "rollback"
    assert pending["runnable"] is True

    approved = _client(engine, ADMIN).post(f"{BASE}/{pending['id']}/approve", json={})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["action"] == "rollback"


def test_release2_cancelled_request_cannot_be_approved_or_consumed(engine):
    from core.governance.deploy_authz import consume_approved_request
    from fastapi import HTTPException

    ProjectDB.__table__.create(bind=engine, checkfirst=True)
    AutotagConfigureDB.__table__.create(bind=engine, checkfirst=True)
    with Session(engine) as s:
        s.add(ProjectDB(id=1, title="P1", owner=EDITOR.email, project_domain_url="https://example.com"))
        s.add(AutotagConfigureDB(id=10, project_id=1, auto_tag_status="connected"))
        s.commit()

    pending = _submit(
        engine,
        user=EDITOR,
        action="heal",
        payload={"row_keys": ["r1"], "scenario_ids": ["s1"]},
    )
    cancelled = _client(engine, EDITOR).post(f"{BASE}/{pending['id']}/cancel", json={})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    again = _client(engine, ADMIN).post(f"{BASE}/{pending['id']}/approve", json={})
    assert again.status_code == 409

    with Session(engine) as s:
        try:
            consume_approved_request(
                s,
                pending["id"],
                config_id=10,
                action="heal",
                implementation_id="should_not_run",
            )
            raised = False
        except HTTPException as exc:
            raised = True
            assert exc.status_code == 409
        assert raised is True
