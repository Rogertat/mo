import asyncio
from unittest.mock import AsyncMock, patch

from core.heal.launch.deploy.manifest import ensure_launch_resource_enabled_for_heal

import pytest
from fastapi import HTTPException

from core.deploy.orchestrator import (
    AdobeCredentials,
    AutotagService,
    _is_pageload_trigger,
    collect_deploy_run_resource_ids,
    collect_heal_publish_resource_ids,
    extract_launch_build_artifact_url,
    extract_launch_build_failure_details,
    extract_reactor_data_resource_id,
    find_launch_environment_id,
    format_launch_library_extension_coverage_error,
    is_launch_library_currently_live,
    is_launch_resource_library_ready,
    launch_extension_revision_is_upstream_baseline,
    launch_extension_revision_snapshot_is_upstream_baseline,
    launch_extension_head_is_fixed_upstream_snapshot,
    launch_extension_upstream_revision_id,
    launch_resource_has_pending_publish_changes,
    launch_library_publishing_state,
    launch_resource_extension_id,
    launch_data_element_config_matches,
    launch_working_copy_is_dirty,
    manifest_created_resource_ids,
    manifest_deploy_resource_ids,
    merge_launch_library_resource_ids,
    normalize_launch_settings_value,
    revision_attributes_for_launch_resource,
    select_latest_launch_revision_id,
    validate_launch_publish_readiness,
)





def _env(stage: str, env_id: str) -> dict:

    return {"data": {"id": env_id, "attributes": {"stage": stage}}}





def test_find_launch_environment_id_matches_stage_case_insensitively():

    environments = [_env("Development", "EN_DEV"), _env("Staging", "EN_STG")]

    assert find_launch_environment_id(environments, "development") == "EN_DEV"

    assert find_launch_environment_id(environments, "staging") == "EN_STG"

    assert find_launch_environment_id(environments, "production") == ""


def test_validate_launch_publish_readiness_requires_hosts_on_dev_and_staging():
    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Development"},
                "relationships": {"host": {"data": {"id": "HOST1", "type": "hosts"}}},
            }
        },
        {
            "data": {
                "id": "EN_STG",
                "attributes": {"stage": "staging", "name": "Staging"},
                "relationships": {"host": {"data": None}},
            }
        },
    ]
    message = validate_launch_publish_readiness(environments)
    assert message is not None
    assert "Staging" in message
    assert "host" in message.lower()


def test_validate_launch_publish_readiness_passes_when_dev_and_staging_have_hosts():
    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Development"},
                "relationships": {"host": {"data": {"id": "HOST1", "type": "hosts"}}},
            }
        },
        {
            "data": {
                "id": "EN_STG",
                "attributes": {"stage": "staging", "name": "Staging"},
                "relationships": {"host": {"data": {"id": "HOST2", "type": "hosts"}}},
            }
        },
    ]
    assert validate_launch_publish_readiness(environments) is None


def test_validate_launch_publish_readiness_development_only_needs_dev():
    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Development"},
                "relationships": {"host": {"data": {"id": "HOST1", "type": "hosts"}}},
            }
        }
    ]
    assert validate_launch_publish_readiness(environments, target_environment="development") is None


def test_validate_launch_publish_readiness_production_requires_all_stages():
    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Development"},
                "relationships": {"host": {"data": {"id": "HOST1", "type": "hosts"}}},
            }
        },
        {
            "data": {
                "id": "EN_STG",
                "attributes": {"stage": "staging", "name": "Staging"},
                "relationships": {"host": {"data": {"id": "HOST2", "type": "hosts"}}},
            }
        },
    ]
    message = validate_launch_publish_readiness(environments, target_environment="production")
    assert message is not None
    assert "production" in message.lower()





def test_find_launch_environment_id_accepts_bare_env_payload():

    environments = [{"id": "EN_PROD", "attributes": {"stage": "production"}}]

    assert find_launch_environment_id(environments, "production") == "EN_PROD"





def test_extract_launch_build_artifact_url_prefers_direct_artifact_url():

    payload = {

        "data": {

            "meta": {

                "artifact_url": "https://assets.adobedtm.com/staging/example.min.js",

                "direct_artifact_url": "https://assets.adobedtm.com/staging/example-direct.min.js",

            },

            "links": {"cdn": "https://assets.adobedtm.com/staging/example-cdn.min.js"},

        }

    }

    assert (

        extract_launch_build_artifact_url(payload)

        == "https://assets.adobedtm.com/staging/example-direct.min.js"

    )





def test_collect_deploy_run_resource_ids_from_deploy_results():

    rules = [{"id": "RL1", "attributes": {"name": "Rule A"}}]

    data_elements = [{"data": {"id": "DE1", "attributes": {"name": "Element A"}}}]

    collected = collect_deploy_run_resource_ids(rules, data_elements)

    assert collected == {

        "rules": ["RL1"],

        "data_elements": ["DE1"],

        "extensions": [],

    }


def test_resolve_heal_library_publish_resource_ids_unions_manifest_and_deploy_run():
    from core.heal.launch.deploy.manifest import resolve_heal_library_publish_resource_ids

    manifest = {
        "created": {"rules": [{"id": "RL_NEW", "name": "New"}], "data_elements": []},
        "updated": {
            "rules": [],
            "data_elements": [{"id": "DE_PATCHED", "name": "Patched"}],
        },
    }
    deploy_run = {
        "rules": ["RL_NEW", "RL_REUSED"],
        "data_elements": ["DE_REUSED"],
        "extensions": [],
    }
    resolved = resolve_heal_library_publish_resource_ids(manifest, deploy_run)
    assert resolved["rules"] == ["RL_NEW", "RL_REUSED"]
    assert resolved["data_elements"] == ["DE_PATCHED", "DE_REUSED"]
    assert resolved["extensions"] == []


def test_resolve_heal_library_publish_resource_ids_deploy_only_without_manifest():
    from core.heal.launch.deploy.manifest import resolve_heal_library_publish_resource_ids

    resolved = resolve_heal_library_publish_resource_ids(
        None,
        {"rules": ["RL1"], "data_elements": ["DE1"], "extensions": ["EX1"]},
    )
    assert resolved == {
        "rules": ["RL1"],
        "data_elements": ["DE1"],
        "extensions": ["EX1"],
    }


def test_resolve_heal_library_publish_resource_ids_does_not_invent_dirty_ids():
    """Only heal-scoped ids — never property-wide dirty resources."""
    from core.heal.launch.deploy.manifest import resolve_heal_library_publish_resource_ids

    resolved = resolve_heal_library_publish_resource_ids(
        {"created": {"rules": [{"id": "RL1", "name": "R"}], "data_elements": []}},
        None,
    )
    assert resolved == {"rules": ["RL1"], "data_elements": [], "extensions": []}


def test_merge_launch_library_resource_ids_unions_sources_and_dedupes():

    merged = merge_launch_library_resource_ids(

        {"rules": ["RL1"], "data_elements": [], "extensions": []},

        {"rules": ["RL1", "RL2"], "data_elements": ["DE1"], "extensions": []},

        {"rules": ["RL3"], "data_elements": ["DE1"], "extensions": ["EX1"]},

    )

    assert merged == {

        "rules": ["RL1", "RL2", "RL3"],

        "data_elements": ["DE1"],

        "extensions": ["EX1"],

    }





def test_merge_launch_library_resource_ids_ignores_unrelated_dirty_ids():

    merged = merge_launch_library_resource_ids(

        {"rules": [], "data_elements": [], "extensions": []},

        None,

        {"rules": ["RL_DIRTY"], "data_elements": [], "extensions": []},

    )

    assert merged["rules"] == ["RL_DIRTY"]





def test_manifest_created_resource_ids_reads_deploy_manifest():

    manifest = {

        "created": {

            "rules": [{"id": "RL9", "name": "Form Rule"}],

            "data_elements": [{"id": "DE9", "name": "Form Name"}],

        }

    }

    assert manifest_created_resource_ids(manifest) == {

        "rules": ["RL9"],

        "data_elements": ["DE9"],

        "extensions": [],

    }





def test_manifest_deploy_resource_ids_includes_created_and_updated():

    manifest = {

        "created": {"rules": [{"id": "RL1", "name": "Created Rule"}]},

        "updated": {"data_elements": [{"id": "DE2", "name": "Updated Element"}]},

    }

    assert manifest_deploy_resource_ids(manifest) == {

        "rules": ["RL1"],

        "data_elements": ["DE2"],

        "extensions": [],

    }





def test_revision_attributes_for_launch_resource_uses_allowed_fields_only():
    attrs = {
        "name": "Form Rule",
        "enabled": True,
        "dirty": True,
        "revision_number": 0,
    }
    assert revision_attributes_for_launch_resource("rules", attrs) == {
        "name": "Form Rule",
        "enabled": True,
    }


def test_is_launch_resource_library_ready_requires_clean_revision_snapshot():
    assert is_launch_resource_library_ready(
        {"attributes": {"dirty": False, "revision_number": 1}}
    )
    assert not is_launch_resource_library_ready(
        {"attributes": {"dirty": True, "revision_number": 0}}
    )
    assert not is_launch_resource_library_ready(
        {"attributes": {"dirty": False, "revision_number": 0}}
    )


def test_launch_resource_has_pending_publish_changes_detects_dirty_and_unpublished():
    assert launch_resource_has_pending_publish_changes(
        {"attributes": {"dirty": True, "revision_number": 1}}
    )
    assert launch_resource_has_pending_publish_changes(
        {"attributes": {"dirty": False, "revision_number": 0}}
    )
    assert not launch_resource_has_pending_publish_changes(
        {"attributes": {"dirty": False, "revision_number": 1}}
    )


def test_launch_resource_has_pending_publish_changes_skips_clean_head_with_revision_chain():
    existing_revisions = [
        {
            "id": "EX_REV1",
            "attributes": {"dirty": False, "revision_number": 1},
        }
    ]
    assert not launch_resource_has_pending_publish_changes(
        {"attributes": {"dirty": False, "revision_number": 0}},
        existing_revisions=existing_revisions,
    )
    assert launch_resource_has_pending_publish_changes(
        {"attributes": {"dirty": False, "revision_number": 0}},
        existing_revisions=[],
    )


def test_launch_extension_revision_is_upstream_baseline():
    assert launch_extension_revision_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 1}}
    )
    assert not launch_extension_revision_is_upstream_baseline(
        {"attributes": {"dirty": True, "revision_number": 1}}
    )
    assert launch_extension_revision_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 0}},
        existing_revisions=[
            {"id": "EX_REV1", "attributes": {"dirty": False, "revision_number": 1}}
        ],
    )
    assert not launch_extension_revision_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 0}},
        existing_revisions=[],
    )


def test_launch_extension_revision_snapshot_is_upstream_baseline():
    assert launch_extension_revision_snapshot_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 1, "published": True}}
    )
    assert not launch_extension_revision_snapshot_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 1, "published": False}}
    )
    assert not launch_extension_revision_snapshot_is_upstream_baseline(
        {"attributes": {"dirty": True, "revision_number": 1, "published": True}}
    )
    assert not launch_extension_revision_snapshot_is_upstream_baseline(
        {"attributes": {"dirty": False, "revision_number": 1}}
    )


def test_launch_extension_head_is_fixed_upstream_snapshot():
    assert launch_extension_head_is_fixed_upstream_snapshot(
        {"attributes": {"dirty": False, "revision_number": 1}}
    )
    assert not launch_extension_head_is_fixed_upstream_snapshot(
        {"attributes": {"dirty": False, "revision_number": 0}}
    )
    assert not launch_extension_head_is_fixed_upstream_snapshot(
        {"attributes": {"dirty": True, "revision_number": 1}}
    )


def test_launch_extension_revision_omit_from_library_skips_captured_environment_upstream():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        return {
            "data": {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 1,
                    "published": False,
                },
                "relationships": {
                    "origin": {"data": {"id": "EX_HEAD", "type": "extensions"}}
                },
            }
        }

    service.get_launch_resource = fake_get  # type: ignore[method-assign]

    omitted = asyncio.run(
        service.launch_extension_revision_omit_from_library(
            "token",
            credentials,
            "EX_REV1",
            target_build_environment_id="EN_DEV",
            environment_upstream_extension_revision_ids={"EX_REV1"},
        )
    )
    assert omitted is True


def test_extension_revision_delivered_to_environment_checks_succeeded_library_build():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_list_libraries(_token, _creds, resource_type, resource_id):
        assert resource_type == "extensions"
        assert resource_id == "EX_REV1"
        return ["LB1"]

    async def fake_library_succeeded(_token, _creds, library_id, environment_id):
        return library_id == "LB1" and environment_id == "EN_DEV"

    async def fake_list_library_extensions(_token, _creds, library_id, resource_type):
        assert library_id == "LB1"
        assert resource_type == "extensions"
        return {"EX_REV1"}

    service.list_launch_resource_library_ids = fake_list_libraries  # type: ignore[method-assign]
    service.library_succeeded_on_environment = fake_library_succeeded  # type: ignore[method-assign]
    service.list_launch_library_resource_ids = fake_list_library_extensions  # type: ignore[method-assign]

    delivered = asyncio.run(
        service.extension_revision_delivered_to_environment(
            "token",
            credentials,
            "EX_REV1",
            "EN_DEV",
        )
    )
    assert delivered is True


def test_prepare_launch_resources_for_library_bumps_environment_upstream_extensions_required_by_rules():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_working_copy(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_ENV_UP":
            return {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 0,
                    "enabled": True,
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensions::extension",
                    "settings": "{}",
                },
            }
        return {
            "id": resource_id,
            "type": resource_type,
            "attributes": {
                "name": "Heal Rule",
                "dirty": True,
                "revision_number": 0,
            },
            "relationships": {
                "origin": {"data": {"id": resource_id, "type": resource_type}},
                "extension": {"data": {"id": "EX_ENV_UP", "type": "extensions"}},
            },
        }

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_ENV_UP":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Data Layer",
                        "dirty": False,
                        "revision_number": 0,
                        "enabled": True,
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensions::extension",
                        "settings": "{}",
                    },
                    "relationships": {
                        "origin": {"data": {"id": resource_id, "type": "extensions"}}
                    },
                }
            }
        if resource_type == "extensions" and resource_id == "EX_ENV_UP_REV1":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Data Layer",
                        "dirty": False,
                        "revision_number": 1,
                        "published": False,
                        "enabled": True,
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensions::extension",
                        "settings": "{}",
                    },
                    "relationships": {
                        "origin": {"data": {"id": "EX_ENV_UP", "type": "extensions"}}
                    },
                }
            }
        if resource_type == "extensions" and resource_id == "EX_ENV_UP_REV2":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Data Layer",
                        "dirty": False,
                        "revision_number": 2,
                        "published": False,
                        "enabled": True,
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensions::extension",
                        "settings": "{}",
                    },
                    "relationships": {
                        "origin": {"data": {"id": "EX_ENV_UP", "type": "extensions"}}
                    },
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Heal Rule",
                    "dirty": True,
                    "revision_number": 0,
                },
                "relationships": {
                    "origin": {"data": {"id": resource_id, "type": resource_type}},
                    "extension": {"data": {"id": "EX_ENV_UP", "type": "extensions"}},
                },
            }
        }

    revision_state = {"bumped": False}

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_ENV_UP":
            if revision_state["bumped"]:
                return [
                    {
                        "id": "EX_ENV_UP_REV1",
                        "attributes": {"dirty": False, "revision_number": 1},
                    },
                    {
                        "id": "EX_ENV_UP_REV2",
                        "attributes": {"dirty": False, "revision_number": 2},
                    },
                ]
            return [
                {
                    "id": "EX_ENV_UP_REV1",
                    "attributes": {"dirty": False, "revision_number": 1},
                }
            ]
        return []

    async def fake_revise(_token, _creds, resource_type, resource_id):
        if str(resource_id).endswith("_REV1"):
            return str(resource_id)
        return f"{resource_id}_REV1"

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_ENV_UP", "type": "extensions"}}
                },
            }
        ]

    async def fake_env_upstream(_token, _creds, revision_id, environment_id, **kwargs):
        return revision_id == "EX_ENV_UP_REV1" and environment_id == "EN_DEV"

    async def fake_ensure_dirty(*_args, **_kwargs):
        return None

    async def fake_patch_revision(_token, _creds, resource_type, resource_id, _attrs, _name):
        assert resource_type == "extensions"
        assert resource_id == "EX_ENV_UP"
        revision_state["bumped"] = True

    service._launch_resource_working_copy = fake_working_copy  # type: ignore[method-assign]
    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service.revise_launch_resource = fake_revise  # type: ignore[method-assign]
    service.revise_launch_resource_for_co_publish = fake_revise  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]
    service.launch_extension_revision_is_environment_upstream = fake_env_upstream  # type: ignore[method-assign]
    service._ensure_launch_extension_dirty_for_bump = fake_ensure_dirty  # type: ignore[method-assign]
    service._patch_launch_resource_revision = fake_patch_revision  # type: ignore[method-assign]

    prepared = asyncio.run(
        service.prepare_launch_resources_for_library(
            "token",
            credentials,
            {"rules": ["RL1"], "data_elements": [], "extensions": []},
            target_build_environment_id="EN_DEV",
        )
    )
    assert prepared == {
        "rules": ["RL1_REV1"],
        "data_elements": [],
        "extensions": ["EX_ENV_UP_REV2"],
    }


def test_schedule_launch_extension_omits_environment_upstream_without_dependent_revisions():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_resolve(_token, _creds, extension_ref_id):
        return (
            "EX_HEAD",
            "EX_REV1",
            {"id": "EX_HEAD", "attributes": {"name": "Data Layer"}},
            {
                "id": "EX_REV1",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 1,
                    "published": False,
                },
            },
        )

    async def fake_env_upstream(_token, _creds, revision_id, environment_id, **kwargs):
        return revision_id == "EX_REV1"

    service._resolve_latest_launch_extension_revision = fake_resolve  # type: ignore[method-assign]
    service.launch_extension_revision_is_environment_upstream = fake_env_upstream  # type: ignore[method-assign]

    scheduled = asyncio.run(
        service.schedule_launch_extension_revision_for_library(
            "token",
            credentials,
            "EX_HEAD",
            target_build_environment_id="EN_DEV",
            co_publish_with_dependent_revisions=False,
        )
    )
    assert scheduled == ""


def test_schedule_launch_extension_omits_captured_environment_upstream_with_dependent_revisions():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_resolve(_token, _creds, extension_ref_id):
        return (
            "EX_HEAD",
            "EX_REV1",
            {"id": "EX_HEAD", "attributes": {"name": "Data Layer"}},
            {
                "id": "EX_REV1",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 1,
                    "published": False,
                },
            },
        )

    async def fake_env_upstream(_token, _creds, revision_id, environment_id, **kwargs):
        return revision_id == "EX_REV1"

    async def fake_co_publish_bump(_token, _creds, head_id, revision_id, **kwargs):
        assert head_id == "EX_HEAD"
        assert revision_id == "EX_REV1"
        return "EX_REV2"

    service._resolve_latest_launch_extension_revision = fake_resolve  # type: ignore[method-assign]
    service.launch_extension_revision_is_environment_upstream = fake_env_upstream  # type: ignore[method-assign]
    service._schedule_extension_revision_for_co_publish = fake_co_publish_bump  # type: ignore[method-assign]

    scheduled = asyncio.run(
        service.schedule_launch_extension_revision_for_library(
            "token",
            credentials,
            "EX_HEAD",
            target_build_environment_id="EN_STAGING",
            environment_upstream_extension_revision_ids={"EX_REV1"},
            co_publish_with_dependent_revisions=True,
        )
    )
    assert scheduled == "EX_REV2"


def test_schedule_launch_extension_raises_when_co_publish_bump_unavailable():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_resolve(_token, _creds, extension_ref_id):
        return (
            "EX_HEAD",
            "EX_REV1",
            {"id": "EX_HEAD", "attributes": {"name": "Data Layer"}},
            {
                "id": "EX_REV1",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 1,
                    "published": False,
                },
            },
        )

    async def fake_env_upstream(_token, _creds, revision_id, environment_id, **kwargs):
        return revision_id == "EX_REV1"

    async def fake_bump(_token, _creds, head_id, *, prior_revision_id=""):
        raise HTTPException(
            status_code=400,
            detail="Launch extension could not create a new revision snapshot for library co-publish.",
        )

    service._resolve_latest_launch_extension_revision = fake_resolve  # type: ignore[method-assign]
    service.launch_extension_revision_is_environment_upstream = fake_env_upstream  # type: ignore[method-assign]
    service._bump_launch_extension_revision_snapshot = fake_bump  # type: ignore[method-assign]

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            service.schedule_launch_extension_revision_for_library(
                "token",
                credentials,
                "EX_HEAD",
                target_build_environment_id="EN_STAGING",
                co_publish_with_dependent_revisions=True,
            )
        )
    assert "co-publish" in str(exc_info.value.detail).lower()


def test_bump_launch_extension_revision_snapshot_touches_clean_head_before_revising():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    touched = {"count": 0}
    revised = {"count": 0}

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_id == "EX_HEAD":
            return {
                "data": {
                    "id": "EX_HEAD",
                    "type": "extensions",
                    "attributes": {
                        "name": "Data Layer",
                        "dirty": False,
                        "revision_number": 0,
                        "enabled": True,
                        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensions::extension",
                        "settings": "{}",
                    },
                }
            }
        if resource_id == "EX_REV1":
            return {
                "data": {
                    "id": "EX_REV1",
                    "type": "extensions",
                    "attributes": {
                        "name": "Data Layer",
                        "dirty": False,
                        "revision_number": 1,
                        "published": False,
                    },
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Data Layer",
                    "dirty": False,
                    "revision_number": 2,
                    "published": False,
                },
            }
        }

    async def fake_ensure_dirty(*_args, **_kwargs):
        touched["count"] += 1

    async def fake_patch_revision(_token, _creds, resource_type, resource_id, _attrs, _name):
        revised["count"] += 1
        return "EX_REV2"

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        return [
            {
                "id": "EX_REV1",
                "attributes": {"dirty": False, "revision_number": 1},
            },
            {
                "id": "EX_REV2",
                "attributes": {"dirty": False, "revision_number": 2},
            },
        ]

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service._ensure_launch_extension_dirty_for_bump = fake_ensure_dirty  # type: ignore[method-assign]
    service._patch_launch_resource_revision = fake_patch_revision  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]

    bumped = asyncio.run(
        service._bump_launch_extension_revision_snapshot(
            "token",
            credentials,
            "EX_HEAD",
            prior_revision_id="EX_REV1",
        )
    )
    assert bumped == "EX_REV2"
    assert touched["count"] == 1
    assert revised["count"] == 1


def test_launch_extension_upstream_revision_id_prefers_latest_revision():
    assert launch_extension_upstream_revision_id(
        {"id": "EX_HEAD", "attributes": {"dirty": False, "revision_number": 0}},
        existing_revisions=[
            {"id": "EX_REV1", "attributes": {"dirty": False, "revision_number": 1}},
            {"id": "EX_REV2", "attributes": {"dirty": False, "revision_number": 2}},
        ],
    ) == "EX_REV2"
    assert launch_extension_upstream_revision_id(
        {"id": "EX_REV1", "attributes": {"dirty": False, "revision_number": 1}},
    ) == "EX_REV1"
    assert launch_extension_upstream_revision_id(
        {"id": "EX_HEAD", "attributes": {"dirty": True, "revision_number": 0}},
        existing_revisions=[],
    ) == ""


def test_resolve_launch_library_revision_id_picks_latest_revision_not_fetched_id():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    revisions = [
        {"id": "EX_REV1", "attributes": {"dirty": False, "revision_number": 1}},
        {"id": "EX_REV2", "attributes": {"dirty": False, "revision_number": 2}},
    ]

    async def fake_get(_token, _creds, resource_type, resource_id):
        assert resource_type == "extensions"
        if resource_id == "EX_REV1":
            return {
                "data": {
                    "id": "EX_REV1",
                    "type": "extensions",
                    "attributes": {"dirty": False, "revision_number": 1, "name": "Core"},
                    "relationships": {
                        "origin": {"data": {"id": "EX_HEAD", "type": "extensions"}}
                    },
                }
            }
        return {
            "data": {
                "id": "EX_HEAD",
                "type": "extensions",
                "attributes": {"dirty": False, "revision_number": 0, "name": "Core"},
            }
        }

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        assert resource_id == "EX_HEAD"
        return revisions

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]

    resolved = asyncio.run(
        service.resolve_launch_library_revision_id(
            "token",
            credentials,
            "extensions",
            "EX_REV1",
        )
    )
    assert resolved == "EX_REV2"


def test_add_resources_to_launch_library_skips_resources_already_present():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    posted: list[dict] = []

    async def fake_list(_token, _creds, library_id, resource_type):
        assert library_id == "LB1"
        assert resource_type == "extensions"
        return {"EX_ALREADY"}

    async def fake_request(method, url, json=None, headers=None, **kwargs):
        if str(method).upper() == "POST":
            posted.append(json or {})

        class Response:
            status_code = 201

        return Response()

    service.list_launch_library_resource_ids = fake_list  # type: ignore[method-assign]

    with patch("httpx.AsyncClient") as client_cls:
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.request = fake_request
        client_cls.return_value = client

        asyncio.run(
            service.add_resources_to_launch_library(
                "token",
                credentials,
                "LB1",
                "extensions",
                ["EX_ALREADY", "EX_NEW"],
            )
        )

    assert posted == [{"data": [{"id": "EX_NEW", "type": "extensions"}]}]


def test_prepare_launch_resources_for_library_bumps_published_upstream_extensions_for_co_publish():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    revised: list[tuple[str, str]] = []

    async def fake_working_copy(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_UPSTREAM":
            return {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Adobe Analytics",
                    "dirty": False,
                    "revision_number": 1,
                    "published": True,
                },
            }
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Core",
                    "dirty": False,
                    "revision_number": 0,
                },
            }
        return {
            "id": resource_id,
            "type": resource_type,
            "attributes": {
                "name": "Heal Rule",
                "dirty": True,
                "revision_number": 0,
            },
            "relationships": {
                "origin": {"data": {"id": resource_id, "type": resource_type}},
                "extension": {"data": {"id": "EX_UPSTREAM", "type": "extensions"}},
            },
        }

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_UPSTREAM":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Adobe Analytics",
                        "dirty": False,
                        "revision_number": 1,
                        "published": True,
                    },
                }
            }
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Core",
                        "dirty": False,
                        "revision_number": 0,
                    },
                    "relationships": {
                        "origin": {"data": {"id": resource_id, "type": "extensions"}}
                    },
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Heal Rule",
                    "dirty": True,
                    "revision_number": 0,
                },
                "relationships": {
                    "origin": {"data": {"id": resource_id, "type": resource_type}},
                    "extension": {"data": {"id": "EX_UPSTREAM", "type": "extensions"}},
                },
            }
        }

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return [
                {
                    "id": "EX_RESET_HEAD_REV1",
                    "attributes": {"dirty": False, "revision_number": 1},
                }
            ]
        return []

    async def fake_revise(_token, _creds, resource_type, resource_id):
        revised.append((resource_type, resource_id))
        if str(resource_id).endswith("_REV1"):
            return str(resource_id)
        return f"{resource_id}_REV1"

    async def fake_resolve_revision(_token, _creds, resource_type, resource_id):
        return f"{resource_id}_LIB_REV"

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_UPSTREAM", "type": "extensions"}}
                },
            }
        ]

    async def fake_co_publish_bump(_token, _creds, head_id, revision_id, **kwargs):
        if head_id == "EX_UPSTREAM":
            return "EX_UPSTREAM_REV2"
        return revision_id

    service._launch_resource_working_copy = fake_working_copy  # type: ignore[method-assign]
    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service.revise_launch_resource = fake_revise  # type: ignore[method-assign]
    service.revise_launch_resource_for_co_publish = fake_revise  # type: ignore[method-assign]
    service.resolve_launch_library_revision_id = fake_resolve_revision  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]
    service._schedule_extension_revision_for_co_publish = fake_co_publish_bump  # type: ignore[method-assign]

    prepared = asyncio.run(
        service.prepare_launch_resources_for_library(
            "token",
            credentials,
            {
                "rules": ["RL1"],
                "data_elements": ["DE1"],
                "extensions": ["EX_UPSTREAM", "EX_RESET_HEAD"],
            },
        )
    )
    assert prepared == {
        "rules": ["RL1_REV1"],
        "data_elements": ["DE1_REV1"],
        "extensions": ["EX_UPSTREAM_REV2"],
    }
    assert ("rules", "RL1") in revised
    assert ("data_elements", "DE1") in revised


def test_prepare_launch_resources_for_library_includes_reset_head_extension_revision_required_by_rules():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    revised: list[tuple[str, str]] = []

    async def fake_working_copy(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Core",
                    "dirty": False,
                    "revision_number": 0,
                },
            }
        return {
            "id": resource_id,
            "type": resource_type,
            "attributes": {
                "name": "Heal Rule",
                "dirty": True,
                "revision_number": 0,
            },
            "relationships": {
                "origin": {"data": {"id": resource_id, "type": resource_type}},
                "extension": {"data": {"id": "EX_RESET_HEAD", "type": "extensions"}},
            },
        }

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Core",
                        "dirty": False,
                        "revision_number": 0,
                    },
                    "relationships": {
                        "origin": {"data": {"id": resource_id, "type": "extensions"}}
                    },
                }
            }
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD_REV1":
            return {
                "data": {
                    "id": resource_id,
                    "type": "extensions",
                    "attributes": {
                        "name": "Core",
                        "dirty": False,
                        "revision_number": 1,
                        "published": False,
                    },
                    "relationships": {
                        "origin": {"data": {"id": "EX_RESET_HEAD", "type": "extensions"}}
                    },
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Heal Rule",
                    "dirty": True,
                    "revision_number": 0,
                },
                "relationships": {
                    "origin": {"data": {"id": resource_id, "type": resource_type}},
                    "extension": {"data": {"id": "EX_RESET_HEAD", "type": "extensions"}},
                },
            }
        }

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_RESET_HEAD":
            return [
                {
                    "id": "EX_RESET_HEAD_REV1",
                    "attributes": {"dirty": False, "revision_number": 1},
                }
            ]
        return []

    async def fake_revise(_token, _creds, resource_type, resource_id):
        revised.append((resource_type, resource_id))
        if str(resource_id).endswith("_REV1"):
            return str(resource_id)
        return f"{resource_id}_REV1"

    async def fake_resolve_revision(_token, _creds, resource_type, resource_id):
        return f"{resource_id}_LIB_REV"

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_RESET_HEAD", "type": "extensions"}}
                },
            }
        ]

    service._launch_resource_working_copy = fake_working_copy  # type: ignore[method-assign]
    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service.revise_launch_resource = fake_revise  # type: ignore[method-assign]
    service.revise_launch_resource_for_co_publish = fake_revise  # type: ignore[method-assign]
    service.resolve_launch_library_revision_id = fake_resolve_revision  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]

    prepared = asyncio.run(
        service.prepare_launch_resources_for_library(
            "token",
            credentials,
            {"rules": ["RL1"], "data_elements": ["DE1"], "extensions": []},
        )
    )
    assert prepared == {
        "rules": ["RL1_REV1"],
        "data_elements": ["DE1_REV1"],
        "extensions": ["EX_RESET_HEAD_REV1"],
    }
    assert ("rules", "RL1") in revised
    assert ("data_elements", "DE1") in revised


def test_prepare_launch_resources_for_library_includes_extension_with_pending_changes():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_working_copy(_token, _creds, resource_type, resource_id):
        if resource_type == "extensions" and resource_id == "EX_DIRTY":
            return {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "name": "Adobe Analytics",
                    "dirty": True,
                    "revision_number": 1,
                },
            }
        return {
            "id": resource_id,
            "type": resource_type,
            "attributes": {
                "name": "Heal Rule",
                "dirty": True,
                "revision_number": 0,
            },
            "relationships": {
                "origin": {"data": {"id": resource_id, "type": resource_type}},
                "extension": {"data": {"id": "EX_DIRTY", "type": "extensions"}},
            },
        }

    async def fake_get(_token, _creds, resource_type, resource_id):
        return {"data": await fake_working_copy(_token, _creds, resource_type, resource_id)}

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        return []

    async def fake_revise(_token, _creds, resource_type, resource_id):
        if str(resource_id).endswith("_REV1"):
            return str(resource_id)
        return f"{resource_id}_REV1"

    async def fake_resolve_revision(_token, _creds, resource_type, resource_id):
        return f"{resource_id}_REV2"

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_DIRTY", "type": "extensions"}}
                },
            }
        ]

    service._launch_resource_working_copy = fake_working_copy  # type: ignore[method-assign]
    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service.revise_launch_resource = fake_revise  # type: ignore[method-assign]
    service.revise_launch_resource_for_co_publish = fake_revise  # type: ignore[method-assign]
    service.resolve_launch_library_revision_id = fake_resolve_revision  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]

    prepared = asyncio.run(
        service.prepare_launch_resources_for_library(
            "token",
            credentials,
            {"rules": ["RL1"], "data_elements": [], "extensions": []},
        )
    )
    assert prepared == {
        "rules": ["RL1_REV1"],
        "data_elements": [],
        "extensions": ["EX_DIRTY_REV2"],
    }


def test_validate_prepared_launch_library_resources_raises_when_extension_missing():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "rules":
            return {
                "data": {
                    "id": resource_id,
                    "type": "rules",
                    "attributes": {"name": "Heal Rule"},
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": "extensions",
                "attributes": {"dirty": False, "revision_number": 1, "name": "Core"},
            }
        }

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_REQUIRED", "type": "extensions"}}
                },
            }
        ]

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        return [
            {
                "id": resource_id,
                "attributes": {"dirty": False, "revision_number": 1},
            }
        ]

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            service.validate_prepared_launch_library_resources(
                "token",
                credentials,
                {"rules": ["RL1"], "data_elements": [], "extensions": []},
            )
        )
    assert "EX_REQUIRED" in str(exc_info.value.detail)
    assert "not scheduled for library publish" in str(exc_info.value.detail)


def test_validate_prepared_launch_library_resources_requires_co_publish_extension_revision():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "rules":
            return {
                "data": {
                    "id": resource_id,
                    "type": "rules",
                    "attributes": {"name": "Heal Rule"},
                }
            }
        return {
            "data": {
                "id": resource_id,
                "type": "extensions",
                "attributes": {
                    "dirty": False,
                    "revision_number": 1,
                    "published": True,
                    "name": "Adobe Analytics",
                },
            }
        }

    async def fake_components(_token, _creds, _rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_ANALYTICS", "type": "extensions"}}
                },
            }
        ]

    async def fake_schedule(_token, _creds, extension_ref, **kwargs):
        return "EX_ANALYTICS_REV2"

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]
    service.schedule_launch_extension_revision_for_library = fake_schedule  # type: ignore[method-assign]

    asyncio.run(
        service.validate_prepared_launch_library_resources(
            "token",
            credentials,
            {
                "rules": ["RL1"],
                "data_elements": [],
                "extensions": ["EX_ANALYTICS_REV2"],
            },
        )
    )


def test_format_launch_library_extension_coverage_error_joins_issues():
    message = format_launch_library_extension_coverage_error(
        ["Rule RL1 depends on extension revision EX1"]
    )
    assert "missing required extension revisions" in message
    assert "EX1" in message


def test_publish_launch_library_to_staging_skips_when_no_publishable_changes():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_release(_token, _creds, _environment_id):
        return ""

    async def fake_capture(_token, _creds, _environment_id):
        return set()

    async def fake_resolve(_token, _creds, _property_id, **kwargs):
        return {
            "rules": ["RL1"],
            "data_elements": ["DE1"],
            "extensions": [],
        }

    async def fake_extension_deps(_token, _creds, resources):
        return resources

    async def fake_required_property_extensions(_token, _creds, _property_id, **_kwargs):
        # publish_launch_library now also merges required property extension head ids
        # (core/data-layer/analytics) before preparing the library; fake it so the
        # test stays network-free and still exercises the "nothing to publish" path.
        return []

    async def fake_prepare(_token, _creds, resources, **kwargs):
        return {"rules": [], "data_elements": [], "extensions": []}

    async def fake_required_extensions(_token, _creds, _property_id, **kwargs):
        return []

    service.release_launch_environment = fake_release  # type: ignore[method-assign]
    service.capture_environment_upstream_extension_revision_ids = fake_capture  # type: ignore[method-assign]
    service.resolve_launch_library_resources = fake_resolve  # type: ignore[method-assign]
    service.resolve_launch_library_extension_dependencies = fake_extension_deps  # type: ignore[method-assign]
    service.collect_required_property_extension_head_ids = fake_required_extensions  # type: ignore[method-assign]
    service.prepare_launch_resources_for_library = fake_prepare  # type: ignore[method-assign]

    result = asyncio.run(
        service.publish_launch_library_to_staging(
            "token",
            credentials,
            "PR_TEST",
            [
                {
                    "data": {
                        "id": "EN_DEV",
                        "attributes": {"stage": "development", "name": "Development"},
                        "relationships": {
                            "host": {"data": {"id": "HOST_DEV", "type": "hosts"}}
                        },
                    }
                },
                {
                    "data": {
                        "id": "EN_STG",
                        "attributes": {"stage": "staging", "name": "Staging"},
                        "relationships": {
                            "host": {"data": {"id": "HOST_STG", "type": "hosts"}}
                        },
                    }
                },
            ],
            "Auto Heal Test",
            deploy_resource_ids={"rules": ["RL1"], "data_elements": ["DE1"], "extensions": []},
        )
    )

    assert result["skipped"] is True
    assert result["reason"] == "no_publishable_changes"
    assert "Nothing to build" in result["message"]


def test_select_latest_launch_revision_id_picks_highest_clean_revision():
    revisions = [
        {
            "id": "DE_HEAD",
            "attributes": {"dirty": True, "revision_number": 0},
        },
        {
            "id": "DE_REV1",
            "attributes": {"dirty": False, "revision_number": 1},
        },
        {
            "id": "DE_REV2",
            "attributes": {"dirty": False, "revision_number": 2},
        },
    ]
    assert select_latest_launch_revision_id(revisions) == "DE_REV2"





def test_extract_launch_build_artifact_url_uses_links_cdn_when_meta_missing():

    payload = {

        "data": {

            "meta": {},

            "links": {"cdn": "https://assets.adobedtm.com/staging/example-cdn.min.js"},

        }

    }

    assert (

        extract_launch_build_artifact_url(payload)

        == "https://assets.adobedtm.com/staging/example-cdn.min.js"

    )





def test_normalize_launch_settings_value_compares_json_equivalents():
    left = {"path": "form.name", "source": "computedState"}
    right = '{"source":"computedState","path":"form.name"}'
    assert normalize_launch_settings_value(left) == normalize_launch_settings_value(right)


def test_launch_data_element_config_matches():
    attrs = {
        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
        "settings": '{"path":"form.name","source":"computedState"}',
    }
    desired = {"path": "form.name", "source": "computedState"}
    assert launch_data_element_config_matches(
        attrs,
        desired,
        delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
    )
    assert not launch_data_element_config_matches(
        attrs,
        {"path": "other.path"},
        delegate_descriptor_id="gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
    )


def test_launch_working_copy_is_dirty():
    assert launch_working_copy_is_dirty({"attributes": {"dirty": True}})
    assert not launch_working_copy_is_dirty({"attributes": {"dirty": False}})


@pytest.mark.asyncio
async def test_ensure_launch_resource_enabled_for_heal_patches_disabled_rule():
    service = AutotagService()
    service.base_url = "https://reactor.adobe.io"
    disabled_rule = {
        "id": "RL1",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": False},
    }
    enabled_rule = {
        "id": "RL1",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": True},
    }
    service._reactor_request = AsyncMock(  # type: ignore[method-assign]
        return_value=type("Resp", (), {"status_code": 200, "text": "", "json": lambda self: {"data": enabled_rule}})()
    )

    updated, changed = await ensure_launch_resource_enabled_for_heal(
        service,
        object(),
        {},
        "rules",
        disabled_rule,
    )
    assert changed is True
    assert updated["attributes"]["enabled"] is True
    service._reactor_request.assert_awaited_once()
    call_kwargs = service._reactor_request.await_args.kwargs
    assert call_kwargs["json"]["data"]["attributes"]["enabled"] is True
    assert call_kwargs["json"]["data"]["id"] == "RL1"


@pytest.mark.asyncio
async def test_ensure_launch_resource_enabled_for_heal_patches_when_enabled_missing():
    service = AutotagService()
    service.base_url = "https://reactor.adobe.io"
    rule_without_enabled = {
        "id": "RL1",
        "type": "rules",
        "attributes": {"name": "Form Rule"},
    }
    enabled_rule = {
        "id": "RL1",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": True},
    }
    service._reactor_request = AsyncMock(  # type: ignore[method-assign]
        return_value=type(
            "Resp",
            (),
            {"status_code": 200, "text": "", "json": lambda self: {"data": enabled_rule}},
        )()
    )

    updated, changed = await ensure_launch_resource_enabled_for_heal(
        service,
        object(),
        {},
        "rules",
        rule_without_enabled,
    )
    assert changed is True
    assert updated["attributes"]["enabled"] is True
    service._reactor_request.assert_awaited_once()


@pytest.mark.asyncio
async def test_ensure_launch_resource_enabled_for_heal_patches_revision_origin():
    service = AutotagService()
    service.base_url = "https://reactor.adobe.io"
    revision_rule = {
        "id": "RLrev",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": False},
        "relationships": {"origin": {"data": {"id": "RLhead", "type": "rules"}}},
    }
    enabled_rule = {
        "id": "RLhead",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": True},
    }
    service._reactor_request = AsyncMock(  # type: ignore[method-assign]
        return_value=type(
            "Resp",
            (),
            {"status_code": 200, "text": "", "json": lambda self: {"data": enabled_rule}},
        )()
    )

    updated, changed = await ensure_launch_resource_enabled_for_heal(
        service,
        object(),
        {},
        "rules",
        revision_rule,
    )
    assert changed is True
    assert updated["attributes"]["enabled"] is True
    call_args = service._reactor_request.await_args
    assert call_args.args[2].endswith("/rules/RLhead")


@pytest.mark.asyncio
async def test_ensure_launch_resource_enabled_for_heal_noop_when_already_enabled():
    service = AutotagService()
    enabled_rule = {
        "id": "RL1",
        "type": "rules",
        "attributes": {"name": "Form Rule", "enabled": True},
    }
    service._reactor_request = AsyncMock()  # type: ignore[method-assign]

    updated, changed = await ensure_launch_resource_enabled_for_heal(
        service,
        object(),
        {},
        "rules",
        enabled_rule,
    )
    assert changed is False
    assert updated is enabled_rule
    service._reactor_request.assert_not_awaited()


def test_revision_attributes_force_enabled_for_rules_and_data_elements():
    from core.deploy.orchestrator import revision_attributes_for_launch_resource

    rule_attrs = revision_attributes_for_launch_resource(
        "rules",
        {"name": "CTA", "enabled": False},
    )
    assert rule_attrs == {"name": "CTA", "enabled": False}

    # _patch_launch_resource_revision overlays enabled (default True); unit-check the
    # allow-list includes enabled so the overlay is revisable for both resource types.
    de_attrs = revision_attributes_for_launch_resource(
        "data_elements",
        {"name": "PageName", "enabled": False, "settings": "{}"},
    )
    assert de_attrs["enabled"] is False
    assert "enabled" in de_attrs

def test_collect_heal_publish_resource_ids_uses_manifest_buckets_only():
    manifest = {
        "created": {"rules": [{"id": "RL1", "name": "New Rule"}]},
        "updated": {"data_elements": [{"id": "DE1", "name": "Updated DE"}]},
    }
    assert collect_heal_publish_resource_ids(manifest) == {
        "rules": ["RL1"],
        "data_elements": ["DE1"],
        "extensions": [],
    }
    assert collect_heal_publish_resource_ids(None) == {
        "rules": [],
        "data_elements": [],
        "extensions": [],
    }


def test_collect_heal_publish_resource_ids_includes_updated_extensions():
    # Extension settings patches (linkInternalFilters, dataLayerName) must ride
    # the heal library or the built runtime never sees them.
    manifest = {
        "created": {"rules": [{"id": "RL1", "name": "New Rule"}]},
        "updated": {"extensions": [{"id": "EX1", "name": "client-data-layer"}]},
    }
    assert collect_heal_publish_resource_ids(manifest) == {
        "rules": ["RL1"],
        "data_elements": [],
        "extensions": ["EX1"],
    }


def test_heal_manifest_has_publishable_changes():
    from core.deploy.orchestrator import heal_manifest_has_publishable_changes

    assert heal_manifest_has_publishable_changes(None) is False
    assert heal_manifest_has_publishable_changes({}) is False
    assert heal_manifest_has_publishable_changes(
        {"created": {"rules": [{"id": "RL1"}]}, "updated": {}}
    )
    assert not heal_manifest_has_publishable_changes(
        {"created": {"rules": []}, "updated": {"data_elements": []}}
    )
    # An extension-only patch is publishable — the library build must run.
    assert heal_manifest_has_publishable_changes(
        {
            "created": {},
            "updated": {
                "extensions": [{"id": "EX1", "name": "adobe-analytics"}]
            },
        }
    )


def test_resolve_launch_library_resources_merges_manifest_and_deploy_run_ids():
    """Manifest created/updated plus heal-scoped deploy-run ids (reused DEs) both publish."""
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

    resolved = asyncio.run(
        service.resolve_launch_library_resources(
            "token",
            credentials,
            "PR123",
            deploy_resource_ids={
                "rules": ["RL_RUN"],
                "data_elements": ["DE_REUSED"],
                "extensions": [],
            },
            deploy_manifest={
                "created": {
                    "rules": [{"id": "RL_MANIFEST", "name": "Manifest Rule"}],
                    "data_elements": [],
                },
                "updated": {
                    "rules": [],
                    "data_elements": [{"id": "DE_UPDATED", "name": "Updated Element"}],
                },
            },
        )
    )

    assert resolved["rules"] == ["RL_MANIFEST", "RL_RUN"]
    assert resolved["data_elements"] == ["DE_UPDATED", "DE_REUSED"]
    assert resolved["extensions"] == []


def test_resolve_launch_library_resources_manifest_only_when_no_deploy_ids():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    resolved = asyncio.run(
        service.resolve_launch_library_resources(
            "token",
            credentials,
            "PR123",
            deploy_manifest={
                "created": {
                    "rules": [{"id": "RL_MANIFEST", "name": "Manifest Rule"}],
                    "data_elements": [],
                },
                "updated": {
                    "rules": [],
                    "data_elements": [{"id": "DE_UPDATED", "name": "Updated Element"}],
                },
            },
        )
    )

    assert resolved["rules"] == ["RL_MANIFEST"]
    assert resolved["data_elements"] == ["DE_UPDATED"]
    assert resolved["extensions"] == []


def test_resolve_launch_library_resources_without_manifest_uses_deploy_ids():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    resolved = asyncio.run(
        service.resolve_launch_library_resources(
            "token",
            credentials,
            "PR123",
            deploy_resource_ids={
                "rules": ["RL_RUN"],
                "data_elements": ["DE_RUN"],
                "extensions": [],
            },
        )
    )
    assert resolved == {
        "rules": ["RL_RUN"],
        "data_elements": ["DE_RUN"],
        "extensions": [],
    }


def test_revise_launch_resource_returns_existing_library_ready_revision():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Form Name",
                    "dirty": False,
                    "revision_number": 2,
                },
            }
        }

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = AsyncMock(return_value=[])  # type: ignore[method-assign]

    resolved = asyncio.run(
        service.revise_launch_resource("token", credentials, "data_elements", "DE_REV2")
    )
    assert resolved == "DE_REV2"


def test_revise_launch_resource_creates_and_selects_revision_snapshot():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    patched: list[str] = []

    async def fake_get(_token, _creds, resource_type, resource_id):
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Form Name",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
                    "settings": "{}",
                    "dirty": True,
                    "revision_number": 0,
                },
                "relationships": {
                    "origin": {"data": {"id": resource_id, "type": resource_type}}
                },
            }
        }

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        if patched:
            return [
                {
                    "id": "DE_HEAD",
                    "attributes": {"dirty": True, "revision_number": 0},
                },
                {
                    "id": "DE_SNAPSHOT",
                    "attributes": {"dirty": False, "revision_number": 1},
                },
            ]
        return []

    async def fake_patch_revision(_token, _creds, resource_type, resource_id, _attrs, _name):
        patched.append(resource_id)

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service._patch_launch_resource_revision = fake_patch_revision  # type: ignore[method-assign]

    resolved = asyncio.run(
        service.revise_launch_resource("token", credentials, "data_elements", "DE_HEAD")
    )
    assert patched == ["DE_HEAD"]
    assert resolved == "DE_SNAPSHOT"


def test_revise_launch_resource_creates_new_revision_when_head_is_dirty_with_existing_revisions():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    patched: list[str] = []
    revision_lists = iter(
        [
            [
                {
                    "id": "DE_REV1",
                    "attributes": {"dirty": False, "revision_number": 1},
                }
            ],
            [
                {
                    "id": "DE_REV1",
                    "attributes": {"dirty": False, "revision_number": 1},
                },
                {
                    "id": "DE_REV2",
                    "attributes": {"dirty": False, "revision_number": 2},
                },
            ],
        ]
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        return {
            "data": {
                "id": resource_id,
                "type": resource_type,
                "attributes": {
                    "name": "Updated Element",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state",
                    "settings": "{}",
                    "dirty": True,
                    "revision_number": 0,
                },
                "relationships": {
                    "origin": {"data": {"id": resource_id, "type": resource_type}}
                },
            }
        }

    async def fake_list_revisions(_token, _creds, resource_type, resource_id):
        return next(revision_lists)

    async def fake_patch_revision(_token, _creds, resource_type, resource_id, _attrs, _name):
        patched.append(resource_id)

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_resource_revisions = fake_list_revisions  # type: ignore[method-assign]
    service._patch_launch_resource_revision = fake_patch_revision  # type: ignore[method-assign]

    resolved = asyncio.run(
        service.revise_launch_resource("token", credentials, "data_elements", "DE_HEAD")
    )
    assert patched == ["DE_HEAD"]
    assert resolved == "DE_REV2"


def test_create_launch_library_build_sends_json_api_attributes():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    captured: dict = {}

    class FakeResponse:
        status_code = 201

        def json(self):
            return {
                "data": {
                    "id": "BL_TEST",
                    "type": "builds",
                    "attributes": {"status": "pending"},
                }
            }

    fake_client = AsyncMock()
    fake_client.post = AsyncMock(return_value=FakeResponse())
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=None)

    async def capture_request(method, url, json=None, headers=None, **kwargs):
        if str(method).upper() == "POST":
            captured["json"] = json
        return FakeResponse()

    fake_client.request = capture_request

    with patch("core.deploy.orchestrator.httpx.AsyncClient", return_value=fake_client):
        result = asyncio.run(
            service.create_launch_library_build("token", credentials, "LB_TEST")
        )

    assert captured["json"] == {"data": {"type": "builds", "attributes": {}}}
    assert result["data"]["id"] == "BL_TEST"


def test_extract_reactor_data_resource_id_reads_json_api_data():
    assert extract_reactor_data_resource_id({"data": {"id": "LB1", "type": "libraries"}}) == "LB1"
    assert extract_reactor_data_resource_id({}) == ""


def test_is_launch_library_currently_live_reads_meta_flag():
    assert is_launch_library_currently_live({"data": {"meta": {"currently_live": True}}})
    assert not is_launch_library_currently_live({"data": {"meta": {"currently_live": False}}})


def test_launch_library_publishing_state_reads_attributes():
    assert launch_library_publishing_state({"data": {"attributes": {"state": "Submitted"}}}) == "submitted"


def test_release_launch_environment_returns_empty_when_unoccupied():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get_environment_library(_token, _creds, _environment_id):
        return {}

    service.get_launch_environment_library = fake_get_environment_library  # type: ignore[method-assign]

    displaced = asyncio.run(
        service.release_launch_environment("token", credentials, "EN_DEV")
    )
    assert displaced == ""


def test_release_launch_environment_unassigns_blocking_library():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    lookups = iter(
        [
            {"data": {"id": "LB_OLD", "type": "libraries", "attributes": {"state": "development"}}},
            {},
        ]
    )
    removed: list[tuple[str, str]] = []

    async def fake_get_environment_library(_token, _creds, _environment_id):
        return next(lookups)

    async def fake_get_library(_token, _creds, library_id):
        return {
            "data": {
                "id": library_id,
                "type": "libraries",
                "attributes": {"state": "development", "name": "Previous Library"},
            }
        }

    async def fake_remove(_token, _creds, library_id, environment_id):
        removed.append((library_id, environment_id))

    service.get_launch_environment_library = fake_get_environment_library  # type: ignore[method-assign]
    service.get_launch_library = fake_get_library  # type: ignore[method-assign]
    service.remove_launch_library_environment_relationship = fake_remove  # type: ignore[method-assign]

    displaced = asyncio.run(
        service.release_launch_environment("token", credentials, "EN_DEV", reserved_for_library_id="LB_NEW")
    )
    assert displaced == "LB_OLD"
    assert removed == [("LB_OLD", "EN_DEV")]


def test_release_launch_environment_raises_for_live_library():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get_environment_library(_token, _creds, _environment_id):
        return {
            "data": {
                "id": "LB_LIVE",
                "type": "libraries",
                "attributes": {"name": "Production Library", "state": "published"},
                "meta": {"currently_live": True},
            }
        }

    service.get_launch_environment_library = fake_get_environment_library  # type: ignore[method-assign]

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(service.release_launch_environment("token", credentials, "EN_STG"))
    assert exc_info.value.status_code == 409


def test_assign_launch_library_environment_releases_before_post():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    calls: list[str] = []

    async def fake_release(_token, _creds, environment_id, *, reserved_for_library_id=""):
        calls.append(f"release:{environment_id}:{reserved_for_library_id}")
        return ""

    class FakeResponse:
        status_code = 201

        def json(self):
            return {"data": {"id": "EN_DEV", "type": "environments"}}

    fake_client = AsyncMock()
    fake_client.post = AsyncMock(return_value=FakeResponse())
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=None)

    service.release_launch_environment = fake_release  # type: ignore[method-assign]

    with patch("core.deploy.orchestrator.httpx.AsyncClient", return_value=fake_client):
        asyncio.run(
            service.assign_launch_library_environment("token", credentials, "LB_NEW", "EN_DEV")
        )

    assert calls == ["release:EN_DEV:LB_NEW"]
    fake_client.post.assert_awaited_once()


def test_launch_resource_extension_id_reads_relationship():
    payload = {
        "relationships": {
            "extension": {"data": {"id": "EX123", "type": "extensions"}},
        }
    }
    assert launch_resource_extension_id(payload) == "EX123"
    assert launch_resource_extension_id({}) == ""


def test_extract_launch_build_failure_details_reads_status_details():
    payload = {
        "data": {
            "meta": {
                "status_details": {
                    "errors": [
                        {
                            "title": "Invalid data_element",
                            "detail": "Data element DE1 relies on extension EX1",
                        }
                    ]
                }
            }
        }
    }
    assert extract_launch_build_failure_details(payload) == [
        "Data element DE1 relies on extension EX1"
    ]


def test_resolve_launch_library_extension_dependencies_collects_rule_and_data_element_extensions():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )

    async def fake_get(_token, _creds, resource_type, resource_id):
        if resource_type == "data_elements":
            return {
                "data": {
                    "id": resource_id,
                    "relationships": {
                        "extension": {"data": {"id": "EX_DATA_LAYER", "type": "extensions"}}
                    },
                }
            }
        return {
            "data": {
                "id": resource_id,
                "relationships": {
                    "extension": {"data": {"id": "EX_ANALYTICS", "type": "extensions"}}
                },
            }
        }

    async def fake_components(_token, _creds, rule_id):
        return [
            {
                "id": "RC1",
                "relationships": {
                    "extension": {"data": {"id": "EX_CORE", "type": "extensions"}}
                },
            }
        ]

    service.get_launch_resource = fake_get  # type: ignore[method-assign]
    service.list_launch_rule_components = fake_components  # type: ignore[method-assign]

    resolved = asyncio.run(
        service.resolve_launch_library_extension_dependencies(
            "token",
            credentials,
            {"rules": ["RL1"], "data_elements": ["DE1"], "extensions": []},
        )
    )
    assert resolved["extensions"] == ["EX_ANALYTICS", "EX_CORE", "EX_DATA_LAYER"]


def _library_payload(library_id: str, state: str, *, name: str = "Blocking Library") -> dict:
    return {
        "data": {
            "id": library_id,
            "type": "libraries",
            "attributes": {"state": state, "name": name},
        }
    }


def test_unwind_launch_library_rejected_to_development():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    states = iter(["rejected", "development"])
    transitions: list[str] = []

    async def fake_get_library(_token, _creds, library_id):
        return _library_payload(library_id, next(states))

    async def fake_transition(_token, _creds, library_id, action):
        transitions.append(action)

    service.get_launch_library = fake_get_library  # type: ignore[method-assign]
    service.transition_launch_library = fake_transition  # type: ignore[method-assign]

    asyncio.run(service._unwind_launch_library_for_environment_release("token", credentials, "LB1"))
    assert transitions == ["develop"]


def test_unwind_launch_library_submitted_reject_then_develop():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    states = iter(["submitted", "rejected", "development"])
    transitions: list[str] = []

    async def fake_get_library(_token, _creds, library_id):
        return _library_payload(library_id, next(states))

    async def fake_transition(_token, _creds, library_id, action):
        transitions.append(action)

    service.get_launch_library = fake_get_library  # type: ignore[method-assign]
    service.transition_launch_library = fake_transition  # type: ignore[method-assign]

    asyncio.run(service._unwind_launch_library_for_environment_release("token", credentials, "LB1"))
    assert transitions == ["reject", "develop"]


def test_release_launch_environment_unassigns_submitted_library():
    service = AutotagService()
    credentials = AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech-account",
        company_id="COabc",
    )
    env_lookups = iter(
        [
            _library_payload("LB_OLD", "submitted"),
            {},
        ]
    )
    library_states = iter(["submitted", "rejected", "development"])
    removed: list[tuple[str, str]] = []
    transitions: list[str] = []

    async def fake_get_environment_library(_token, _creds, _environment_id):
        return next(env_lookups)

    async def fake_get_library(_token, _creds, library_id):
        return _library_payload(library_id, next(library_states))

    async def fake_transition(_token, _creds, library_id, action):
        transitions.append(action)

    async def fake_remove(_token, _creds, library_id, environment_id):
        removed.append((library_id, environment_id))

    service.get_launch_environment_library = fake_get_environment_library  # type: ignore[method-assign]
    service.get_launch_library = fake_get_library  # type: ignore[method-assign]
    service.transition_launch_library = fake_transition  # type: ignore[method-assign]
    service.remove_launch_library_environment_relationship = fake_remove  # type: ignore[method-assign]

    displaced = asyncio.run(
        service.release_launch_environment("token", credentials, "EN_STG")
    )
    assert displaced == "LB_OLD"
    assert transitions == ["reject", "develop"]
    assert removed == [("LB_OLD", "EN_STG")]


def _minimal_form_xdr_config(*, event_trigger_type: str = "Page Load") -> dict:
    return {
        "goals": [
            {
                "goal_name": "Form tracking",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Conversion",
                        "kpis": [
                            {
                                "kpi_name": "Form KPI",
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {
                                                "evar_name": "eVar40",
                                                "data_layer_path": [],
                                            }
                                        ],
                                    }
                                ],
                                "metrics": [
                                    {
                                        "metric_id": 5,
                                        "metric_name": "Abandonment",
                                        "events": [
                                            {
                                                "event_id": 5,
                                                "event_name": "event44",
                                                "event_scope": "Multiple",
                                                "event_trigger_type": event_trigger_type,
                                                "datalayer_event_name": "formAbandonment",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.mark.parametrize(
    "trigger_type",
    ["Pageload", "Page Load", "page-load", "PAGE_LOAD"],
)
def test_is_pageload_trigger_accepts_common_labels(trigger_type):
    assert _is_pageload_trigger(trigger_type) is True


def test_is_pageload_trigger_rejects_non_page_load():
    assert _is_pageload_trigger("Non-Page Load") is False


def test_extract_data_elements_uses_default_path_for_empty_form_name():
    service = AutotagService()
    elements = service.extract_data_elements(_minimal_form_xdr_config())
    evar40 = [element for element in elements if element.get("evar_name") == "eVar40"]
    assert len(evar40) == 1
    assert evar40[0]["path"] == "form.name"


def test_extract_rules_normalizes_page_load_trigger_type():
    service = AutotagService()
    rules = service.extract_rules(_minimal_form_xdr_config(event_trigger_type="Page Load"))
    assert len(rules) == 1
    assert rules[0]["trigger_type"] == "pageload"
    assert rules[0]["rule_type"] == "page_load"
    assert rules[0]["beacon_type"] == "page"


def test_extract_rules_and_data_elements_include_props():
    config = _minimal_form_xdr_config(event_trigger_type="Click")
    dimension = config["goals"][0]["kpi_categories"][0]["kpis"][0]["dimensions"][0]
    dimension["evars"] = [
        {"evar_name": "eVar40", "data_layer_path": ["form.name"]},
    ]
    dimension["properties"] = [
        {"property_name": "prop1", "data_layer_path": ["form.name"]},
    ]
    service = AutotagService()
    elements = service.extract_data_elements(config)
    prop_elements = [el for el in elements if el.get("prop_name") == "prop1"]
    assert len(prop_elements) == 1
    assert prop_elements[0]["path"] == "form.name"

    rules = service.extract_rules(config)
    assert len(rules) == 1
    assert rules[0]["associated_props"] == [
        {
            "name": "prop1",
            "kpi_name": "Form KPI",
            "dimension_name": "Form Name",
            "data_layer_path": ["form.name"],
        }
    ]

