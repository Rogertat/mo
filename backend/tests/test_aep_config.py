"""Tests for config-driven AEP IDs (WBS 0.4)."""

import pytest

from core.platform.aep_websdk.config import (
    PLACEHOLDER_DATASTREAM_ID,
    has_real_datastream_id,
    is_placeholder_datastream_id,
    merge_aep_connect_persisted_fields,
    resolve_aep_schema_id,
    resolve_datastream_id,
    resolve_sandbox_name,
)


# --------------------------------------------------------------------------- #
# resolve_sandbox_name
# --------------------------------------------------------------------------- #
def test_sandbox_prefers_x_sandbox_name():
    assert resolve_sandbox_name({"x_sandbox_name": "acmebox", "sandbox_name": "other"}) == "acmebox"


def test_sandbox_falls_back_to_sandbox_name():
    assert resolve_sandbox_name({"sandbox_name": "stage1"}) == "stage1"


def test_sandbox_strips_whitespace():
    assert resolve_sandbox_name({"x_sandbox_name": "  prod1 "}) == "prod1"


def test_sandbox_uses_env_default_when_absent(monkeypatch):
    monkeypatch.delenv("AEP_SANDBOX_NAME", raising=False)
    assert resolve_sandbox_name({}) == "xerago3"  # built-in env default


def test_sandbox_uses_env_override(monkeypatch):
    monkeypatch.setenv("AEP_SANDBOX_NAME", "envbox")
    assert resolve_sandbox_name({}) == "envbox"


def test_sandbox_handles_non_dict():
    monkeypatch_val = resolve_sandbox_name(None)  # type: ignore[arg-type]
    assert isinstance(monkeypatch_val, str) and monkeypatch_val  # never blank


# --------------------------------------------------------------------------- #
# resolve_datastream_id
# --------------------------------------------------------------------------- #
def test_datastream_from_primary_key():
    assert resolve_datastream_id({"datastream_id": "abc123"}) == "abc123"


@pytest.mark.parametrize("key", ["datastreamId", "edge_config_id", "edgeConfigId"])
def test_datastream_alt_keys(key):
    assert resolve_datastream_id({key: "real-ds-id"}) == "real-ds-id"


def test_datastream_falls_back_to_placeholder():
    assert resolve_datastream_id({}) == PLACEHOLDER_DATASTREAM_ID
    assert resolve_datastream_id({"datastream_id": "   "}) == PLACEHOLDER_DATASTREAM_ID


def test_datastream_custom_placeholder():
    assert resolve_datastream_id({}, placeholder="TBD") == "TBD"


# --------------------------------------------------------------------------- #
# placeholder detection
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value,expected", [
    ("", True),
    (None, True),
    ("   ", True),
    (PLACEHOLDER_DATASTREAM_ID, True),
    ("dsid_real_12345", False),
])
def test_is_placeholder(value, expected):
    assert is_placeholder_datastream_id(value) is expected


def test_has_real_datastream_id():
    assert has_real_datastream_id({"datastream_id": "real_99"}) is True
    assert has_real_datastream_id({}) is False
    assert has_real_datastream_id({"datastream_id": PLACEHOLDER_DATASTREAM_ID}) is False


def test_resolve_aep_schema_id_prefers_saved_connect_form():
    assert resolve_aep_schema_id(
        {"aep_schema_id": "https://ns.adobe.com/x/schemas/saved"},
        {"schema_id": "https://ns.adobe.com/x/schemas/deploy"},
    ) == "https://ns.adobe.com/x/schemas/saved"


def test_resolve_aep_schema_id_falls_back_to_deploy_manifest():
    assert resolve_aep_schema_id(
        {},
        {"schema_id": "https://ns.adobe.com/x/schemas/deploy"},
    ) == "https://ns.adobe.com/x/schemas/deploy"


def test_resolve_aep_schema_version_prefers_saved_connect_form():
    from core.platform.aep_websdk.config import resolve_aep_schema_version

    assert resolve_aep_schema_version({"aep_schema_version": "2.1"}) == "2.1"


def test_resolve_aep_schema_binding_pairs_id_and_version():
    from core.platform.aep_websdk.config import resolve_aep_schema_binding

    assert resolve_aep_schema_binding(
        {
            "aep_schema_id": "https://ns.adobe.com/x/schemas/saved",
            "aep_schema_version": "3.0",
        }
    ) == {"id": "https://ns.adobe.com/x/schemas/saved", "version": "3.0"}


def test_resolve_aep_dataset_id_prefers_saved_connect_form():
    from core.platform.aep_websdk.config import resolve_aep_dataset_id

    assert resolve_aep_dataset_id({"aep_dataset_id": "ds-saved"}) == "ds-saved"
    assert resolve_aep_dataset_id({}, {"dataset_id": "ds-manifest"}) == "ds-manifest"


def test_resolve_aep_cloud_binding_pairs_schema_and_dataset():
    from core.platform.aep_websdk.config import resolve_aep_cloud_binding

    binding = resolve_aep_cloud_binding(
        {
            "aep_schema_id": "https://ns.adobe.com/x/schemas/saved",
            "aep_schema_version": "1.2",
            "aep_dataset_id": "ds-1",
            "aep_tenant": "_acme",
        }
    )
    assert binding["id"] == "https://ns.adobe.com/x/schemas/saved"
    assert binding["version"] == "1.2"
    assert binding["dataset_id"] == "ds-1"
    assert binding["tenant"] == "_acme"


def test_merge_aep_connect_persisted_fields_keeps_saved_ids_when_form_omits_them():
    merged = merge_aep_connect_persisted_fields(
        {
            "aep_schema_id": "schema-saved",
            "aep_dataset_id": "dataset-saved",
            "aep_tenant": "_tenant",
        },
        {
            "datastream_id": "ds-stream",
            "aep_schema_id": "schema-incoming",
        },
    )
    assert merged["aep_schema_id"] == "schema-incoming"
    assert merged["aep_dataset_id"] == "dataset-saved"
    assert merged["aep_tenant"] == "_tenant"
