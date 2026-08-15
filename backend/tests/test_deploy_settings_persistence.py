"""Deploy settings persistence — save/load round-trip (WBS 1.1).

Deploy creds/config are stored in the DB JSON column ``auto_tag_schema_details``
(replacing browser-only storage) and read back by the resolvers the deploy flow
uses. These tests pin:
  * Unit (schema): a settings dict survives json round-trip and every resolver
    reads its fields back (creds, property, AEP sandbox, AEP datastream).
  * Integration: a real ``AutotagConfigureDB`` row round-trips through SQLite via
    ``persist_schema_details_on_session``, including a cutover value-swap
    (placeholder datastream id -> real id).
"""

import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from core.deploy.orchestrator import (
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from models import AutotagConfigureDB
from db.query.autotag_config_queries import persist_schema_details_on_session
from core.platform.aep_websdk.config import (
    PLACEHOLDER_DATASTREAM_ID,
    has_real_datastream_id,
    resolve_datastream_id,
    resolve_sandbox_name,
)


DEPLOY_SETTINGS = {
    "client_id": "api-key-123",
    "client_secret": "secret-xyz",
    "ims_org": "ABC123@AdobeOrg",
    "company_id": "CO1234567890ABCDEF01234567",
    "ims": "ims-na1.adobelogin.com",
    "scopes": "openid,AdobeID,read_organizations",
    "property_mode": "existing",
    "selected_existing_property": "PR1234567890ABCDEF01234567",
    "report_suite_dev": "",
    "report_suite_staging": "",
    "report_suite_prod": "",
    "x_sandbox_name": "xerago3",
    "datastream_id": "abcdef1234567890abcdef12",
    "project_title": "Acme Web",
}


def _roundtrip(d):
    """Exactly what the DB column does: store as JSON string, read back as dict."""
    return json.loads(json.dumps(d))


# --------------------------------------------------------------------------- #
# Unit (schema / format round-trip)
# --------------------------------------------------------------------------- #
def test_settings_survive_json_roundtrip_without_loss():
    assert _roundtrip(DEPLOY_SETTINGS) == DEPLOY_SETTINGS


def test_all_resolvers_read_back_equivalently():
    loaded = _roundtrip(DEPLOY_SETTINGS)
    assert resolve_adobe_credentials_from_storage(loaded) == resolve_adobe_credentials_from_storage(DEPLOY_SETTINGS)
    assert resolve_configured_launch_property_id(loaded) == resolve_configured_launch_property_id(DEPLOY_SETTINGS)
    assert resolve_sandbox_name(loaded) == "xerago3"
    assert resolve_datastream_id(loaded) == "abcdef1234567890abcdef12"
    assert has_real_datastream_id(loaded) is True


def test_credentials_field_mapping_round_trips():
    creds = resolve_adobe_credentials_from_storage(_roundtrip(DEPLOY_SETTINGS))
    assert creds.api_key == "api-key-123"          # client_id -> api_key
    assert creds.client_secret == "secret-xyz"
    assert creds.ims_org == "ABC123@AdobeOrg"
    assert creds.company_id == "CO1234567890ABCDEF01234567"


def test_partial_browser_settings_fall_back_to_placeholders(monkeypatch):
    monkeypatch.delenv("AEP_SANDBOX_NAME", raising=False)
    partial = {"client_id": "k", "client_secret": "s", "ims_org": "O@AdobeOrg", "company_id": "CO1"}
    loaded = _roundtrip(partial)
    assert resolve_datastream_id(loaded) == PLACEHOLDER_DATASTREAM_ID
    assert has_real_datastream_id(loaded) is False
    assert resolve_sandbox_name(loaded) == "xerago3"  # env default


# --------------------------------------------------------------------------- #
# Integration — real DB round-trip via in-memory SQLite
# --------------------------------------------------------------------------- #
@pytest.fixture
def sqlite_engine():
    # StaticPool keeps one shared in-memory DB across sessions.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    AutotagConfigureDB.__table__.create(bind=engine)
    yield engine
    engine.dispose()


def _save(engine, settings):
    with Session(engine) as session:
        config = AutotagConfigureDB(project_id=1)
        persist_schema_details_on_session(session, config, json.dumps(settings))
        session.commit()
        session.refresh(config)
        return config.id


def _load(engine, config_id):
    with Session(engine) as session:
        config = session.get(AutotagConfigureDB, config_id)
        return json.loads(config.auto_tag_schema_details)


def test_db_roundtrip_preserves_deploy_settings(sqlite_engine):
    config_id = _save(sqlite_engine, DEPLOY_SETTINGS)
    loaded = _load(sqlite_engine, config_id)

    assert loaded == DEPLOY_SETTINGS
    assert resolve_sandbox_name(loaded) == "xerago3"
    assert resolve_datastream_id(loaded) == "abcdef1234567890abcdef12"
    creds = resolve_adobe_credentials_from_storage(loaded)
    assert creds.api_key == "api-key-123"


def test_db_roundtrip_cutover_value_swap(sqlite_engine):
    """Persist with a placeholder datastream, then swap in the real id (cutover)."""
    pre = dict(DEPLOY_SETTINGS, datastream_id=PLACEHOLDER_DATASTREAM_ID)
    config_id = _save(sqlite_engine, pre)
    assert has_real_datastream_id(_load(sqlite_engine, config_id)) is False

    # Cutover: write the real datastream id into the SAME config row.
    with Session(sqlite_engine) as session:
        config = session.get(AutotagConfigureDB, config_id)
        updated = json.loads(config.auto_tag_schema_details)
        updated["datastream_id"] = "realds0987654321realds09"
        persist_schema_details_on_session(session, config, json.dumps(updated))
        session.commit()

    after = _load(sqlite_engine, config_id)
    assert has_real_datastream_id(after) is True
    assert resolve_datastream_id(after) == "realds0987654321realds09"
