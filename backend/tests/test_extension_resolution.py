"""Extension canonical ID resolution for Adobe Launch autotag."""

import asyncio
from unittest.mock import AsyncMock, patch

from core.deploy.orchestrator import (
    AutotagService,
    AdobeCredentials,
    build_extension_ids_from_property,
    canonical_extension_key_from_attributes,
    merge_launch_extension,
    missing_required_launch_extension_keys,
)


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
