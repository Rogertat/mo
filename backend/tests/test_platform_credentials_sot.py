"""Tests for App Integrations as credential source of truth."""

from __future__ import annotations

from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from core.configuration import app_integrations as svc
from core.configuration.platform_credentials import (
    ensure_autotag_configure_for_heal,
    get_connected_credentials,
    merge_schema_with_integration,
    normalize_adobe_credentials,
    normalize_gtm_credentials,
    platform_connection_status,
    require_connected_credentials,
)
from fastapi import HTTPException
from models import AutotagConfigureDB, ProjectDB
from models.app_integration import AppIntegrationConnectionDB, AppIntegrationLogDB
import json
import pytest


def _session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_normalize_maps_camel_case_to_heal_schema():
    adobe = normalize_adobe_credentials(
        {
            "clientId": "cid",
            "clientSecret": "sec",
            "organizationId": "org",
            "propertyId": "PRabc",
        }
    )
    assert adobe["client_id"] == "cid"
    assert adobe["client_secret"] == "sec"
    assert adobe["organization_id"] == "org"
    assert adobe["ims_org"] == "org"
    assert adobe["property_id"] == "PRabc"

    gtm = normalize_gtm_credentials(
        {
            "clientId": "gcid",
            "clientSecret": "gsec",
            "refreshToken": "rt",
            "accountId": "1",
            "containerId": "2",
            "measurementId": "G-TEST",
        }
    )
    assert gtm["gtm_client_id"] == "gcid"
    assert gtm["gtm_refresh_token"] == "rt"
    assert gtm["gtm_measurement_id"] == "G-TEST"


def test_require_connected_raises_when_missing():
    db = _session()
    with pytest.raises(HTTPException) as exc:
        require_connected_credentials(db, "gtm")
    assert exc.value.status_code == 428
    assert "App Integrations" in str(exc.value.detail)


def test_connected_credentials_used_for_merge():
    db = _session()
    svc.connect_integration(
        db,
        integration_key="adobe_launch",
        credentials={
            "clientId": "cid",
            "clientSecret": "sec",
            "organizationId": "org",
            "propertyId": "PRxyz",
        },
    )
    creds = get_connected_credentials(db, "adobe_launch")
    assert creds is not None
    merged = merge_schema_with_integration({"property_name": "KeepMe"}, creds)
    assert merged["client_id"] == "cid"
    assert merged["property_id"] == "PRxyz"
    assert merged["property_name"] == "KeepMe"

    status = platform_connection_status(db)
    assert status["platforms"]["adobe_launch"]["connected"] is True
    assert status["platforms"]["gtm"]["connected"] is False


def test_ensure_autotag_configure_for_aep_creates_from_app_integrations():
    """AEP Auto Heal can seed a project config when App Integrations is connected."""
    db = _session()
    for model in (
        ProjectDB,
        AutotagConfigureDB,
        AppIntegrationConnectionDB,
        AppIntegrationLogDB,
    ):
        model.__table__.create(bind=db.get_bind(), checkfirst=True)

    db.add(ProjectDB(id=598, title="Xerabankaep", project_name="Xerabankaep"))
    db.commit()

    svc.connect_integration(
        db,
        integration_key="adobe_experience_platform",
        credentials={
            "clientId": "aep-cid",
            "clientSecret": "aep-sec",
            "organizationId": "aep-org@AdobeOrg",
            "companyId": "COaep",
            "propertyId": "PRaep123",
            "xSandboxName": "xerago3",
            "datastreamId": "11111111-2222-3333-4444-555555555555",
        },
    )

    row = ensure_autotag_configure_for_heal(db, project_id=598, platform="aep_websdk")
    assert row.id is not None
    assert row.project_id == 598
    assert row.auto_tag_status == "configured"

    schema = json.loads(row.auto_tag_schema_details or "{}")
    assert schema["client_id"] == "aep-cid"
    assert schema["organization_id"] == "aep-org@AdobeOrg"
    assert schema["property_id"] == "PRaep123"
    assert schema["x_sandbox_name"] == "xerago3"
    assert schema["datastream_id"] == "11111111-2222-3333-4444-555555555555"

    reused = ensure_autotag_configure_for_heal(db, project_id=598, platform="aep_websdk")
    assert reused.id == row.id
