"""Unit tests for platform IPublishService wrappers (Step 2.6 P3)."""

from __future__ import annotations

import asyncio

from core.platform.aep_websdk.publish import AepPublishService
from core.platform.gtm.publish import GtmPublishService
from core.platform.interfaces import IPublishService
from core.platform.launch.publish import LaunchPublishService


def test_publish_services_satisfy_protocol():
    assert isinstance(LaunchPublishService(), IPublishService)
    assert isinstance(GtmPublishService(), IPublishService)
    assert isinstance(AepPublishService(), IPublishService)


def test_launch_publish_idempotent_when_already_published():
    result = LaunchPublishService().publish(
        {"publish": {"status": "published", "library_id": "LB1", "build_id": "B1"}},
        "staging",
    )
    assert result["status"] == "already_published"
    assert result["platform"] == "launch"


def test_gtm_publish_delegates_to_workspace_publish(monkeypatch):
    calls = {}

    class _Client:
        pass

    def _fake_publish(client, headers, base, account_id, container_id, *, version_label):
        calls["base"] = base
        calls["account_id"] = account_id
        calls["container_id"] = container_id
        calls["version_label"] = version_label
        return "42", "WS2"

    monkeypatch.setattr(
        "core.platform.gtm.api_client.publish_workspace_version",
        _fake_publish,
    )

    result = GtmPublishService().publish(
        {
            "publish_context": {
                "client": _Client(),
                "headers": {"Authorization": "Bearer x"},
                "account_id": "1",
                "container_id": "2",
                "workspace_id": "3",
                "version_label": "test-v",
            }
        },
        "live",
    )
    assert result["status"] == "published"
    assert result["version_id"] == "42"
    assert result["post_publish_workspace_id"] == "WS2"
    assert calls["account_id"] == "1"
    assert "workspaces/3" in calls["base"]


def test_aep_publish_delegates_to_tags_client():
    class _Tags:
        async def build_and_publish(self, property_id, environment="staging", **kwargs):
            return {
                "library_id": "LB99",
                "property_id": property_id,
                "environment": environment,
                "resource_ids": kwargs.get("resource_ids"),
            }

    result = asyncio.run(
        AepPublishService().publish_async(
            {
                "publish_context": {
                    "tags_client": _Tags(),
                    "property_id": "PR1",
                    "environment_id": "EN1",
                    "rule_ids": ["RL1"],
                    "data_element_ids": ["DE1"],
                }
            },
            "staging",
        )
    )
    assert result["status"] == "published"
    assert result["platform"] == "aep_websdk"
    assert result["result"]["library_id"] == "LB99"
