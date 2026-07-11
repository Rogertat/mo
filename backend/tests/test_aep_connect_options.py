"""Unit tests for the AEP connect-form auto-fetch parsers (services.aep_connect_options).

These back the two connect-dialog endpoints: /api/adobe/aep/schemas/list (schemas + tenant)
and /api/adobe/reactor/properties/{id}/aep-setup (environments + alloy datastreams).
Shapes mirror the live responses captured during the 2026-07-04 Phase 6 verification.
"""
import json

from core.platform.aep_websdk.connect_options import (
    next_schemas_page_start,
    parse_property_environments,
    parse_tenant_schemas,
    parse_websdk_setup,
    parse_xdm_schema_binding_from_settings,
)


def test_parse_tenant_schemas_normalizes_rows():
    body = {"results": [
        {"$id": "https://ns.adobe.com/aeppsemea/schemas/d1ecd7a9", "title": "Web Events Schema - Postman API", "version": "1.0"},
        {"$id": "https://ns.adobe.com/aeppsemea/schemas/aaaa", "title": ""},  # falls back to id
        {"title": "no id -> dropped"},
        "not-a-dict",
    ]}
    rows = parse_tenant_schemas(body)
    assert rows[0] == {
        "id": "https://ns.adobe.com/aeppsemea/schemas/d1ecd7a9",
        "title": "Web Events Schema - Postman API",
        "version": "1.0",
    }
    assert rows[1]["title"] == rows[1]["id"]
    assert len(rows) == 2
    assert parse_tenant_schemas({}) == []
    assert parse_tenant_schemas("nope") == []


def test_next_schemas_page_start():
    assert next_schemas_page_start({"_page": {"next": "abc123"}}) == "abc123"
    assert next_schemas_page_start({"_page": {}}) == ""
    assert next_schemas_page_start({}) == ""
    assert next_schemas_page_start(None) == ""


def test_parse_property_environments_includes_archive():
    # The archive (built library filename) is how users recognize which environment
    # their site's snippet loads — three same-stage dev envs exist on the test property.
    body = {"data": [
        {"id": "ENdev1", "attributes": {"stage": "development", "name": "Dev A",
                                        "library_name": "launch-02d543d81593-development.min.js"}},
        {"id": "ENstg", "attributes": {"stage": "staging", "library_name": "launch-stg.min.js"}},
        {"attributes": {"stage": "orphan-no-id"}},
    ]}
    rows = parse_property_environments(body)
    assert rows == [
        {"id": "ENdev1", "stage": "development", "name": "Dev A",
         "archive": "launch-02d543d81593-development.min.js"},
        {"id": "ENstg", "stage": "staging", "name": "", "archive": "launch-stg.min.js"},
    ]
    assert parse_property_environments({}) == []


def _extensions_body(settings: dict) -> dict:
    return {"data": [
        {"id": "EXcore", "attributes": {"name": "core", "settings": "{}"}},
        {"id": "EXalloy", "attributes": {
            "name": "adobe-alloy",
            "delegate_descriptor_id": "adobe-alloy::extensionConfiguration::config",
            "settings": json.dumps(settings),
        }},
    ]}


def test_parse_websdk_setup_reads_per_environment_datastreams():
    body = _extensions_body({"instances": [{
        "name": "alloy",
        "edgeConfigId": "prod-ds",
        "developmentEdgeConfigId": "dev-ds",
        "stagingEdgeConfigId": "stg-ds",
    }]})
    setup = parse_websdk_setup(body)
    assert setup["installed"] is True
    assert setup["extension_id"] == "EXalloy"
    assert setup["instance_name"] == "alloy"
    assert setup["datastreams"] == [
        {"scope": "development", "id": "dev-ds"},
        {"scope": "staging", "id": "stg-ds"},
        {"scope": "production", "id": "prod-ds"},
    ]


def test_parse_websdk_setup_falls_back_to_production_id():
    # dev/staging unset -> fall back to the production edgeConfigId (alloy's behavior).
    body = _extensions_body({"instances": [{"name": "myAlloy", "edgeConfigId": "only-ds"}]})
    setup = parse_websdk_setup(body)
    assert setup["instance_name"] == "myAlloy"
    assert {d["id"] for d in setup["datastreams"]} == {"only-ds"}
    assert len(setup["datastreams"]) == 3  # all three scopes resolve to the same id


def test_parse_websdk_setup_absent_or_broken():
    absent = parse_websdk_setup({"data": [{"id": "EXcore", "attributes": {"name": "core"}}]})
    assert absent == {"installed": False, "extension_id": "", "instance_name": "alloy", "datastreams": []}
    assert parse_websdk_setup({}) == absent
    assert parse_websdk_setup("nope") == absent

    broken = parse_websdk_setup({"data": [{"id": "EXalloy", "attributes": {
        "name": "adobe-alloy", "settings": "not-json",
    }}]})
    assert broken["installed"] is True  # extension found even if settings unreadable
    assert broken["datastreams"] == []
    assert broken["instance_name"] == "alloy"


def test_parse_xdm_schema_binding_from_settings():
    settings = json.dumps({
        "schema": {"id": "https://ns.adobe.com/x/schemas/abc", "version": "2.0"},
        "data": {"eventType": "web.webpagedetails.pageViews"},
    })
    assert parse_xdm_schema_binding_from_settings(settings) == {
        "id": "https://ns.adobe.com/x/schemas/abc",
        "version": "2.0",
    }
    assert parse_xdm_schema_binding_from_settings({"schema": {"id": "x"}}) == {
        "id": "x",
        "version": "1.0",
    }
    assert parse_xdm_schema_binding_from_settings({"schema": {}}) == {}
    assert parse_xdm_schema_binding_from_settings("not-json") == {}
