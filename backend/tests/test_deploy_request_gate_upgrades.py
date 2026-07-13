"""Queue-endpoint upgrades for the approval gate (P1/P3/P4 + audit fixes).

Covers: submit-time placeholder configs and project-access enforcement,
viewer read-only queue visibility, id-or-email own-request scoping, the
persisted-run-outcome serialization (+ project_title / project_connected
enrichment for the Approve & Run grey-out), the concurrent-decision guard,
and the startup reconciliation sweep.
"""

import json

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from database import get_db
from middleware.jwt_auth import get_current_user
from models import ActivityLogDB, AutotagConfigureDB, DeployRequestDB, ProjectDB, UserDB
from controllers import deploy_request_controller as deploy_request_routes
from core.governance.deploy_run_reconciliation import reconcile_interrupted_deploy_runs

BASE = "/api/deploy-requests"


def _user(uid, role, email):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


ADMIN = _user(1, "admin", "admin@example.com")
EDITOR = _user(2, "editor", "editor@example.com")
VIEWER = _user(3, "viewer", "viewer@example.com")
OTHER_EDITOR = _user(4, "editor", "other-editor@example.com")


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (DeployRequestDB, AutotagConfigureDB, ProjectDB, ActivityLogDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="Editor Site", owner="editor@example.com"))
        s.add(ProjectDB(id=2, title="Other Site", owner="other-editor@example.com"))
        s.commit()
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


def _heal_body(project_id=1, config_id=None, **payload_extra):
    body = {
        "project_id": project_id,
        "deployment_type": "adobe",
        "action": "heal",
        "payload": {
            "project_id": project_id,
            "heal_url": "https://site.example/",
            "row_keys": ["https://site.example/::cat::scenario::0"],
            **payload_extra,
        },
    }
    if config_id is not None:
        body["config_id"] = config_id
    return body


def _seed_config(engine, project_id=1, schema=None, **overrides):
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


# --------------------------------------------------------------------------- #
# Submit: P3 placeholder + project access + config validation
# --------------------------------------------------------------------------- #
def test_editor_request_files_on_unconnected_project_via_placeholder(engine):
    resp = _client(engine, EDITOR).post(BASE, json=_heal_body())
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["config_id"]  # a config was materialized at submit time
    with Session(engine) as s:
        cfg = s.get(AutotagConfigureDB, data["config_id"])
        assert cfg.project_id == 1
        assert cfg.auto_tag_status == "pending_connection"


def test_submit_without_config_reuses_projects_newest_config(engine):
    _seed_config(engine, schema={"client_secret": "s1"})
    newest = _seed_config(engine, schema={"client_secret": "s2"})
    resp = _client(engine, EDITOR).post(BASE, json=_heal_body())
    assert resp.status_code == 200, resp.text
    assert resp.json()["config_id"] == newest.id
    with Session(engine) as s:
        count = len(s.exec(select(AutotagConfigureDB)).all())
    assert count == 2  # no extra placeholder created


def test_editor_cannot_file_against_someone_elses_project(engine):
    resp = _client(engine, EDITOR).post(BASE, json=_heal_body(project_id=2))
    assert resp.status_code == 403


def test_admin_can_file_against_any_project(engine):
    resp = _client(engine, ADMIN).post(BASE, json=_heal_body(project_id=2))
    assert resp.status_code == 200, resp.text


def test_submit_validates_config_belongs_to_project(engine):
    foreign = _seed_config(engine, project_id=2)
    resp = _client(engine, EDITOR).post(BASE, json=_heal_body(config_id=foreign.id))
    assert resp.status_code == 400
    resp = _client(engine, EDITOR).post(BASE, json=_heal_body(config_id=999))
    assert resp.status_code == 404


def test_submit_unknown_project_is_404(engine):
    resp = _client(engine, ADMIN).post(BASE, json=_heal_body(project_id=99))
    assert resp.status_code == 404


# --------------------------------------------------------------------------- #
# Serialization: persisted run outcome + reviewer context
# --------------------------------------------------------------------------- #
def test_serialized_timestamps_carry_a_utc_offset(engine):
    """The DB column is naive (DATETIME strips tzinfo) but writes are UTC —
    without a re-attached offset browsers parse the ISO string as LOCAL time
    (live 2026-07-12: request cards showed UTC, 5.5 h behind IST)."""
    data = _client(engine, EDITOR).post(BASE, json=_heal_body()).json()
    for field in ("created_at", "updated_at"):
        assert data[field] and ("+00:00" in data[field] or data[field].endswith("Z")), (
            f"{field} must be timezone-aware: {data[field]!r}"
        )


def test_serialization_carries_action_payload_summary_and_run_fields(engine):
    _seed_config(engine, schema={"client_secret": "connected"})
    resp = _client(engine, EDITOR).post(
        BASE, json=_heal_body(categories=["Interaction Tracking Audit"], scenario_ids=["s1"])
    )
    data = resp.json()
    assert data["action"] == "heal"
    assert data["runnable"] is True
    assert data["run_status"] is None
    summary = data["payload_summary"]
    assert summary["heal_url"] == "https://site.example/"
    assert summary["row_count"] == 1
    assert summary["row_keys"] == ["https://site.example/::cat::scenario::0"]
    assert summary["categories"] == ["Interaction Tracking Audit"]

    listed = _client(engine, EDITOR).get(BASE).json()[0]
    assert listed["project_title"] == "Editor Site"
    assert listed["project_connected"] is True  # P1: Approve & Run enabled


def test_project_connected_false_until_a_real_connection_exists(engine):
    _client(engine, EDITOR).post(BASE, json=_heal_body())  # placeholder only
    listed = _client(engine, EDITOR).get(BASE).json()[0]
    assert listed["project_connected"] is False  # P1: Approve & Run greyed out
    assert listed["project_title"] == "Editor Site"


def test_legacy_actionless_rows_serialize_unrunnable(engine):
    cfg = _seed_config(engine)
    with Session(engine) as s:
        s.add(
            DeployRequestDB(
                project_id=1, config_id=cfg.id, status="pending",
                requested_by_email="editor@example.com",
            )
        )
        s.commit()
    listed = _client(engine, ADMIN).get(BASE).json()[0]
    assert listed["action"] is None
    assert listed["runnable"] is False
    assert listed["payload_summary"] is None


# --------------------------------------------------------------------------- #
# List scoping: viewer reads all; own-rows match id OR email
# --------------------------------------------------------------------------- #
def test_viewer_sees_every_request_read_only(engine):
    _client(engine, EDITOR).post(BASE, json=_heal_body())
    _client(engine, ADMIN).post(BASE, json=_heal_body(project_id=2))
    rows = _client(engine, VIEWER).get(BASE).json()
    assert len(rows) == 2
    # ...but cannot decide anything.
    decision = _client(engine, VIEWER).post(f"{BASE}/{rows[0]['id']}/approve", json={})
    assert decision.status_code == 403


def test_own_requests_survive_an_email_rename(engine):
    req = _client(engine, EDITOR).post(BASE, json=_heal_body()).json()
    with Session(engine) as s:
        row = s.get(DeployRequestDB, req["id"])
        row.requested_by_email = "old-address@example.com"  # admin renamed the user
        s.add(row)
        s.commit()
    rows = _client(engine, EDITOR).get(BASE).json()
    assert [r["id"] for r in rows] == [req["id"]]  # matched via requested_by_user_id

    assert _client(engine, OTHER_EDITOR).get(BASE).json() == []


# --------------------------------------------------------------------------- #
# Concurrent decisions: exactly one terminal outcome
# --------------------------------------------------------------------------- #
def test_concurrent_decisions_second_writer_409s(engine):
    req = _client(engine, EDITOR).post(BASE, json=_heal_body()).json()

    session_a = Session(engine)
    session_b = Session(engine)
    try:
        session_a.get(DeployRequestDB, req["id"])  # warm A's identity map (stale later)
        deploy_request_routes._decide(
            session_b, req["id"], "reject", "no", ADMIN, sender=lambda *a, **k: True
        )
        with pytest.raises(HTTPException) as exc:
            deploy_request_routes._decide(
                session_a, req["id"], "approve", None, ADMIN, sender=lambda *a, **k: True
            )
        assert exc.value.status_code == 409
    finally:
        session_a.close()
        session_b.close()

    with Session(engine) as s:
        assert s.get(DeployRequestDB, req["id"]).status == "rejected"  # first writer won


# --------------------------------------------------------------------------- #
# Startup reconciliation (B10)
# --------------------------------------------------------------------------- #
def test_reconciliation_fails_out_dead_runs_and_spares_healthy_rows(engine):
    stuck_cfg = _seed_config(engine, auto_tag_status="implementing")
    healthy_cfg = _seed_config(engine, auto_tag_status="completed")
    with Session(engine) as s:
        dead_running = DeployRequestDB(
            project_id=1, config_id=stuck_cfg.id, status="approved", action="heal",
            implementation_id="impl_dead", run_status="running",
            requested_by_email="editor@example.com",
        )
        dead_unstamped = DeployRequestDB(
            project_id=1, config_id=stuck_cfg.id, status="approved", action="heal",
            implementation_id="impl_dead2", run_status=None,
            requested_by_email="editor@example.com",
        )
        finished = DeployRequestDB(
            project_id=1, config_id=healthy_cfg.id, status="approved", action="heal",
            implementation_id="impl_ok", run_status="completed",
            requested_by_email="editor@example.com",
        )
        unconsumed = DeployRequestDB(
            project_id=1, config_id=healthy_cfg.id, status="approved", action="heal",
            requested_by_email="editor@example.com",
        )
        for row in (dead_running, dead_unstamped, finished, unconsumed):
            s.add(row)
        s.commit()
        ids = (dead_running.id, dead_unstamped.id, finished.id, unconsumed.id)

    with Session(engine) as s:
        counts = reconcile_interrupted_deploy_runs(s)
    assert counts == {"configs_failed": 1, "requests_failed": 2}

    with Session(engine) as s:
        assert s.get(AutotagConfigureDB, stuck_cfg.id).auto_tag_status == "failed"
        assert s.get(AutotagConfigureDB, healthy_cfg.id).auto_tag_status == "completed"
        assert s.get(DeployRequestDB, ids[0]).run_status == "failed"
        assert s.get(DeployRequestDB, ids[1]).run_status == "failed"
        assert s.get(DeployRequestDB, ids[1]).run_completed_at is not None
        assert s.get(DeployRequestDB, ids[2]).run_status == "completed"  # untouched
        assert s.get(DeployRequestDB, ids[3]).run_status is None  # stranded approval stays runnable

    # Idempotent: a second sweep finds nothing.
    with Session(engine) as s:
        assert reconcile_interrupted_deploy_runs(s) == {
            "configs_failed": 0,
            "requests_failed": 0,
        }
