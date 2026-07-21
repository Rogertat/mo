"""Tests for the post-deploy re-check (WBS 3.3).

Unit: the pure ``evaluate_recheck`` verdict mapping (no browser/DB).
Integration: the ``/recheck`` + ``/rechecks`` routes with a STUBBED scan runner
(the real Playwright run against a live tagged URL is deferred — no test URL),
over in-memory SQLite (the WBS 1.1 pattern).
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from database import get_db
from middleware.jwt_auth import get_current_user
from models import (
    ActivityLogDB,
    DeployRequestDB,
    DeployRequestRecheckDB,
    ProjectDB,
    UserDB,
)
from controllers import deploy_request_controller as deploy_request_routes
from controllers.deploy_request_controller import get_scan_runner
from core.deploy.recheck import (
    ERROR,
    FAILED,
    PASSED,
    RecheckVerdict,
    evaluate_recheck,
    extract_detection_flags,
    normalize_deployment_type,
)


# =========================================================================== #
# Unit — evaluate_recheck (pure)
# =========================================================================== #
def test_adobe_passes_on_websdk():
    v = evaluate_recheck("adobe", {"websdk_detected": True})
    assert v.status == PASSED
    assert v.expected_signal == "adobe"
    assert v.detected["websdk_detected"] is True
    assert "websdk_detected" in v.summary


def test_adobe_passes_on_launch_container_only():
    v = evaluate_recheck("adobe", {"launch_container_detected": True, "websdk_detected": False})
    assert v.status == PASSED


def test_adobe_fails_when_no_adobe_signal():
    # Only GA present -> an Adobe deploy is NOT validated.
    v = evaluate_recheck("adobe", {"ga_detected": True, "gtm_detected": True})
    assert v.status == FAILED
    assert v.expected_signal == "adobe"


def test_gtm_passes_on_gtm_detected():
    v = evaluate_recheck("gtm", {"gtm_detected": True})
    assert v.status == PASSED
    assert v.expected_signal == "gtm"


def test_gtm_fails_when_absent():
    v = evaluate_recheck("gtm", {"websdk_detected": True})  # adobe present, gtm absent
    assert v.status == FAILED


def test_scan_error_yields_error_status():
    v = evaluate_recheck("adobe", None, scan_error="browser crashed")
    assert v.status == ERROR
    assert "browser crashed" in v.summary


def test_unknown_deployment_type_is_error():
    v = evaluate_recheck("shopify", {"websdk_detected": True})
    assert v.status == ERROR


def test_extract_detection_flags_tolerates_none():
    flags = extract_detection_flags(None)
    assert flags == {
        "websdk_detected": False,
        "launch_container_detected": False,
        "gtm_detected": False,
        "ga_detected": False,
    }


@pytest.mark.parametrize("raw,expected", [("  Adobe ", "adobe"), ("GTM", "gtm"), (None, "")])
def test_normalize_deployment_type(raw, expected):
    assert normalize_deployment_type(raw) == expected


def test_verdict_to_dict_shape():
    d = RecheckVerdict(status=PASSED, expected_signal="adobe", detected={"x": True}, summary="ok").to_dict()
    assert d == {"status": PASSED, "expected_signal": "adobe", "detected": {"x": True}, "summary": "ok"}


# =========================================================================== #
# Integration — recheck routes (stubbed scanner)
# =========================================================================== #
BASE = "/api/deploy-requests"


def _user(uid, role, email):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


ADMIN = _user(1, "admin", "admin@example.com")
REVIEWER = _user(2, "reviewer", "rev@example.com")
AUDITOR = _user(4, "auditor", "auditor@example.com")
VIEWER = _user(7, "viewer", "viewer@example.com")


@pytest.fixture(autouse=True)
def _presence_recheck_only(monkeypatch):
    """Keep integration tests on the presence-scan path (proof re-check has its own suite)."""
    monkeypatch.delenv("AEP_HEAL_RECHECK_ENABLED", raising=False)
    monkeypatch.delenv("HEAL_RECHECK_PROOF_ENABLED", raising=False)


def _stub(result=None, raises=None):
    def runner(url, scan_session_id):
        assert url and scan_session_id  # the route passes both
        if raises:
            raise RuntimeError(raises)
        return result or {}
    return runner


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (ProjectDB, DeployRequestDB, DeployRequestRecheckDB, ActivityLogDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:
        s.add(ProjectDB(id=1, title="P1", project_domain_url="https://example.com"))
        s.add(ProjectDB(id=2, title="P2", project_domain_url=None))  # no deployed URL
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


def _approved_request(engine, project_id=1, deployment_type="adobe", impl_id=None):
    sub = _client(engine, AUDITOR).post(
        BASE, json={"project_id": project_id, "config_id": 10, "deployment_type": deployment_type}
    )
    assert sub.status_code == 200, sub.text
    rid = sub.json()["id"]
    appr = _client(engine, REVIEWER).post(f"{BASE}/{rid}/approve", json={})
    assert appr.status_code == 200, appr.text
    if impl_id is not None:
        with Session(engine) as s:
            row = s.get(DeployRequestDB, rid)
            row.implementation_id = impl_id
            s.add(row)
            s.commit()
    return rid


def test_recheck_passes_and_links_to_request(engine):
    rid = _approved_request(engine, impl_id="impl_42")
    client = _client(engine, REVIEWER, scan_runner=_stub({"websdk_detected": True}))
    resp = client.post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "passed"
    assert data["expected_signal"] == "adobe"
    assert data["deploy_request_id"] == rid              # linkage
    assert data["implementation_id"] == "impl_42"        # 3.1 hook copied
    assert data["url"] == "https://example.com"
    assert data["detected"]["websdk_detected"] is True
    assert data["completed_at"] is not None


def test_recheck_fails_when_signal_absent(engine):
    rid = _approved_request(engine)
    resp = _client(engine, REVIEWER, scan_runner=_stub({})).post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "failed"


def test_recheck_gtm_deploy(engine):
    rid = _approved_request(engine, deployment_type="gtm")
    resp = _client(engine, REVIEWER, scan_runner=_stub({"gtm_detected": True})).post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "passed"
    assert body["expected_signal"] == "gtm"


def test_recheck_records_error_when_scan_raises(engine):
    rid = _approved_request(engine)
    resp = _client(engine, REVIEWER, scan_runner=_stub(raises="boom")).post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "error"
    assert "boom" in body["summary"]


def test_recheck_requires_approved_request(engine):
    # A pending (not yet approved) request cannot be re-checked.
    sub = _client(engine, AUDITOR).post(
        BASE, json={"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    )
    rid = sub.json()["id"]
    resp = _client(engine, REVIEWER, scan_runner=_stub({"websdk_detected": True})).post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 409


def test_recheck_requires_project_url(engine):
    rid = _approved_request(engine, project_id=2)  # project 2 has no domain url
    resp = _client(engine, REVIEWER, scan_runner=_stub({"websdk_detected": True})).post(f"{BASE}/{rid}/recheck")
    assert resp.status_code == 400


def test_recheck_permission(engine):
    rid = _approved_request(engine)  # owned by AUDITOR
    stub = _stub({"websdk_detected": True})
    # Owner can re-check.
    assert _client(engine, AUDITOR, scan_runner=stub).post(f"{BASE}/{rid}/recheck").status_code == 200
    # Approver can re-check.
    assert _client(engine, ADMIN, scan_runner=stub).post(f"{BASE}/{rid}/recheck").status_code == 200
    # Unrelated non-approver cannot.
    assert _client(engine, VIEWER, scan_runner=stub).post(f"{BASE}/{rid}/recheck").status_code == 403


def test_list_rechecks(engine):
    rid = _approved_request(engine)
    stub = _stub({"websdk_detected": True})
    _client(engine, REVIEWER, scan_runner=stub).post(f"{BASE}/{rid}/recheck")
    _client(engine, REVIEWER, scan_runner=stub).post(f"{BASE}/{rid}/recheck")
    listed = _client(engine, AUDITOR).get(f"{BASE}/{rid}/rechecks").json()
    assert len(listed) == 2
    assert all(r["deploy_request_id"] == rid for r in listed)


def test_list_rechecks_permission(engine):
    rid = _approved_request(engine)
    assert _client(engine, VIEWER).get(f"{BASE}/{rid}/rechecks").status_code == 403


def test_recheck_writes_activity_log(engine):
    rid = _approved_request(engine)
    _client(engine, REVIEWER, scan_runner=_stub({"websdk_detected": True})).post(f"{BASE}/{rid}/recheck")
    with Session(engine) as s:
        logs = s.query(ActivityLogDB).all()
    assert any(l.action == "DEPLOY_REQUEST_RECHECK" for l in logs)


def test_characterization_manual_recheck_response_keys_accepted(engine):
    """Release 0 — lock the manual re-check response contract consumers already accept."""
    rid = _approved_request(engine, impl_id="impl_char")
    resp = _client(engine, REVIEWER, scan_runner=_stub({"websdk_detected": True})).post(
        f"{BASE}/{rid}/recheck"
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    required = {
        "status",
        "expected_signal",
        "deploy_request_id",
        "implementation_id",
        "url",
        "detected",
        "completed_at",
        "summary",
    }
    assert required.issubset(body.keys())
    assert body["status"] in {"passed", "failed", "error"}
    assert isinstance(body["detected"], dict)
