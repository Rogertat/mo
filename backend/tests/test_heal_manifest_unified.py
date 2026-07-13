"""Unit tests for unified heal manifest builder (Phase 3.0 / architecture §13.5)."""

from __future__ import annotations

from core.heal.manifest import (
    as_nested_buckets,
    build_manifest,
    finalize_manifest_for_storage,
    flatten_resource_bucket,
    nest_resources,
    read_manifest,
)


def test_build_manifest_always_has_canonical_keys():
    manifest = build_manifest(
        heal_id="h1",
        platform="launch",
        created=[{"type": "rule", "id": "RL1", "scenario_id": "cta"}],
        updated=[{"type": "data_element", "id": "DE1", "prior_state": {"name": "old"}}],
        publish={"environment": "staging", "library_id": "LB1"},
        proof={"status": "passed", "evidence": {"ok": True}},
        status="verified",
        project_id=12,
        audit_session_id="sess-1",
        actor_user_id=7,
    )
    for key in ("created", "updated", "publish", "proof", "status"):
        assert key in manifest
    assert manifest["heal_id"] == "h1"
    assert manifest["platform"] == "launch"
    assert manifest["project_id"] == 12
    assert manifest["audit_session_id"] == "sess-1"
    assert manifest["actor_user_id"] == 7
    assert isinstance(manifest["created"], list)
    assert isinstance(manifest["updated"], list)
    assert manifest["created"][0]["type"] == "rule"
    assert manifest["updated"][0]["prior_state"]["name"] == "old"
    assert manifest["publish"]["library_id"] == "LB1"
    assert manifest["proof"]["status"] == "passed"
    assert manifest["status"] == "verified"
    assert "timestamp" in manifest


def test_build_manifest_flattens_legacy_nested_buckets():
    manifest = build_manifest(
        platform="adobe_launch",
        created={
            "rules": [{"id": "RL1", "name": "Click", "scenario_id": "s1"}],
            "data_elements": [{"id": "DE1", "name": "Click Name"}],
        },
        updated={"rules": [{"id": "RL2", "name": "Updated", "prior_state": {"a": 1}}]},
    )
    assert manifest["platform"] == "launch"
    types = {item["type"] for item in manifest["created"]}
    assert types == {"rule", "data_element"}
    assert manifest["updated"][0]["type"] == "rule"
    assert manifest["updated"][0]["prior_state"] == {"a": 1}


def test_build_manifest_gtm_buckets():
    manifest = build_manifest(
        platform="gtm",
        created={
            "tags": [{"id": "TG1", "name": "Tag"}],
            "triggers": [{"id": "TR1", "name": "Trig"}],
            "variables": [{"id": "VA1", "name": "Var"}],
        },
    )
    assert {item["type"] for item in manifest["created"]} == {"tag", "trigger", "variable"}


def test_read_manifest_missing_updated_becomes_empty_list():
    normalized = read_manifest({"platform": "launch", "created": {"rules": [{"id": "RL1"}]}})
    assert normalized["updated"] == []
    assert normalized["created"][0]["type"] == "rule"
    assert "publish" in normalized
    assert "proof" in normalized
    assert "status" in normalized


def test_read_manifest_preserves_extras_and_infers_status():
    normalized = read_manifest(
        {
            "platform": "aep",
            "property_id": "PR1",
            "heal_context": {"row_keys": ["r1"]},
            "rolled_back": True,
            "created": [{"type": "rule", "id": "RL1"}],
            "library_id": "LB9",
        }
    )
    assert normalized["platform"] == "aep_websdk"
    assert normalized["property_id"] == "PR1"
    assert normalized["heal_context"]["row_keys"] == ["r1"]
    assert normalized["status"] == "rolled_back"
    assert normalized["publish"]["library_id"] == "LB9"


def test_as_nested_buckets_round_trip():
    flat = [
        {"type": "rule", "id": "RL1", "name": "R"},
        {"type": "data_element", "id": "DE1", "name": "D"},
    ]
    nested = nest_resources(flat, platform="launch")
    assert nested["rules"][0]["id"] == "RL1"
    assert nested["data_elements"][0]["id"] == "DE1"
    assert "type" not in nested["rules"][0]

    again = flatten_resource_bucket(nested)
    assert {item["type"] for item in again} == {"rule", "data_element"}

    from_manifest = as_nested_buckets(
        {"platform": "launch", "created": flat},
        field="created",
        platform="launch",
    )
    assert from_manifest["rules"][0]["id"] == "RL1"


def test_finalize_manifest_for_storage_writes_flat_lists():
    stored = finalize_manifest_for_storage(
        {
            "heal_context": {"scenario_ids": ["s1"]},
            "property_id": "PR1",
            "created": {"rules": [{"id": "RL1", "name": "R", "components": [{"x": 1}]}]},
            "updated": {"data_elements": [{"id": "DE1", "name": "D"}]},
            "healed_by_user_id": 3,
        },
        platform="launch",
        heal_id="impl-1",
        project_id=99,
        status="verified",
    )
    assert stored["heal_id"] == "impl-1"
    assert stored["platform"] == "launch"
    assert stored["project_id"] == 99
    assert stored["actor_user_id"] == 3
    assert isinstance(stored["created"], list)
    assert isinstance(stored["updated"], list)
    assert stored["created"][0]["type"] == "rule"
    assert stored["updated"][0]["type"] == "data_element"
    assert stored["heal_context"]["scenario_ids"] == ["s1"]
    assert stored["property_id"] == "PR1"
    for key in ("created", "updated", "publish", "proof", "status"):
        assert key in stored
