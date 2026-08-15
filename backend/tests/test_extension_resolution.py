"""Extension canonical ID resolution for Adobe Launch autotag."""

import asyncio
import json
from unittest.mock import AsyncMock, patch

from core.deploy.orchestrator import (
    AutotagService,
    AdobeCredentials,
    build_extension_ids_from_property,
    canonical_extension_key_from_attributes,
    client_data_layer_settings_need_data_layer_name,
    merge_launch_extension,
    missing_required_launch_extension_keys,
    resolve_observed_data_layer_name,
)


def _credentials() -> AdobeCredentials:
    return AdobeCredentials(
        client_secret="secret",
        api_key="api-key",
        ims_org="org@AdobeOrg",
        technical_account_id="tech@AdobeID",
        ims="ims-na1.adobelogin.com",
        scopes="",
    )


def _config_data_with_namespaces(*namespaces: str) -> dict:
    metrics = [
        {
            "metric_name": f"Metric {index}",
            "metadata": {"contract_provenance": {"data_layer_namespace": namespace}},
        }
        for index, namespace in enumerate(namespaces)
    ]
    return {
        "goals": [
            {
                "kpi_categories": [
                    {"kpis": [{"metrics": metrics}]}
                ]
            }
        ]
    }


def test_client_data_layer_by_display_name_extension_suffix():
    attrs = {"name": "Adobe Client Data Layer Extension"}
    assert canonical_extension_key_from_attributes(attrs) == "client-data-layer"


def test_client_data_layer_by_gcoe_delegate_descriptor():
    attrs = {
        "name": "Custom Label",
        "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
    }
    assert canonical_extension_key_from_attributes(attrs) == "client-data-layer"


def test_merge_launch_extension_sets_canonical_key():
    extension_ids = {}
    merge_launch_extension(
        extension_ids,
        {
            "id": "EX123",
            "attributes": {
                "name": "Adobe Client Data Layer Extension",
                "delegate_descriptor_id": "adobe-client-data-layer::extensionConfiguration::config",
            },
        },
    )
    assert extension_ids["client-data-layer"] == "EX123"
    assert extension_ids["Adobe Client Data Layer Extension"] == "EX123"


def test_missing_required_launch_extension_keys_detects_gaps():
    extension_ids = {"core": "EX_CORE", "common-analytics-plugins": "EX_PLUGINS"}
    assert missing_required_launch_extension_keys(extension_ids) == [
        "adobe-analytics",
        "client-data-layer",
    ]


def test_missing_required_launch_extension_keys_skips_analytics_for_websdk():
    extension_ids = {"core": "EX_CORE"}
    assert missing_required_launch_extension_keys(
        extension_ids,
        skip_adobe_analytics=True,
    ) == ["client-data-layer", "common-analytics-plugins"]


def test_ensure_required_launch_extensions_installs_only_missing():
    async def _run() -> None:
        service = AutotagService()
        credentials = AdobeCredentials(
            client_secret="secret",
            api_key="api-key",
            ims_org="org@AdobeOrg",
            technical_account_id="tech@AdobeID",
            ims="ims-na1.adobelogin.com",
            scopes="",
        )
        existing = [
            {
                "id": "EX_CORE",
                "attributes": {
                    "name": "core",
                    "delegate_descriptor_id": "core::extensionConfiguration::config",
                },
            },
            {
                "id": "EX_PLUGINS",
                "attributes": {
                    "name": "Common Analytics Plugins",
                    "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config",
                },
            },
        ]
        created_response = {
            "data": {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                },
            }
        }
        after_install = existing + [created_response["data"]]

        with patch.object(service, "list_property_extensions", new_callable=AsyncMock) as list_ext, patch.object(
            service, "get_core_extension", new_callable=AsyncMock
        ) as get_core, patch.object(service, "_create_launch_extension", new_callable=AsyncMock) as create_ext:
            list_ext.side_effect = [existing, after_install]
            get_core.return_value = existing[0]
            create_ext.return_value = created_response

            extension_ids, created = await service.ensure_required_launch_extensions(
                "token",
                credentials,
                "PR123",
                skip_adobe_analytics=True,
            )

        create_ext.assert_called_once()
        assert create_ext.call_args[0][3]["canonical"] == "client-data-layer"
        assert extension_ids["client-data-layer"] == "EX_DATALAYER"
        assert extension_ids["core"] == "EX_CORE"
        assert len(created) == 1

    asyncio.run(_run())


def test_build_extension_ids_from_property_maps_canonical_keys():
    extension_ids = build_extension_ids_from_property(
        [
            {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                },
            }
        ]
    )
    assert extension_ids["client-data-layer"] == "EX_DATALAYER"


def test_resolve_observed_data_layer_name_single_namespace():
    config_data = _config_data_with_namespaces("dataLayer", "dataLayer")
    assert resolve_observed_data_layer_name(config_data) == "dataLayer"


def test_resolve_observed_data_layer_name_conflicting_namespaces_returns_none():
    config_data = _config_data_with_namespaces("dataLayer", "adobeDataLayer")
    assert resolve_observed_data_layer_name(config_data) is None


def test_resolve_observed_data_layer_name_missing_provenance_returns_none():
    assert resolve_observed_data_layer_name({"goals": []}) is None
    assert resolve_observed_data_layer_name(None) is None


def test_client_data_layer_settings_need_data_layer_name():
    assert client_data_layer_settings_need_data_layer_name(
        {"dataLayerName": "adobeDataLayer"}, "dataLayer"
    )
    assert client_data_layer_settings_need_data_layer_name({}, "dataLayer")
    assert not client_data_layer_settings_need_data_layer_name(
        {"dataLayerName": "dataLayer"}, "dataLayer"
    )
    assert not client_data_layer_settings_need_data_layer_name(
        {"dataLayerName": "adobeDataLayer"}, ""
    )
    assert not client_data_layer_settings_need_data_layer_name(
        {"dataLayerName": "adobeDataLayer"}, None
    )


def test_ensure_client_data_layer_extension_name_patches_mismatch():
    async def _run() -> None:
        service = AutotagService()
        rows = [
            {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                    "settings": json.dumps(
                        {"dataLayerName": "adobeDataLayer", "injectLibrary": True}
                    ),
                },
            }
        ]

        with patch.object(
            service, "_patch_extension_settings", new_callable=AsyncMock
        ) as patch_settings:
            patch_settings.return_value = True
            patched_id = await service._ensure_client_data_layer_extension_name(
                "token", _credentials(), rows, "dataLayer"
            )

        assert patched_id == "EX_DATALAYER"
        patched_settings = patch_settings.call_args[0][3]
        assert patched_settings["dataLayerName"] == "dataLayer"
        assert patched_settings["injectLibrary"] is True

    asyncio.run(_run())


def test_ensure_client_data_layer_extension_name_noop_when_already_matching():
    async def _run() -> None:
        service = AutotagService()
        rows = [
            {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                    "settings": json.dumps(
                        {"dataLayerName": "dataLayer", "injectLibrary": True}
                    ),
                },
            }
        ]

        with patch.object(
            service, "_patch_extension_settings", new_callable=AsyncMock
        ) as patch_settings:
            patched_id = await service._ensure_client_data_layer_extension_name(
                "token", _credentials(), rows, "dataLayer"
            )

        assert patched_id is None
        patch_settings.assert_not_called()

    asyncio.run(_run())


def test_ensure_required_launch_extensions_records_patched_extensions_on_manifest():
    async def _run() -> None:
        service = AutotagService()
        existing = [
            {
                "id": "EX_ANALYTICS",
                "attributes": {
                    "name": "Adobe Analytics",
                    "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
                },
            },
            {
                "id": "EX_CORE",
                "attributes": {
                    "name": "core",
                    "delegate_descriptor_id": "core::extensionConfiguration::config",
                },
            },
            {
                "id": "EX_PLUGINS",
                "attributes": {
                    "name": "Common Analytics Plugins",
                    "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config",
                },
            },
            {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                    "settings": json.dumps(
                        {"dataLayerName": "adobeDataLayer", "injectLibrary": True}
                    ),
                },
            },
        ]
        deploy_manifest = {
            "created": {"rules": [], "data_elements": []},
            "updated": {"rules": [], "data_elements": []},
        }

        with patch.object(
            service, "list_property_extensions", new_callable=AsyncMock
        ) as list_ext, patch.object(
            service, "get_core_extension", new_callable=AsyncMock
        ) as get_core, patch.object(
            service, "_create_launch_extension", new_callable=AsyncMock
        ) as create_ext, patch.object(
            service,
            "_ensure_adobe_analytics_link_internal_filters",
            new_callable=AsyncMock,
        ) as ensure_filters, patch.object(
            service,
            "_ensure_client_data_layer_extension_name",
            new_callable=AsyncMock,
        ) as ensure_name:
            list_ext.side_effect = [existing, existing]
            get_core.return_value = existing[1]
            ensure_filters.return_value = "EX_ANALYTICS"
            ensure_name.return_value = "EX_DATALAYER"

            await service.ensure_required_launch_extensions(
                "token",
                _credentials(),
                "PR123",
                "dev-suite",
                "staging-suite",
                "prod-suite",
                data_layer_name="dataLayer",
                deploy_manifest=deploy_manifest,
            )

        create_ext.assert_not_called()
        ensure_name.assert_called_once()
        assert ensure_name.call_args[0][3] == "dataLayer"
        updated_extension_ids = [
            item["id"] for item in deploy_manifest["updated"]["extensions"]
        ]
        assert updated_extension_ids == ["EX_ANALYTICS", "EX_DATALAYER"]

    asyncio.run(_run())


def test_ensure_required_launch_extensions_uses_observed_name_for_fresh_install():
    async def _run() -> None:
        service = AutotagService()
        existing = [
            {
                "id": "EX_CORE",
                "attributes": {
                    "name": "core",
                    "delegate_descriptor_id": "core::extensionConfiguration::config",
                },
            },
            {
                "id": "EX_PLUGINS",
                "attributes": {
                    "name": "Common Analytics Plugins",
                    "delegate_descriptor_id": "common-analytics-plugins::extensionConfiguration::config",
                },
            },
        ]
        created_response = {
            "data": {
                "id": "EX_DATALAYER",
                "attributes": {
                    "name": "Adobe Client Data Layer Extension",
                    "delegate_descriptor_id": "gcoe-adobe-client-data-layer::extensionConfiguration::config",
                },
            }
        }
        after_install = existing + [created_response["data"]]

        with patch.object(
            service, "list_property_extensions", new_callable=AsyncMock
        ) as list_ext, patch.object(
            service, "get_core_extension", new_callable=AsyncMock
        ) as get_core, patch.object(
            service, "_create_launch_extension", new_callable=AsyncMock
        ) as create_ext, patch.object(
            service,
            "_ensure_client_data_layer_extension_name",
            new_callable=AsyncMock,
        ) as ensure_name:
            list_ext.side_effect = [existing, after_install]
            get_core.return_value = existing[0]
            create_ext.return_value = created_response
            ensure_name.return_value = None

            await service.ensure_required_launch_extensions(
                "token",
                _credentials(),
                "PR123",
                skip_adobe_analytics=True,
                data_layer_name="dataLayer",
            )

        create_ext.assert_called_once()
        installed_config = create_ext.call_args[0][3]
        assert installed_config["canonical"] == "client-data-layer"
        assert json.loads(installed_config["settings"])["dataLayerName"] == "dataLayer"

    asyncio.run(_run())
