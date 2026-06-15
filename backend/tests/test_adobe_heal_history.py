import json

from services.adobe_heal_history import (
    append_adobe_heal_history,
    load_adobe_manifest_from_config,
    mark_adobe_manifest_rolled_back,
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
            "before_health_score": 52,
            "after_health_score": 71,
            "score_delta": 19,
            "row_results": [],
        },
    )
    schema = json.loads(config.auto_tag_schema_details)
    verification = schema["adobe_heal_history"][0]["heal_manifest"]["verification"]
    assert verification["score_delta"] == 19
    assert verification["after_health_score"] == 71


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
