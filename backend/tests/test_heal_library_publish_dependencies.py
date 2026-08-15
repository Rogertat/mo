"""Fix 1–4 regression: reused data elements in heal library publish, not rollback.

Covers:
- Unchanged DEs + updated/created rule → library includes both
- Manifest present does not invent property-wide dirty resources
- Reused DEs land in ``required`` (not ``created``) and stay out of rollback
- Skip-unchanged DE path records ``required`` for publish
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.heal.launch.deploy.data_elements import (
    DATA_ELEMENT_DELEGATE,
    process_single_data_element,
)
from core.heal.launch.deploy.deploy_orchestrator import run_heal_library_publish
from core.heal.launch.deploy.manifest import (
    collect_heal_publish_resource_ids,
    heal_manifest_has_publishable_changes,
    resolve_heal_library_publish_resource_ids,
)
from core.platform.launch.manifest import (
    filter_manifest_for_rollback,
    manifest_rollback_resource_ids,
    new_adobe_deploy_manifest,
    record_created,
    record_required,
    record_updated,
)


def test_collect_heal_publish_resource_ids_excludes_required_bucket():
    """Mutation tracking stays created/updated only — required is publish-only."""
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_NEW", "Page Load")
    record_required(manifest, "data_elements", "DE_REUSED", "01|Global|Name")

    mutation_ids = collect_heal_publish_resource_ids(manifest)
    assert mutation_ids == {
        "rules": ["RL_NEW"],
        "data_elements": [],
        "extensions": [],
    }

    publish_ids = resolve_heal_library_publish_resource_ids(manifest)
    assert publish_ids["rules"] == ["RL_NEW"]
    assert publish_ids["data_elements"] == ["DE_REUSED"]


def test_heal_manifest_has_publishable_changes_ignores_required_only():
    manifest = new_adobe_deploy_manifest()
    record_required(manifest, "data_elements", "DE_REUSED", "01|Global|Name")
    assert heal_manifest_has_publishable_changes(manifest) is False

    record_created(manifest, "rules", "RL_NEW", "Page Load")
    assert heal_manifest_has_publishable_changes(manifest) is True


def test_unchanged_de_plus_new_rule_publish_includes_both_rollback_excludes_de():
    """Primary Fix 1+3 scenario from the xerabank heal failure."""
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_NEW", "Page Load Rule")
    record_required(manifest, "data_elements", "DE27298", "01|Global|UniqueEventId")
    record_required(manifest, "data_elements", "DEee3285", "02|Global|Name")
    record_required(manifest, "data_elements", "DE21251", "03|Global|Path")
    record_required(manifest, "data_elements", "DE84505", "04|Global|Url")

    publish_ids = resolve_heal_library_publish_resource_ids(manifest)
    assert publish_ids["rules"] == ["RL_NEW"]
    assert publish_ids["data_elements"] == [
        "DE27298",
        "DEee3285",
        "DE21251",
        "DE84505",
    ]

    scoped = filter_manifest_for_rollback(manifest)
    assert scoped["required"] == {"rules": [], "data_elements": []}
    rollback_ids = manifest_rollback_resource_ids(scoped["created"])
    assert rollback_ids == {
        "rules": ["RL_NEW"],
        "data_elements": [],
        "extensions": [],
    }


def test_resolve_does_not_pull_property_wide_dirty_ids():
    """Even with a manifest, only heal-scoped ids are published — never invent dirty ones."""
    manifest = new_adobe_deploy_manifest()
    record_updated(manifest, "rules", "RL_UPDATED", "Updated Rule")
    # Caller must not pass property-wide dirty listing; empty deploy_resource_ids stays scoped.
    resolved = resolve_heal_library_publish_resource_ids(manifest, None)
    assert resolved == {
        "rules": ["RL_UPDATED"],
        "data_elements": [],
        "extensions": [],
    }
    # Explicit heal-scoped extras are allowed; random dirty ids only if caller supplies them.
    resolved_with_run = resolve_heal_library_publish_resource_ids(
        manifest,
        {"rules": [], "data_elements": ["DE_HEAL_SCOPED"], "extensions": []},
    )
    assert resolved_with_run["data_elements"] == ["DE_HEAL_SCOPED"]


@pytest.mark.asyncio
async def test_skip_unchanged_data_element_records_required_not_created():
    settings = '{"path":"pageInfo.name"}'
    existing = {
        "id": "DE_REUSED",
        "type": "data_elements",
        "attributes": {
            "name": "02|Global|Name",
            "enabled": True,
            "dirty": False,
            "delegate_descriptor_id": DATA_ELEMENT_DELEGATE,
            "settings": settings,
        },
    }
    service = SimpleNamespace(
        find_property_resource_by_name=AsyncMock(return_value=existing),
    )
    manifest = new_adobe_deploy_manifest()

    result = await process_single_data_element(
        service,
        client=SimpleNamespace(),
        url="https://reactor.example/data_elements",
        headers={},
        property_id="PR123",
        client_data_id="EX_CDL",
        element={
            "name": "02|Global|Name",
            "settings": settings,
        },
        reuse_existing=True,
        record_adobe_created=None,
        record_adobe_updated=None,
        record_adobe_required=record_required,
        deploy_manifest=manifest,
    )

    assert result == {"data": existing}
    assert manifest["created"]["data_elements"] == []
    assert manifest["updated"]["data_elements"] == []
    assert manifest["required"]["data_elements"][0]["id"] == "DE_REUSED"

    publish_ids = resolve_heal_library_publish_resource_ids(manifest)
    assert publish_ids["data_elements"] == ["DE_REUSED"]

    scoped = filter_manifest_for_rollback(manifest)
    assert manifest_rollback_resource_ids(scoped["created"])["data_elements"] == []


@pytest.mark.asyncio
async def test_run_heal_library_publish_passes_required_and_deploy_run_des():
    """Orchestrator publish scope includes manifest required + deploy-run DE ids."""
    captured: dict = {}

    class _Service:
        async def publish_launch_library(self, *args, **kwargs):
            captured["deploy_resource_ids"] = kwargs.get("deploy_resource_ids")
            captured["deploy_manifest"] = kwargs.get("deploy_manifest")
            return {"skipped": False, "library_id": "LB1"}

    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_NEW", "Page Load")
    record_required(manifest, "data_elements", "DE_FROM_REQUIRED", "01|Global|UniqueEventId")
    manifest["contract_provenance"] = {"validation": {"publish_authorized": True}}

    await run_heal_library_publish(
        _Service(),
        access_token="token",
        credentials=object(),
        property_id="PR123",
        environments_result=[],
        heal_context={"publish_environment": "development"},
        deploy_manifest=manifest,
        rules_to_create=[{"name": "Page Load"}],
        rules_results=[{"id": "RL_NEW"}],
        data_element_results=[
            {"data": {"id": "DE_FROM_REQUIRED"}},
            {"data": {"id": "DE_FROM_RUN_ONLY"}},
        ],
    )

    ids = captured["deploy_resource_ids"]
    assert "RL_NEW" in ids["rules"]
    assert "DE_FROM_REQUIRED" in ids["data_elements"]
    assert "DE_FROM_RUN_ONLY" in ids["data_elements"]
    # Surgical: required DE is not in created for rollback.
    assert captured["deploy_manifest"]["created"]["data_elements"] == []
    assert any(
        item.get("id") == "DE_FROM_REQUIRED"
        for item in captured["deploy_manifest"]["required"]["data_elements"]
    )


def test_resolve_launch_library_resources_never_calls_dirty_listing():
    from core.deploy.orchestrator import AdobeCredentials, AutotagService

    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fail_if_dirty_called(*_args, **_kwargs):
        raise AssertionError("property-wide dirty listing must not be used")

    service.list_property_dirty_resource_ids = fail_if_dirty_called  # type: ignore[method-assign]

    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_MANIFEST", "Manifest Rule")
    record_required(manifest, "data_elements", "DE_REQUIRED", "02|Global|Name")

    resolved = asyncio.run(
        service.resolve_launch_library_resources(
            "token",
            credentials,
            "PR123",
            deploy_resource_ids={
                "rules": [],
                "data_elements": ["DE_RUN"],
                "extensions": [],
            },
            deploy_manifest=manifest,
        )
    )
    assert resolved["rules"] == ["RL_MANIFEST"]
    assert resolved["data_elements"] == ["DE_REQUIRED", "DE_RUN"]
    assert resolved["extensions"] == []
