"""Config-read hardening + configure-endpoint gate tests (approval gate).

- every autotag config-read GET (and the status polls) requires a login;
- secrets are masked ("***") out of every config-bearing response;
- /by-project carries completion_details (cross-browser heal-state source);
- /configure + /gtm/configure are admin-only (P2: only admins connect);
- /gtm/configure UPSERTs the project's newest config row (P3: an editor's
  placeholder gets filled, pending requests keep their config_id) and
  preserves stored heal histories.
"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine, select

from database import get_db
from main import app
from middleware.jwt_auth import get_current_user
from models import AutotagConfigureDB, AutotagDB, ProjectDB, UserDB
from controllers import autotag_controller as routes
from core.deploy.credential_masking import CREDENTIAL_MASK, mask_credentials_deep

BASE = "/api/autotag"

ADMIN = UserDB(id=1, name="admin", email="admin@example.com", role="admin", hashed_password="x")
EDITOR = UserDB(id=2, name="editor", email="editor@example.com", role="editor", hashed_password="x")


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (AutotagDB, AutotagConfigureDB, ProjectDB):
        model.__table__.create(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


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


def _seed_project(engine, project_id=1):
    with Session(engine) as s:
        s.add(ProjectDB(id=project_id, title="Demo", owner="admin@example.com"))
        s.commit()


def _seed_configure_row(engine, project_id=1, schema=None, completion=None, **overrides):
    with Session(engine) as s:
        cfg = AutotagConfigureDB(
            project_id=project_id,
            auto_tag_schema_details=json.dumps(schema) if schema is not None else None,
            completion_details=completion,
            **overrides,
        )
        s.add(cfg)
        s.commit()
        s.refresh(cfg)
        return cfg


def _seed_autotag_row(engine, project_id=1):
    with Session(engine) as s:
        row = AutotagDB(
            project_id=project_id,
            name="Legacy Config",
            ims="ims-na1.adobelogin.com",
            client_id="cid-legacy",
            client_secret="sec-legacy-raw",
            scopes="AdobeID,openid",
            company_id="CO1",
            property_id="PR1",
            report_suite_dev="dev",
            report_suite_staging="stg",
            report_suite_prod="prod",
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return row


# --------------------------------------------------------------------------- #
# mask_credentials_deep unit behavior
# --------------------------------------------------------------------------- #
def test_mask_credentials_deep_masks_nested_secrets_only():
    payload = {
        "client_secret": "raw",
        "client_id": "visible",
        "nested": {"gtm_refresh_token": "raw", "list": [{"access_token": "raw"}]},
        "empty_secret": {"client_secret": ""},
        "row_keys": ["a::b::c::0"],
    }
    masked = mask_credentials_deep(payload)
    assert masked["client_secret"] == CREDENTIAL_MASK
    assert masked["client_id"] == "visible"
    assert masked["nested"]["gtm_refresh_token"] == CREDENTIAL_MASK
    assert masked["nested"]["list"][0]["access_token"] == CREDENTIAL_MASK
    assert masked["empty_secret"]["client_secret"] == ""  # absence stays visible
    assert masked["row_keys"] == ["a::b::c::0"]
    assert payload["client_secret"] == "raw"  # input untouched


# --------------------------------------------------------------------------- #
# Auth on the read surface
# --------------------------------------------------------------------------- #
ANON_GETS = [
    "/",
    "/active-implementations",
    "/1",
    "/project/1",
    "/stats/summary",
    "/by-project/1",
    "/1/adobe-config",
    "/implementation-status/impl_x",
]


@pytest.mark.parametrize("path", ANON_GETS)
def test_anonymous_config_reads_are_401(engine, path):
    assert _client(engine, None).get(f"{BASE}{path}").status_code == 401


def test_anonymous_poll_status_is_401(engine):
    resp = _client(engine, None).post(f"{BASE}/poll-implementation-status/impl_x")
    assert resp.status_code == 401


# --------------------------------------------------------------------------- #
# Masking on the read surface
# --------------------------------------------------------------------------- #
def test_by_project_masks_secrets_and_returns_completion_details(engine):
    _seed_project(engine)
    _seed_configure_row(
        engine,
        schema={
            "client_id": "cid",
            "client_secret": "sec-raw-adobe",
            "gtm_client_secret": "sec-raw-gtm",
            "gtm_refresh_token": "tok-raw-gtm",
            "property_id": "PR1",
        },
        completion={"aep_heal_manifest": {"created": {"rules": []}, "property_id": "PR1"}},
    )

    resp = _client(engine, EDITOR).get(f"{BASE}/by-project/1")

    assert resp.status_code == 200, resp.text
    for raw in ("sec-raw-adobe", "sec-raw-gtm", "tok-raw-gtm"):
        assert raw not in resp.text
    config = resp.json()["configurations"][0]
    schema = config["auto_tag_schema_details"]
    assert schema["client_secret"] == CREDENTIAL_MASK
    assert schema["gtm_client_secret"] == CREDENTIAL_MASK
    assert schema["gtm_refresh_token"] == CREDENTIAL_MASK
    assert schema["client_id"] == "cid"  # non-secrets untouched
    assert config["completion_details"]["aep_heal_manifest"]["property_id"] == "PR1"


def test_autotag_detail_and_lists_mask_client_secret(engine):
    _seed_project(engine)
    row = _seed_autotag_row(engine)

    client = _client(engine, EDITOR)
    for path in (f"/{row.id}", "/", "/project/1"):
        resp = client.get(f"{BASE}{path}")
        assert resp.status_code == 200, f"{path}: {resp.text}"
        assert "sec-legacy-raw" not in resp.text
        assert CREDENTIAL_MASK in resp.text


# --------------------------------------------------------------------------- #
# Configure endpoints: admin-only (P2)
# --------------------------------------------------------------------------- #
def test_configure_endpoints_are_admin_only(engine):
    client = _client(engine, EDITOR)
    resp = client.post(f"{BASE}/configure", json={"project_id": 1})
    assert resp.status_code == 403
    assert "admins manage platform connections" in resp.json()["detail"]

    resp = client.post(
        f"{BASE}/gtm/configure",
        json={"project_id": 1, "auto_tag_schema_details": _gtm_schema_body()},
    )
    assert resp.status_code == 403


def test_configure_endpoints_reject_anonymous(engine):
    client = _client(engine, None)
    assert client.post(f"{BASE}/configure", json={"project_id": 1}).status_code == 401
    assert (
        client.post(
            f"{BASE}/gtm/configure",
            json={"project_id": 1, "auto_tag_schema_details": _gtm_schema_body()},
        ).status_code
        == 401
    )


# --------------------------------------------------------------------------- #
# GTM configure UPSERT (P3)
# --------------------------------------------------------------------------- #
def _gtm_schema_body():
    return {
        "gtm_account_id": "acc1",
        "gtm_container_id": "2",
        "gtm_workspace_id": "5",
        "gtm_client_id": "gcid",
        "gtm_client_secret": "gsec",
        "gtm_refresh_token": "gtok",
        "gtm_measurement_id": "G-ABC123",
        "gtm_deploy_type": "client",
    }


@pytest.fixture
def gtm_http_mock(monkeypatch):
    """Route the GTM configure probe's Google calls to canned responses."""
    real_async_client = httpx.AsyncClient

    def handler(request: httpx.Request) -> httpx.Response:
        url, method = str(request.url), request.method
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(200, json={"access_token": "tok"})
        if method == "GET" and url.endswith("/containers"):
            return httpx.Response(200, json={"container": [{"containerId": "2", "name": "C"}]})
        if method == "GET" and url.endswith("/workspaces"):
            return httpx.Response(200, json={"workspace": [{"workspaceId": "5", "name": "WS"}]})
        if method == "GET" and "/containers/2" in url:
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"unmatched": url})

    def make_client(*args, **kwargs):
        kwargs.pop("transport", None)
        return real_async_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(routes.httpx, "AsyncClient", make_client)


def test_gtm_configure_upserts_newest_row_and_preserves_heal_history(engine, gtm_http_mock):
    _seed_project(engine)
    placeholder = _seed_configure_row(
        engine,
        schema={"adobe_heal_history": [{"implementation_id": "impl_old"}]},
        auto_tag_status="pending_connection",
    )

    client = _client(engine, ADMIN)
    body = {"project_id": 1, "auto_tag_schema_details": _gtm_schema_body()}

    first = client.post(f"{BASE}/gtm/configure", json=body)
    assert first.status_code == 200, first.text
    assert first.json()["id"] == placeholder.id  # filled the existing row

    second = client.post(f"{BASE}/gtm/configure", json=body)
    assert second.status_code == 200, second.text
    assert second.json()["id"] == placeholder.id  # re-save updates in place

    with Session(engine) as s:
        rows = s.exec(
            select(AutotagConfigureDB).where(AutotagConfigureDB.project_id == 1)
        ).all()
        assert len(rows) == 1  # no orphaned duplicates
        schema = json.loads(rows[0].auto_tag_schema_details)
        assert schema["gtm_refresh_token"] == "gtok"
        # Stored heal history survived the connection save.
        assert schema["adobe_heal_history"] == [{"implementation_id": "impl_old"}]
        assert rows[0].auto_tag_status == "configured"
