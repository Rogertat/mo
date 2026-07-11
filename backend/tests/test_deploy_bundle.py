"""Tests for the deploy-request download package (WBS 3.4).

Unit: the pure bundle builders (manifest assembly, summary text, zip bytes).
Integration: ``GET /api/deploy-requests/{id}/bundle`` over the real
submit -> approve -> recheck -> download flow, in-memory SQLite. Reads existing
data only; nothing is persisted (the bundle is streamed).
"""

import io
import json
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from database import get_db
from middleware.jwt_auth import get_current_user
from models import (
    ActivityLogDB,
    AutotagConfigureDB,
    DeployRequestDB,
    DeployRequestRecheckDB,
    ProjectDB,
    UserDB,
)
from controllers import deploy_request_controller as deploy_request_routes
from controllers.deploy_request_controller import get_scan_runner
from core.deploy.bundle import (
    MANIFEST_NAME,
    SUMMARY_NAME,
    build_deploy_bundle,
    bundle_to_zip_bytes,
    render_summary_text,
)


# =========================================================================== #
# Unit — pure builders
# =========================================================================== #
def _sample_manifest():
    return build_deploy_bundle(
        deploy_request={"id": 5, "project_id": 1, "status": "approved", "deployment_type": "adobe"},
        rechecks=[{"id": 1, "status": "passed", "expected_signal": "adobe", "summary": "ok"}],
        activity_log=[{"created_at": "t", "action": "DEPLOY_REQUEST_SUBMIT", "actor_email": "a@x", "description": "d"}],
        execution_log={"config_id": 10, "deployment_status": "completed"},
        generated_at="2026-06-25T00:00:00",
    )


def test_build_deploy_bundle_structure():
    m = _sample_manifest()
    assert m["bundle_version"] == "1.0"
    assert m["deploy_request"]["id"] == 5
    assert m["audit_results"]["count"] == 1
    assert m["audit_results"]["rechecks"][0]["status"] == "passed"
    assert m["deploy_log"]["activity_count"] == 1
    assert m["deploy_execution_log"]["config_id"] == 10


def test_build_deploy_bundle_defaults_empty_lists():
    m = build_deploy_bundle(deploy_request={"id": 1}, generated_at="t")
    assert m["audit_results"] == {"count": 0, "rechecks": []}
    assert m["deploy_log"] == {"activity_count": 0, "activity": []}
    assert m["deploy_execution_log"] is None


def test_render_summary_text_contains_key_facts():
    text = render_summary_text(_sample_manifest())
    assert "Request #5" in text
    assert "Audit results (re-checks): 1" in text
    assert "passed" in text
    assert "DEPLOY_REQUEST_SUBMIT" in text
    assert "config 10" in text


def test_bundle_to_zip_bytes_is_valid_zip_with_members():
    data = bundle_to_zip_bytes(_sample_manifest())
    zf = zipfile.ZipFile(io.BytesIO(data))
    assert set(zf.namelist()) == {MANIFEST_NAME, SUMMARY_NAME}
    manifest = json.loads(zf.read(MANIFEST_NAME))
    assert manifest["deploy_request"]["id"] == 5
    assert zf.read(SUMMARY_NAME).decode()  # non-empty


# =========================================================================== #
# Integration — the /bundle route
# =========================================================================== #
BASE = "/api/deploy-requests"


def _user(uid, role, email):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


ADMIN = _user(1, "admin", "admin@example.com")
REVIEWER = _user(2, "reviewer", "rev@example.com")
AUDITOR = _user(4, "auditor", "auditor@example.com")
VIEWER = _user(7, "viewer", "viewer@example.com")


def _stub_scan(result):
    def runner(url, scan_session_id):
        return result
    return runner


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (ProjectDB, DeployRequestDB, DeployRequestRecheckDB, ActivityLogDB, AutotagConfigureDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="P1", project_domain_url="https://example.com"))
        s.add(
            AutotagConfigureDB(
                id=10,
                project_id=1,
                implementation_logs=json.dumps([{"step": "auth", "status": "completed"}]),
                completion_details={"datastream_id": "ds123"},
                deployment_status="completed",
                auto_tag_status="completed",
            )
        )
        s.commit()
    yield eng
    eng.dispose()


def _client(engine, user, scan_runner=None):
    app = FastAPI()
    app.include_router(deploy_request_routes.router)

    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_current_user] = lambda: user
    if scan_runner is not None:
        app.dependency_overrides[get_scan_runner] = lambda: scan_runner
    return TestClient(app)


def _full_flow(engine, config_id=10):
    """auditor submits -> reviewer approves -> reviewer re-checks (websdk)."""
    rid = _client(engine, AUDITOR).post(
        BASE, json={"project_id": 1, "config_id": config_id, "deployment_type": "adobe"}
    ).json()["id"]
    assert _client(engine, REVIEWER).post(f"{BASE}/{rid}/approve", json={}).status_code == 200
    rc = _client(engine, REVIEWER, scan_runner=_stub_scan({"websdk_detected": True})).post(
        f"{BASE}/{rid}/recheck"
    )
    assert rc.status_code == 200, rc.text
    return rid


def _open_bundle(resp):
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"
    assert f"attachment;" in resp.headers["content-disposition"]
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    return zf, json.loads(zf.read(MANIFEST_NAME))


def test_bundle_contains_request_rechecks_log_and_execution(engine):
    rid = _full_flow(engine)
    zf, manifest = _open_bundle(_client(engine, REVIEWER).get(f"{BASE}/{rid}/bundle"))

    assert set(zf.namelist()) == {MANIFEST_NAME, SUMMARY_NAME}
    assert manifest["deploy_request"]["id"] == rid
    assert manifest["deploy_request"]["status"] == "approved"
    # audit results = the 3.3 recheck
    assert manifest["audit_results"]["count"] == 1
    assert manifest["audit_results"]["rechecks"][0]["status"] == "passed"
    # deploy log = activity trail for this request
    actions = {a["action"] for a in manifest["deploy_log"]["activity"]}
    assert {"DEPLOY_REQUEST_SUBMIT", "DEPLOY_REQUEST_APPROVE", "DEPLOY_REQUEST_RECHECK"} <= actions
    assert all(a["details"]["deploy_request_id"] == rid for a in manifest["deploy_log"]["activity"])
    # execution log from the linked config
    assert manifest["deploy_execution_log"]["config_id"] == 10
    assert manifest["deploy_execution_log"]["implementation_logs"][0]["step"] == "auth"


def test_bundle_execution_log_none_when_no_config(engine):
    # config_id 999 has no autotag_configure row -> execution log is None.
    rid = _client(engine, AUDITOR).post(
        BASE, json={"project_id": 1, "config_id": 999, "deployment_type": "adobe"}
    ).json()["id"]
    _client(engine, REVIEWER).post(f"{BASE}/{rid}/approve", json={})
    _zf, manifest = _open_bundle(_client(engine, AUDITOR).get(f"{BASE}/{rid}/bundle"))
    assert manifest["deploy_execution_log"] is None
    assert manifest["audit_results"]["count"] == 0


def test_bundle_filename_and_owner_access(engine):
    rid = _full_flow(engine)
    resp = _client(engine, AUDITOR).get(f"{BASE}/{rid}/bundle")  # owner
    assert resp.status_code == 200
    assert f"deploy-request-{rid}-bundle.zip" in resp.headers["content-disposition"]


def test_bundle_forbidden_for_unrelated_user(engine):
    rid = _full_flow(engine)
    assert _client(engine, VIEWER).get(f"{BASE}/{rid}/bundle").status_code == 403


def test_bundle_404_for_missing_request(engine):
    assert _client(engine, ADMIN).get(f"{BASE}/9999/bundle").status_code == 404


def test_bundle_download_writes_activity_log(engine):
    rid = _full_flow(engine)
    _client(engine, REVIEWER).get(f"{BASE}/{rid}/bundle")
    with Session(engine) as s:
        logs = s.query(ActivityLogDB).all()
    assert any(l.action == "DEPLOY_REQUEST_BUNDLE_DOWNLOAD" for l in logs)
