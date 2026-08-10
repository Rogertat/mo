import json

from core.heal.manifest import as_nested_buckets
from core.heal.launch.core.history import (
    append_adobe_heal_history,
    build_heal_manifest_from_completion,
    is_adobe_heal_rollback_eligible,
    load_adobe_manifest_from_config,
    mark_adobe_manifest_rolled_back,
    materialize_adobe_heal_manifest_from_completion,
    preserve_heal_histories_in_schema_update,
    register_adobe_heal_deploy_started,
    update_adobe_heal_verification,
)


class _FakeConfig:
    id = 1
    project_id = 10

    def __init__(self):
        self.auto_tag_schema_details = json.dumps({"adobe_heal_history": []})


def test_update_adobe_heal_verification_stores_score_delta():
    config = _FakeConfig()
    append_adobe_heal_history(
        config,
        "adobe_impl_1",
        {"heal_context": {"row_keys": ["https://example.com::Form::form_start::0"]}},
    )
    update_adobe_heal_verification(
        config,
        "adobe_impl_1",
        {
            "verified_at": "2026-06-12T12:00:00Z",
            "original_audit_id": 42,
            "before_health_score": 52,
            "after_health_score": 71,
            "score_delta": 19,
            "before_category_scores": {"Form & Engagement Tracking Audit": 40},
            "after_category_scores": {"Form & Engagement Tracking Audit": 58},
            "scenario_count": 12,
            "row_results": [],
        },
    )
    schema = json.loads(config.auto_tag_schema_details)
    verification = schema["adobe_heal_history"][0]["heal_manifest"]["verification"]
    assert verification["score_delta"] == 19
    assert verification["after_health_score"] == 71
    assert verification["original_audit_id"] == 42
    assert verification["before_category_scores"]["Form & Engagement Tracking Audit"] == 40
    assert verification["scenario_count"] == 12


def test_mark_adobe_manifest_rolled_back():
    config = _FakeConfig()
    append_adobe_heal_history(
        config,
        "adobe_impl_2",
        {
            "heal_context": {"row_keys": ["key1"]},
            "created": {"rules": [{"id": "RL1", "name": "Form Rule"}], "data_elements": []},
        },
    )
    mark_adobe_manifest_rolled_back(
        config,
        "adobe_impl_2",
        rollback_result={"deleted": {"rules": [{"id": "RL1", "name": "Form Rule"}]}},
        rolled_back_by_email="healer@example.com",
    )
    manifest = load_adobe_manifest_from_config(config, "adobe_impl_2")
    assert manifest is not None
    assert manifest["rolled_back"] is True
    assert manifest["rolled_back_by_email"] == "healer@example.com"
    assert manifest["rollback"]["deleted"]["rules"][0]["id"] == "RL1"


def test_mark_adobe_manifest_partial_rollback_tracks_selected_rule():
    config = _FakeConfig()
    append_adobe_heal_history(
        config,
        "adobe_impl_partial",
        {
            "heal_context": {
                "row_keys": ["key1", "key2"],
                "scenario_ids": ["cta_1", "cta_2"],
            },
            "created": {
                "rules": [
                    {"id": "RL1", "name": "CTA 1", "scenario_id": "cta_1"},
                    {"id": "RL2", "name": "CTA 2", "scenario_id": "cta_2"},
                ],
                "data_elements": [{"id": "DE1", "name": "Shared context"}],
            },
        },
    )

    mark_adobe_manifest_rolled_back(
        config,
        "adobe_impl_partial",
        rollback_result={"partial": True, "remaining_active_rules": 1},
        scenario_ids=["cta_1"],
    )

    manifest = load_adobe_manifest_from_config(config, "adobe_impl_partial")
    assert manifest is not None
    created = as_nested_buckets(manifest, field="created", platform="launch")
    rules = {item["scenario_id"]: item for item in created["rules"]}
    assert rules["cta_1"]["rolled_back"] is True
    assert rules["cta_2"].get("rolled_back") is not True
    assert manifest["rolled_back"] is False
    assert manifest["rolled_back_at"] is None
    assert manifest["rollback_runs"][0]["scenario_ids"] == ["cta_1"]


def test_build_heal_manifest_from_completion_uses_deploy_manifest_entities():
    manifest = build_heal_manifest_from_completion(
        heal_context={"row_keys": ["https://example.com::Tag presence::beacons::0"]},
        completion_details={
            "property_id": "PR123",
            "deploy_manifest": {
                "created": {
                    "rules": [{"id": "RL9", "name": "Beacon Rule"}],
                    "data_elements": [{"id": "DE1", "name": "Page Name"}],
                },
                "contract_provenance": {
                    "validation": {"publish_authorized": True}
                },
            },
        },
        property_id="PR123",
        healed_by_email="healer@example.com",
    )
    assert manifest["property_id"] == "PR123"
    assert any(item.get("id") == "RL9" for item in manifest["created"])
    assert manifest["healed_by_email"] == "healer@example.com"
    assert isinstance(manifest["created"], list)
    assert "status" in manifest
    assert manifest["status"] == "published_unverified"
    assert "publish" in manifest
    assert "proof" in manifest
    assert manifest["contract_provenance"]["validation"]["publish_authorized"]


def test_preserve_heal_histories_in_schema_update_keeps_existing_entries():
    existing = {
        "client_id": "old",
        "adobe_heal_history": [{"implementation_id": "adobe_impl_1"}],
        "gtm_heal_history": [{"implementation_id": "gtm_impl_1"}],
    }
    incoming = {"client_id": "new", "organization_id": "org"}
    merged = preserve_heal_histories_in_schema_update(existing, incoming)
    assert merged["client_id"] == "new"
    assert merged["adobe_heal_history"][0]["implementation_id"] == "adobe_impl_1"
    assert merged["gtm_heal_history"][0]["implementation_id"] == "gtm_impl_1"


def test_materialize_adobe_heal_manifest_from_completion():
    config = _FakeConfig()
    config.implementation_id = "adobe_impl_3"
    config.completion_details = {
        "property_id": "PR55",
        "heal_context": {"row_keys": ["key1"], "scenario_ids": ["adobe_analytics_beacons"]},
        "deploy_manifest": {
            "created": {
                "rules": [{"id": "RL3", "name": "Global Rule", "is_global": True}],
                "data_elements": [],
            }
        },
    }
    manifest = materialize_adobe_heal_manifest_from_completion(config, "adobe_impl_3")
    assert manifest is not None
    assert manifest["property_id"] == "PR55"
    assert any(item.get("id") == "RL3" for item in manifest["created"])
    assert manifest["deploy_status"] == "completed"
    assert isinstance(manifest["created"], list)


def test_register_adobe_heal_deploy_started_marks_running_without_completed_at():
    config = _FakeConfig()
    register_adobe_heal_deploy_started(
        config,
        "adobe_impl_4",
        {"row_keys": ["key1"], "scenario_ids": ["rsid_detection"]},
        actor_email="healer@example.com",
    )
    schema = json.loads(config.auto_tag_schema_details)
    entry = schema["adobe_heal_history"][0]
    assert entry["implementation_id"] == "adobe_impl_4"
    assert entry["completed_at"] is None
    assert entry["heal_manifest"]["deploy_status"] == "running"
    assert is_adobe_heal_rollback_eligible(entry["heal_manifest"], history_item=entry) is False


def test_completed_heal_history_entry_is_rollback_eligible():
    config = _FakeConfig()
    append_adobe_heal_history(
        config,
        "adobe_impl_5",
        {
            "heal_context": {"row_keys": ["key1"]},
            "deploy_status": "completed",
            "created": {"rules": [], "data_elements": []},
        },
    )
    schema = json.loads(config.auto_tag_schema_details)
    entry = schema["adobe_heal_history"][0]
    assert entry["completed_at"]
    assert is_adobe_heal_rollback_eligible(entry["heal_manifest"], history_item=entry) is True
