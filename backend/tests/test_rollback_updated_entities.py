"""Phase 3.1 — rollback restores ``updated[].prior_state`` and uses ``publish.pre_snapshot``."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple
from unittest.mock import AsyncMock, MagicMock

import pytest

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
        def get(self, url, headers=None):
            if url.endswith("/environments/live"):
                return _Resp(200, {"containerVersionId": "42"})
            return _Resp(404, {})

    assert get_live_container_version_id(_Client(), {}, "1", "2") == "42"


def test_gtm_republish_container_version_posts_publish():
    calls = []

    class _Resp:
        status_code = 200
        text = "ok"

    class _Client:
        def post(self, url, headers=None, json=None):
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
