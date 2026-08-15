"""Smoke tests for App Integrations configuration APIs."""

from __future__ import annotations

from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from core.configuration import app_integrations as svc


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_catalog_lists_tag_management_group():
    db = _session()
    catalog = svc.get_catalog(db)
    keys = [g["key"] for g in catalog["groups"]]
    assert "tag" in keys
    tag = next(g for g in catalog["groups"] if g["key"] == "tag")
    ids = {i["id"] for i in tag["items"]}
    assert "adobe_launch" in ids
    assert "gtm" in ids


def test_catalog_search_filters():
    db = _session()
    catalog = svc.get_catalog(db, query="adobe")
    names = [i["name"] for g in catalog["groups"] for i in g["items"]]
    assert any("Adobe" in n for n in names)
    assert not any(n == "PostgreSQL" for n in names)


def test_connect_disconnect_masks_secrets():
    db = _session()
    out = svc.connect_integration(
        db,
        integration_key="tealium",
        credentials={"username": "alice", "key": "super-secret"},
    )
    assert out["ok"] is True
    assert out["status"] == "connected"

    creds = svc.get_credentials(db, "tealium")["integrationCredentials"]
    assert creds.get("username") == "alice"
    assert "key" not in creds or creds.get("key") in (None, "")
    assert "key" in (creds.get("savedSecrets") or [])

    rows = svc.list_connections(db)["integrationConnections"]
    assert any(r["integration"] == "tealium" and r["status"] == "connected" for r in rows)

    disc = svc.disconnect_integration(db, integration_key="tealium")
    assert disc["ok"] is True
    creds2 = svc.get_credentials(db, "tealium")["integrationCredentials"]
    assert creds2 == {} or not creds2.get("savedSecrets")


def test_enable_disable_keeps_credentials():
    db = _session()
    svc.connect_integration(
        db,
        integration_key="ga",
        credentials={"clientId": "cid", "clientSecret": "sec", "accessToken": "tok"},
    )
    disabled = svc.set_integration_enabled(db, integration_key="ga", enabled=False)
    assert disabled["status"] == "disabled"
    creds = svc.get_credentials(db, "ga")["integrationCredentials"]
    assert "clientSecret" in (creds.get("savedSecrets") or [])
    enabled = svc.set_integration_enabled(db, integration_key="ga", enabled=True)
    assert enabled["status"] == "connected"
