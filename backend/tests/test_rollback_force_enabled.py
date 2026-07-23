"""Rollback co-publish must preserve enabled=False on disabled rules.

Heal publish force-enables rules during revise/co-publish. Rollback reuses that
path after extension bumps and was re-enabling disabled rules in the library
(live 2026-07-23). force_enabled=False keeps the disable through reconcile.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List

import httpx


def test_patch_revision_defaults_to_force_enabled(adobe_http_mock, aep_credentials):
    from core.deploy.orchestrator import AutotagService

    patched_enabled: List[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH" and "/rules/RLhead" in str(request.url):
            body = json.loads(request.content.decode("utf-8"))
            patched_enabled.append(body["data"]["attributes"].get("enabled"))
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "RLrev_enabled",
                        "type": "rules",
                        "attributes": {"name": "Rule", "enabled": True},
                    }
                },
            )
        return httpx.Response(404, json={"unmatched": str(request.url)})

    adobe_http_mock(handler)
    revised = asyncio.run(
        AutotagService()._patch_launch_resource_revision(
            "tok",
            aep_credentials,
            "rules",
            "RLhead",
            {"name": "Rule", "enabled": False},
            "Rule",
        )
    )
    assert revised == "RLrev_enabled"
    assert patched_enabled == [True]


def test_patch_revision_preserves_disabled_when_force_enabled_false(
    adobe_http_mock, aep_credentials
):
    from core.deploy.orchestrator import AutotagService

    patched_enabled: List[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH" and "/rules/RLhead" in str(request.url):
            body = json.loads(request.content.decode("utf-8"))
            patched_enabled.append(body["data"]["attributes"].get("enabled"))
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": "RLrev_disabled",
                        "type": "rules",
                        "attributes": {"name": "Rule", "enabled": False},
                    }
                },
            )
        return httpx.Response(404, json={"unmatched": str(request.url)})

    adobe_http_mock(handler)
    revised = asyncio.run(
        AutotagService()._patch_launch_resource_revision(
            "tok",
            aep_credentials,
            "rules",
            "RLhead",
            {"name": "Rule", "enabled": False},
            "Rule",
            force_enabled=False,
        )
    )
    assert revised == "RLrev_disabled"
    assert patched_enabled == [False]


def test_ensure_dirty_ends_disabled_when_force_enabled_false(
    adobe_http_mock, aep_credentials
):
    from core.deploy.orchestrator import AutotagService

    enabled_sequence: List[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH" and "/rules/RLhead" in str(request.url):
            body = json.loads(request.content.decode("utf-8"))
            enabled_sequence.append(body["data"]["attributes"].get("enabled"))
            return httpx.Response(200, json={"data": {"id": "RLhead", "type": "rules"}})
        return httpx.Response(404, json={"unmatched": str(request.url)})

    adobe_http_mock(handler)
    asyncio.run(
        AutotagService()._ensure_launch_resource_dirty_for_revision(
            "tok",
            aep_credentials,
            "rules",
            "RLhead",
            {"name": "Rule", "dirty": False, "enabled": False},
            resource_name="Rule",
            force_enabled=False,
        )
    )
    assert enabled_sequence == [True, False]


def test_publish_launch_rollback_passes_force_enabled_false(monkeypatch):
    from core.heal.launch.deploy import rollback as rollback_mod

    captured: Dict[str, Any] = {}

    class FakeService:
        async def capture_environment_upstream_extension_revision_ids(self, *_a, **_k):
            return set()

        async def release_launch_environment(self, *_a, **_k):
            return None

        async def prepare_launch_rollback_resources(self, *_a, **_k):
            return {"rules": ["RLdisabled"], "data_elements": [], "extensions": []}

        async def prepare_launch_resources_for_library(self, *args, **kwargs):
            captured.setdefault("calls", []).append(
                {
                    "force_enabled": kwargs.get("force_enabled", True),
                    "resources_already_revised": kwargs.get(
                        "resources_already_revised", False
                    ),
                    "rules": list((args[2] if len(args) > 2 else kwargs.get("resources") or {}).get("rules") or []),
                }
            )
            return {
                "rules": list(
                    (args[2] if len(args) > 2 else {}).get("rules")
                    or kwargs.get("resources", {}).get("rules")
                    or []
                ),
                "data_elements": [],
                "extensions": ["EXrev1"] if captured["calls"][-1]["resources_already_revised"] else [],
            }

        async def create_launch_library(self, *_a, **_k):
            return {"data": {"id": "LBrollback"}}

        async def add_resources_to_launch_library(self, *_a, **_k):
            return None

        async def _build_launch_library_in_environment(self, *_a, **_k):
            return "BLdev", {
                "data": {
                    "attributes": {
                        "artifact": "https://assets.adobedtm.com/launch-dev.min.js"
                    }
                }
            }

    monkeypatch.setattr(
        "core.deploy.orchestrator.validate_launch_publish_readiness",
        lambda *_a, **_k: None,
    )
    monkeypatch.setattr(
        "core.deploy.orchestrator.find_launch_environment_id",
        lambda envs, stage: f"EN_{stage}",
    )
    monkeypatch.setattr(
        "core.deploy.orchestrator.extract_launch_build_artifact_url",
        lambda _build: "https://assets.adobedtm.com/launch-dev.min.js",
    )

    result = asyncio.run(
        rollback_mod.publish_launch_rollback(
            FakeService(),  # type: ignore[arg-type]
            "tok",
            object(),
            "PRtest",
            [
                {"id": "EN_development", "attributes": {"stage": "development"}},
                {"id": "EN_staging", "attributes": {"stage": "staging"}},
                {"id": "EN_production", "attributes": {"stage": "production"}},
            ],
            "Auto Heal Rollback test",
            {"rules": ["RLhead"], "data_elements": []},
            target_environment="development",
        )
    )

    assert captured["calls"][0]["force_enabled"] is False
    assert captured["calls"][0]["resources_already_revised"] is True
    assert result["library_id"] == "LBrollback"
    assert result["resources_disabled"]["rules"] == 1
