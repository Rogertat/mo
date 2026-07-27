"""AEP App Integrations Connect & Save must run cloud setup, not credentials-only."""

from __future__ import annotations

import pytest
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


@pytest.mark.asyncio
async def test_aep_connect_runs_cloud_setup_and_persists_ids(monkeypatch):
    db = _session()

    async def fake_enrich(credentials):
        out = dict(credentials or {})
        out.update(
            {
                "propertyId": "PRabc123",
                "property_id": "PRabc123",
                "xSandboxName": "xerago3",
                "x_sandbox_name": "xerago3",
                "datastreamId": "ds-111",
                "datastream_id": "ds-111",
                "aep_schema_id": "https://ns.adobe.com/x/schemas/web-events",
                "aep_schema_version": "1.0",
                "aep_dataset_id": "dataset-web-events",
                "aep_dataset_name": "Demo Web Event Dataset",
                "aep_tenant": "_tenant",
            }
        )
        provisioning = {
            "schema_id": out["aep_schema_id"],
            "schema_version": "1.0",
            "dataset_id": out["aep_dataset_id"],
            "dataset_name": out["aep_dataset_name"],
            "datastream_id": "ds-111",
            "datastream_binding": {"bound": True, "mock": False},
            "created": True,
            "source": "created_on_save",
            "sandbox_name": "xerago3",
            "property_id": "PRabc123",
        }
        return out, provisioning

    monkeypatch.setattr(
        "core.configuration.platform_credentials.enrich_adobe_aep_credentials_with_cloud_setup",
        fake_enrich,
    )

    result = await svc.connect_integration_async(
        db,
        integration_key="adobe_experience_platform",
        credentials={
            "clientId": "cid",
            "clientSecret": "sec",
            "organizationId": "org@AdobeOrg",
            "companyId": "COxxx",
            "propertyId": "PRabc123",
            "propertyName": "Demo Property",
            "xSandboxName": "xerago3",
            "datastreamId": "ds-111",
            "publishEnvironmentId": "ENdev",
        },
    )

    assert result["ok"] is True
    assert result["status"] == "connected"
    assert result["aep_provisioning"]["schema_id"].endswith("/web-events")
    assert result["aep_provisioning"]["dataset_id"] == "dataset-web-events"
    assert "cloud setup" in result["message"].lower() or "datastream" in result["message"].lower()

    creds = svc.get_credentials(db, "adobe_experience_platform")["integrationCredentials"]
    assert creds.get("aep_schema_id") == "https://ns.adobe.com/x/schemas/web-events"
    assert creds.get("aep_dataset_id") == "dataset-web-events"
    assert creds.get("datastreamId") == "ds-111" or creds.get("datastream_id") == "ds-111"


@pytest.mark.asyncio
async def test_aep_connect_surfaces_cloud_setup_errors(monkeypatch):
    db = _session()

    async def fake_enrich(_credentials):
        raise ValueError("AEP Sandbox Name is required for cloud setup.")

    monkeypatch.setattr(
        "core.configuration.platform_credentials.enrich_adobe_aep_credentials_with_cloud_setup",
        fake_enrich,
    )

    with pytest.raises(svc.AppIntegrationError, match="Sandbox Name"):
        await svc.connect_integration_async(
            db,
            integration_key="adobe_experience_platform",
            credentials={"clientId": "cid", "clientSecret": "sec"},
        )


@pytest.mark.asyncio
async def test_non_aep_connect_async_still_credentials_only():
    db = _session()
    result = await svc.connect_integration_async(
        db,
        integration_key="tealium",
        credentials={"username": "alice", "key": "secret"},
    )
    assert result["ok"] is True
    assert "aep_provisioning" not in result
