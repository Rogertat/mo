"""Phase 3.1 — rollback restores ``updated[].prior_state`` and uses ``publish.pre_snapshot``."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from middleware.exceptions import ConflictError

from core.heal.manifest import (
    get_publish_pre_snapshot,
    set_publish_pre_snapshot,
)
from core.platform.gtm.api_client import (
    get_live_container_version_id,
    republish_container_version,
)
from core.platform.gtm.manifest import (
    filter_manifest_for_rollback as filter_gtm_manifest,
    new_deploy_manifest,
    record_updated as record_gtm_updated,
)
from core.platform.launch.manifest import (
    filter_manifest_for_rollback as filter_launch_manifest,
    new_adobe_deploy_manifest,
    record_updated as record_launch_updated,
)


def test_adobe_rollback_can_cancel_before_publish():
    from core.platform.launch import rollback as launch_rollback

    launch_rollback.begin_adobe_rollback_operation("impl_cancel")
    response = launch_rollback.request_adobe_rollback_cancellation("impl_cancel")

    assert response["status"] == "cancel_requested"
    with pytest.raises(launch_rollback.AdobeRollbackCancelled):
        launch_rollback._check_adobe_rollback_cancelled("impl_cancel")


def test_adobe_rollback_rejects_cancel_after_publish_starts():
    from core.platform.launch import rollback as launch_rollback

    launch_rollback.begin_adobe_rollback_operation("impl_publishing")
    launch_rollback._mark_adobe_rollback_publish_started("impl_publishing")

    with pytest.raises(ConflictError):
        launch_rollback.request_adobe_rollback_cancellation("impl_publishing")


def test_launch_record_updated_stores_prior_state():
    manifest = new_adobe_deploy_manifest()
    record_launch_updated(
        manifest,
        "data_elements",
        "DE1",
        "Page Name",
        prior_state={"attributes": {"settings": "{\"path\":\"a\"}", "enabled": True}},
    )
    entry = manifest["updated"]["data_elements"][0]
    assert entry["id"] == "DE1"
    assert entry["prior_state"]["attributes"]["enabled"] is True


def test_launch_record_updated_preserves_prior_state_when_omitted():
    manifest = new_adobe_deploy_manifest()
    record_launch_updated(
        manifest,
        "rules",
        "RL1",
        "Click",
        prior_state={"attributes": {"enabled": False}},
    )
    record_launch_updated(manifest, "rules", "RL1", "Click Renamed")
    entry = manifest["updated"]["rules"][0]
    assert entry["name"] == "Click Renamed"
    assert entry["prior_state"]["attributes"]["enabled"] is False


def test_launch_filter_includes_updated_entities():
    manifest = new_adobe_deploy_manifest()
    record_launch_updated(
        manifest,
        "rules",
        "RL1",
        "Keep",
        scenario_id="cta_1",
        prior_state={"attributes": {"enabled": True}},
    )
    record_launch_updated(
        manifest,
        "rules",
        "RL2",
        "Drop",
        scenario_id="cta_2",
        prior_state={"attributes": {"enabled": False}},
    )
    scoped = filter_launch_manifest(manifest, scenario_ids=["cta_1"])
    assert [r["id"] for r in scoped["updated"]["rules"]] == ["RL1"]


@pytest.mark.asyncio
async def test_launch_restore_updated_before_delete(monkeypatch):
    from core.platform.launch import rollback as launch_rollback

    calls: List[Tuple[str, str]] = []

    async def fake_patch(
        access_token,
        credentials,
        resource_type,
        resource_id,
        attributes,
        *,
        resource_name="",
    ):
        calls.append(("restore", f"{resource_type}:{resource_id}"))

    async def fake_delete(access_token, credentials, resource_type, resource_id):
        calls.append(("delete", f"{resource_type}:{resource_id}"))
        return True

    monkeypatch.setattr(
        launch_rollback.autotag_service,
        "_patch_launch_resource_attributes",
        fake_patch,
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service,
        "delete_launch_resource",
        fake_delete,
    )

    updated = {
        "rules": [
            {
                "id": "RL_UPD",
                "name": "Updated Rule",
                "prior_state": {"attributes": {"enabled": False, "name": "Updated Rule"}},
            }
        ],
        "data_elements": [],
    }
    created = {
        "rules": [{"id": "RL_NEW", "name": "Created Rule"}],
        "data_elements": [],
    }

    restored, restore_errors = await launch_rollback._restore_updated_entities(
        "token", MagicMock(), updated
    )
    deleted, delete_errors = await launch_rollback._delete_manifest_entities(
        "token", MagicMock(), created
    )

    assert restore_errors == []
    assert delete_errors == []
    assert restored["rules"][0]["id"] == "RL_UPD"
    assert deleted["rules"][0]["id"] == "RL_NEW"
    assert calls[0][0] == "restore"
    assert calls[1][0] == "delete"


def test_set_publish_pre_snapshot_nested_under_publish():
    manifest: Dict[str, Any] = {}
    set_publish_pre_snapshot(
        manifest,
        library_id="LB_OLD",
        library_revision="3",
        environment="staging",
    )
    assert get_publish_pre_snapshot(manifest) == {
        "library_id": "LB_OLD",
        "library_revision": "3",
        "environment": "staging",
    }
    assert manifest["publish"]["library_id"] == "LB_OLD"


@pytest.mark.asyncio
async def test_republish_launch_pre_snapshot_assigns_and_builds():
    from core.heal.launch.deploy.rollback import republish_launch_pre_snapshot

    calls: List[str] = []

    class _Service:
        async def release_launch_environment(
            self, *_args, reserved_for_library_id="", **_kwargs
        ):
            calls.append(f"release:{reserved_for_library_id or '-'}")

        async def _build_launch_library_in_environment(
            self, _token, _creds, library_id, environment_id, **kwargs
        ):
            calls.append(f"build:{library_id}:{environment_id}:{kwargs.get('log_label')}")
            return "BLD1", {
                "data": {"id": "BLD1", "meta": {"direct_artifact_url": "https://cdn/launch.js"}}
            }

    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Dev"},
                "relationships": {"host": {"data": {"id": "HT1", "type": "hosts"}}},
            }
        },
        {
            "data": {
                "id": "EN_STG",
                "attributes": {"stage": "staging", "name": "Staging"},
                "relationships": {"host": {"data": {"id": "HT2", "type": "hosts"}}},
            }
        },
    ]
    out = await republish_launch_pre_snapshot(
        _Service(),
        "token",
        MagicMock(),
        environments,
        library_id="LB_PRIOR",
        target_environment="staging",
        library_revision="7",
    )
    assert out["pre_snapshot_restored"] is True
    assert out["library_id"] == "LB_PRIOR"
    assert out["library_url"] == "https://cdn/launch.js"
    assert out["staging_build_id"] == "BLD1"
    assert "release:-" in calls  # development prerequisite freed
    assert "release:LB_PRIOR" in calls
    assert "build:LB_PRIOR:EN_STG:pre_snapshot:staging" in calls


@pytest.mark.asyncio
async def test_execute_adobe_rollback_prefers_pre_snapshot(monkeypatch):
    """When publish.pre_snapshot.library_id is present, restore that library (not surgical)."""
    from core.platform.launch import rollback as launch_rollback

    class _Config:
        id = 9
        auto_tag_schema_details = "{}"

    manifest = {
        "property_id": "PR1",
        "heal_context": {"publish_environment": "staging", "scenario_ids": []},
        "created": {"rules": [{"id": "RL_NEW", "name": "New"}], "data_elements": []},
        "updated": {"rules": [], "data_elements": []},
        "publish": {
            "pre_snapshot": {
                "library_id": "LB_PRIOR",
                "library_revision": "2",
                "environment": "staging",
            }
        },
    }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: _Config(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )
    monkeypatch.setattr(launch_rollback, "close_read_session", lambda *_a, **_k: None)
    monkeypatch.setattr(
        launch_rollback,
        "persist_schema_details_fresh_session",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "mark_adobe_manifest_rolled_back",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "_credentials_from_schema",
        lambda *_a, **_k: SimpleNamespace(
            client_secret="s", api_key="k", ims_org="o", client_id="c"
        ),
    )

    async def fake_auth(_creds):
        return "token"

    async def fake_restore(*_a, **_k):
        return {"rules": [], "data_elements": []}, []

    async def fake_delete(*_a, **_k):
        raise AssertionError("disable-and-retain rollback must not delete resources")

    async def fake_list_envs(*_a, **_k):
        return [{"data": {"id": "EN_STG", "attributes": {"stage": "staging"}}}]

    calls: List[str] = []

    async def fake_pre_snapshot(*_a, **kwargs):
        calls.append(f"pre_snapshot:{kwargs.get('library_id')}")
        return {
            "library_id": "LB_PRIOR",
            "pre_snapshot_restored": True,
            "library_url": "https://cdn/prior.js",
        }

    async def fake_surgical(*_a, **_k):
        calls.append("surgical")
        return {"library_id": "LB_NEW_RB"}

    async def fake_disable(*_a, **_k):
        return "RL_NEW_DISABLED"

    monkeypatch.setattr(launch_rollback.autotag_service, "authenticate", fake_auth)
    monkeypatch.setattr(launch_rollback, "_restore_updated_entities", fake_restore)
    monkeypatch.setattr(launch_rollback, "_delete_manifest_entities", fake_delete)
    monkeypatch.setattr(
        launch_rollback.autotag_service, "list_property_environments", fake_list_envs
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "republish_launch_pre_snapshot", fake_pre_snapshot
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "publish_launch_rollback", fake_surgical
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service,
        "disable_launch_resource_for_rollback",
        fake_disable,
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="impl_1",
        config_id=9,
        project_id=1,
    )
    assert result["pre_snapshot_restored"] is True
    assert result["adobe_rollback_status"] == "completed"
    assert result["deleted"] == {"rules": [], "data_elements": []}
    assert result["disabled"]["rules"][0]["id"] == "RL_NEW"
    assert calls == ["pre_snapshot:LB_PRIOR"]


@pytest.mark.asyncio
async def test_execute_adobe_rollback_falls_back_to_surgical(monkeypatch):
    from core.platform.launch import rollback as launch_rollback

    class _Config:
        id = 9
        auto_tag_schema_details = "{}"

    manifest = {
        "property_id": "PR1",
        "heal_context": {"publish_environment": "staging", "scenario_ids": []},
        "created": {"rules": [{"id": "RL_NEW", "name": "New"}], "data_elements": []},
        "updated": {"rules": [], "data_elements": []},
        "publish": {"pre_snapshot": {"library_id": "LB_PRIOR", "environment": "staging"}},
    }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: _Config(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )
    monkeypatch.setattr(launch_rollback, "close_read_session", lambda *_a, **_k: None)
    monkeypatch.setattr(
        launch_rollback,
        "persist_schema_details_fresh_session",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "mark_adobe_manifest_rolled_back",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "_credentials_from_schema",
        lambda *_a, **_k: SimpleNamespace(
            client_secret="s", api_key="k", ims_org="o", client_id="c"
        ),
    )

    async def fake_auth(_creds):
        return "token"

    async def fake_restore(*_a, **_k):
        return {"rules": [], "data_elements": []}, []

    async def fake_delete(*_a, **_k):
        raise AssertionError("disable-and-retain rollback must not delete resources")

    async def fake_list_envs(*_a, **_k):
        return [{"data": {"id": "EN_STG", "attributes": {"stage": "staging"}}}]

    async def fake_pre_snapshot(*_a, **_k):
        raise RuntimeError("assign failed")

    async def fake_surgical(*_a, **_k):
        return {"library_id": "LB_SURGICAL", "environment": "staging"}

    monkeypatch.setattr(launch_rollback.autotag_service, "authenticate", fake_auth)
    monkeypatch.setattr(launch_rollback, "_restore_updated_entities", fake_restore)
    monkeypatch.setattr(launch_rollback, "_delete_manifest_entities", fake_delete)
    monkeypatch.setattr(
        launch_rollback.autotag_service, "list_property_environments", fake_list_envs
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "republish_launch_pre_snapshot", fake_pre_snapshot
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "publish_launch_rollback", fake_surgical
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="impl_1",
        config_id=9,
        project_id=1,
    )
    assert result["pre_snapshot_restored"] is False
    assert result["library_build"]["library_id"] == "LB_SURGICAL"
    assert result["disabled"]["rules"][0]["id"] == "RL_NEW"


@pytest.mark.asyncio
async def test_execute_adobe_rollback_includes_global_page_load_on_full_rollback(
    monkeypatch,
):
    """Full rollback must disable ``|Global|`` page-load heal rules (not no_resources)."""
    from core.platform.launch import rollback as launch_rollback

    class _Config:
        id = 100
        auto_tag_schema_details = "{}"

    manifest = {
        "property_id": "PR1",
        "heal_context": {
            "publish_environment": "development",
            "scenario_ids": ["adobe_page_view"],
            "deploy_all_goals": False,
        },
        "created": {
            "rules": [
                {
                    "id": "RLb92f",
                    "name": "01|Global|Page Load|Adobe Analytics|Page Load",
                    "is_global": True,
                    "scenario_id": "adobe_page_view",
                }
            ],
            "data_elements": [
                {"id": "DEkeep", "name": "01|Global|UniqueEventId"},
            ],
        },
        "updated": {
            "rules": [
                {
                    "id": "RL0ae4",
                    "name": "Page View Rule Using API",
                    "is_global": True,
                    # Legacy co-publish without prior_state must not abort rollback.
                }
            ],
            "data_elements": [],
        },
        "publish": {},
    }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: _Config(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )
    monkeypatch.setattr(launch_rollback, "close_read_session", lambda *_a, **_k: None)
    monkeypatch.setattr(
        launch_rollback,
        "persist_schema_details_fresh_session",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "mark_adobe_manifest_rolled_back",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "_credentials_from_schema",
        lambda *_a, **_k: SimpleNamespace(
            client_secret="s", api_key="k", ims_org="o", client_id="c"
        ),
    )

    published: List[Dict[str, Any]] = []

    async def fake_auth(_creds):
        return "token"

    async def fake_restore(*_a, **_k):
        return {"rules": [], "data_elements": []}, []

    async def fake_list_envs(*_a, **_k):
        return [{"data": {"id": "EN_DEV", "attributes": {"stage": "development"}}}]

    async def fake_surgical(
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        rollback_resource_ids,
        **kwargs,
    ):
        published.append(rollback_resource_ids)
        return {
            "library_id": "LB_ROLLBACK",
            "library_name": "Auto Heal Rollback",
            "environment": "development",
        }

    monkeypatch.setattr(launch_rollback.autotag_service, "authenticate", fake_auth)
    monkeypatch.setattr(launch_rollback, "_restore_updated_entities", fake_restore)
    monkeypatch.setattr(
        launch_rollback.autotag_service, "list_property_environments", fake_list_envs
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "publish_launch_rollback", fake_surgical
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="adobe_impl_100",
        config_id=100,
        project_id=565,
        include_base=False,
    )

    assert result["adobe_rollback_status"] == "completed"
    assert result["library_build"]["library_id"] == "LB_ROLLBACK"
    assert result["disabled"]["rules"][0]["id"] == "RLb92f"
    assert result["deleted"] == {"rules": [], "data_elements": []}
    assert published and "RLb92f" in (published[0].get("rules") or [])
    assert published[0].get("data_elements") == []


@pytest.mark.asyncio
async def test_execute_adobe_rollback_scenario_keeps_global_page_view_rule(
    monkeypatch,
):
    """Event-level rollback of adobe_page_view must still target the Global rule."""
    from core.platform.launch import rollback as launch_rollback

    class _Config:
        id = 100
        auto_tag_schema_details = "{}"

    manifest = {
        "property_id": "PR1",
        "heal_context": {"publish_environment": "development"},
        "created": {
            "rules": [
                {
                    "id": "RLb92f",
                    "name": "01|Global|Page Load|Adobe Analytics|Page Load",
                    "is_global": True,
                    "scenario_id": "adobe_page_view",
                }
            ],
            "data_elements": [],
        },
        "updated": {"rules": [], "data_elements": []},
        "publish": {},
    }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: _Config(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )
    monkeypatch.setattr(launch_rollback, "close_read_session", lambda *_a, **_k: None)
    monkeypatch.setattr(
        launch_rollback,
        "persist_schema_details_fresh_session",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "mark_adobe_manifest_rolled_back",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "_credentials_from_schema",
        lambda *_a, **_k: SimpleNamespace(
            client_secret="s", api_key="k", ims_org="o", client_id="c"
        ),
    )

    async def fake_auth(_creds):
        return "token"

    async def fake_restore(*_a, **_k):
        return {"rules": [], "data_elements": []}, []

    async def fake_list_envs(*_a, **_k):
        return [{"data": {"id": "EN_DEV", "attributes": {"stage": "development"}}}]

    captured: List[Any] = []

    async def fake_surgical(
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        rollback_resource_ids,
        **kwargs,
    ):
        captured.append(rollback_resource_ids)
        return {"library_id": "LB_RB", "environment": "development"}

    monkeypatch.setattr(launch_rollback.autotag_service, "authenticate", fake_auth)
    monkeypatch.setattr(launch_rollback, "_restore_updated_entities", fake_restore)
    monkeypatch.setattr(
        launch_rollback.autotag_service, "list_property_environments", fake_list_envs
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "publish_launch_rollback", fake_surgical
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="adobe_impl_100",
        config_id=100,
        project_id=565,
        scenario_ids=["adobe_page_view"],
        include_base=False,
    )

    assert result["disabled"]["rules"][0]["id"] == "RLb92f"
    assert "RLb92f" in (captured[0].get("rules") or [])

@pytest.mark.asyncio
async def test_execute_adobe_rollback_disables_reused_updated_heal_rules(
    monkeypatch,
):
    """Reused heal rules are recorded as ``updated`` — rollback must disable them.

    Live 2026-07-23: surgical publish restored/co-published those rules with
    enabled=True, so Auto Heal Rollback libraries still showed Enabled.
    """
    from core.platform.launch import rollback as launch_rollback

    class _Config:
        id = 118
        auto_tag_schema_details = "{}"

    manifest = {
        "property_id": "PR1",
        "heal_context": {"publish_environment": "development"},
        "created": {"rules": [], "data_elements": []},
        "updated": {
            "rules": [
                {
                    "id": "RL33b345",
                    "name": "01|Global|Click|Adobe Analytics|Dropdown Menu [798115]",
                    "scenario_id": "dropdown_menu_tracking",
                    "prior_state": {"attributes": {"enabled": True, "name": "prior"}},
                }
            ],
            "data_elements": [],
        },
        "publish": {},
    }

    monkeypatch.setattr(
        launch_rollback,
        "find_config_by_implementation_id",
        lambda *_a, **_k: _Config(),
    )
    monkeypatch.setattr(
        launch_rollback,
        "_validate_rollback_preconditions",
        lambda *_a, **_k: (manifest, {}),
    )
    monkeypatch.setattr(launch_rollback, "close_read_session", lambda *_a, **_k: None)
    monkeypatch.setattr(
        launch_rollback,
        "persist_schema_details_fresh_session",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "mark_adobe_manifest_rolled_back",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        launch_rollback,
        "_credentials_from_schema",
        lambda *_a, **_k: SimpleNamespace(
            client_secret="s", api_key="k", ims_org="o", client_id="c"
        ),
    )

    published: List[Dict[str, Any]] = []
    restored_calls: List[Any] = []

    async def fake_auth(_creds):
        return "token"

    async def fake_restore(_token, _creds, updated, **_k):
        restored_calls.append(updated)
        return {"rules": [], "data_elements": []}, []

    async def fake_list_envs(*_a, **_k):
        return [{"data": {"id": "EN_DEV", "attributes": {"stage": "development"}}}]

    async def fake_surgical(
        access_token,
        credentials,
        property_id,
        environments_result,
        library_name,
        rollback_resource_ids,
        **kwargs,
    ):
        published.append(
            {
                "rollback_resource_ids": rollback_resource_ids,
                "restored_resource_ids": kwargs.get("restored_resource_ids"),
            }
        )
        return {"library_id": "LB_RB", "environment": "development"}

    monkeypatch.setattr(launch_rollback.autotag_service, "authenticate", fake_auth)
    monkeypatch.setattr(launch_rollback, "_restore_updated_entities", fake_restore)
    monkeypatch.setattr(
        launch_rollback.autotag_service, "list_property_environments", fake_list_envs
    )
    monkeypatch.setattr(
        launch_rollback.autotag_service, "publish_launch_rollback", fake_surgical
    )

    result = await launch_rollback.execute_adobe_rollback(
        MagicMock(),
        implementation_id="adobe_impl_118",
        config_id=118,
        project_id=588,
    )

    assert result["disabled"]["rules"][0]["id"] == "RL33b345"
    assert result["deleted"] == {"rules": [], "data_elements": []}
    assert "RL33b345" in (published[0]["rollback_resource_ids"].get("rules") or [])
    assert published[0]["restored_resource_ids"].get("rules") == []
    assert restored_calls and restored_calls[0].get("rules") == []


def test_gtm_record_updated_stores_prior_state():
    manifest = new_deploy_manifest()
    record_gtm_updated(
        manifest,
        "triggers",
        "TR1",
        "AA|Trig",
        event_name="cta_click",
        prior_state={"triggerId": "TR1", "name": "AA|Trig", "type": "customEvent"},
    )
    entry = manifest["updated"]["triggers"][0]
    assert entry["prior_state"]["type"] == "customEvent"


def test_gtm_filter_includes_updated():
    manifest = new_deploy_manifest()
    record_gtm_updated(
        manifest,
        "tags",
        "TG1",
        "Keep",
        event_name="evt_a",
        prior_state={"tagId": "TG1"},
    )
    record_gtm_updated(
        manifest,
        "tags",
        "TG2",
        "Drop",
        event_name="evt_b",
        prior_state={"tagId": "TG2"},
    )
    scoped = filter_gtm_manifest(manifest, event_names=["evt_a"])
    assert [t["id"] for t in scoped["updated"]["tags"]] == ["TG1"]


def test_gtm_get_live_container_version_id_from_live_env():
    class _Resp:
        def __init__(self, code, payload):
            self.status_code = code
            self.headers = {"content-type": "application/json"}
            self._payload = payload

        def json(self):
            return self._payload

    class _Client:
        def request(self, method, url, headers=None, json=None, params=None):
            assert method == "GET"
            if url.endswith("/environments/live"):
                return _Resp(200, {"containerVersionId": "42"})
            return _Resp(404, {})

    assert get_live_container_version_id(_Client(), {}, "1", "2") == "42"


def test_gtm_republish_container_version_posts_publish(monkeypatch):
    from core.platform.gtm import api_client

    monkeypatch.setattr(api_client.time, "sleep", lambda *_: None)
    calls = []

    class _Resp:
        status_code = 200
        text = "ok"
        headers: dict = {}

    class _Client:
        def request(self, method, url, headers=None, json=None, params=None):
            assert method == "POST"
            calls.append(url)
            return _Resp()

    out = republish_container_version(_Client(), {}, "acc", "ctr", "99")
    assert out == "99"
    assert calls[0].endswith("/versions/99:publish")


def test_gtm_restore_updated_entities_puts_prior_state(monkeypatch):
    from core.platform.gtm import rollback as gtm_rollback

    puts: List[str] = []

    class _Client:
        pass

    def fake_put(client, headers, url, payload):
        puts.append(url)
        assert payload["type"] == "customEvent"
        return True, ""

    monkeypatch.setattr(gtm_rollback, "_gtm_put", fake_put)
    monkeypatch.setattr(gtm_rollback.time, "sleep", lambda *_: None)

    updated = {
        "tags": [],
        "triggers": [
            {
                "id": "TR1",
                "name": "Trig",
                "prior_state": {"triggerId": "TR1", "name": "Trig", "type": "customEvent"},
            }
        ],
        "variables": [],
    }
    restored, errors = gtm_rollback._restore_updated_entities(
        _Client(), {}, "https://example/workspaces/1", updated
    )
    assert errors == []
    assert restored["triggers"][0]["id"] == "TR1"
    assert puts[0].endswith("/triggers/TR1")
