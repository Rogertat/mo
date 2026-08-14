"""Heal-aware Adobe Launch data element create/update operations."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import httpx

from core.platform.launch.copublish_session import gather_with_concurrency_limit
from core.heal.launch.deploy.manifest import (
    ensure_launch_resource_enabled_for_heal,
    launch_data_element_config_matches,
    launch_working_copy_is_dirty,
)


CONST_GLOBAL = "|Global|"

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService

logger = logging.getLogger(__name__)

DATA_ELEMENT_DELEGATE = "gcoe-adobe-client-data-layer::dataElements::datalayer-computed-state"


async def process_single_data_element(
    service: AutotagService,
    client: httpx.AsyncClient,
    *,
    url: str,
    headers: Dict[str, str],
    property_id: str,
    client_data_id: str,
    element: Dict[str, Any],
    reuse_existing: bool,
    record_adobe_created: Any,
    record_adobe_updated: Any,
    record_adobe_required: Any,
    deploy_manifest: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Create or update one data element during heal deploy."""
    element_name = str(element.get("name") or "").strip()
    element_settings = element.get("settings")
    scenario_id = str(element.get("scenario_id") or "").strip() or None
    if reuse_existing:
        existing = await service.find_property_resource_by_name(
            client, headers, property_id, "data_elements", element_name
        )
        if existing:
            existing, enabled_changed = await ensure_launch_resource_enabled_for_heal(
                service,
                client,
                headers,
                "data_elements",
                existing,
            )
            element_id = str(existing.get("id") or "").strip()
            existing_attrs = existing.get("attributes") or {}
            config_matches = launch_data_element_config_matches(
                existing_attrs,
                element_settings,
                delegate_descriptor_id=DATA_ELEMENT_DELEGATE,
            )
            if config_matches:
                if launch_working_copy_is_dirty(existing) or enabled_changed:
                    if enabled_changed and not launch_working_copy_is_dirty(existing):
                        logger.info(
                            "Data element '%s' (%s) matches heal config; enabled for reuse "
                            "and scheduling publish.",
                            element_name,
                            element_id,
                        )
                    else:
                        logger.info(
                            "Data element '%s' (%s) matches heal config but has unpublished "
                            "changes; scheduling publish without PATCH.",
                            element_name,
                            element_id,
                        )
                    if record_adobe_updated is not None:
                        record_adobe_updated(
                            deploy_manifest,
                            "data_elements",
                            element_id,
                            element_name,
                            is_global=CONST_GLOBAL in element_name,
                            scenario_id=scenario_id,
                            prior_state={
                                "attributes": {
                                    key: existing_attrs.get(key)
                                    for key in (
                                        "delegate_descriptor_id",
                                        "name",
                                        "settings",
                                        "enabled",
                                        "storage_duration",
                                        "force_lowercase",
                                        "clean_text",
                                    )
                                    if key in existing_attrs
                                }
                            },
                        )
                    return {"data": existing}
                logger.info(
                    "Skipping unchanged data element '%s' (%s).",
                    element_name,
                    element_id,
                )
                # Publish dependency only — never created/updated (rollback stays surgical).
                if record_adobe_required is not None:
                    record_adobe_required(
                        deploy_manifest,
                        "data_elements",
                        element_id,
                        element_name,
                        is_global=CONST_GLOBAL in element_name,
                        scenario_id=scenario_id,
                    )
                return {"data": existing}

            patch_payload = {
                "data": {
                    "id": element_id,
                    "type": "data_elements",
                    "attributes": {
                        "delegate_descriptor_id": DATA_ELEMENT_DELEGATE,
                        "name": element_name,
                        "settings": element_settings,
                        "enabled": True,
                    },
                }
            }
            patch_response = await service._reactor_request(
                client,
                "PATCH",
                f"{service.base_url}/data_elements/{element_id}",
                json=patch_payload,
                headers=headers,
            )
            if patch_response.status_code in (200, 201):
                patch_body = patch_response.json()
                if record_adobe_updated is not None:
                    element_data = (patch_body or {}).get("data") or {}
                    record_adobe_updated(
                        deploy_manifest,
                        "data_elements",
                        str(element_data.get("id") or element_id),
                        element_name,
                        is_global=CONST_GLOBAL in element_name,
                        scenario_id=scenario_id,
                        prior_state={
                            "attributes": {
                                key: existing_attrs.get(key)
                                for key in (
                                    "delegate_descriptor_id",
                                    "name",
                                    "settings",
                                    "enabled",
                                    "storage_duration",
                                    "force_lowercase",
                                    "clean_text",
                                )
                                if key in existing_attrs
                            }
                        },
                    )
                return patch_body
            logger.warning(
                "Data element update failed for %s: %s",
                element_name,
                patch_response.text,
            )
            return None

    payload = {
        "data": {
            "attributes": {
                "delegate_descriptor_id": DATA_ELEMENT_DELEGATE,
                "name": element_name,
                "settings": element_settings,
                "enabled": True,
            },
            "relationships": {
                "extension": {
                    "data": {
                        "id": client_data_id,
                        "type": "extensions",
                    }
                }
            },
            "type": "data_elements",
        }
    }
    response = await service._reactor_request(
        client, "POST", url, json=payload, headers=headers
    )
    if response.status_code not in (200, 201):
        logger.warning(
            "Data element creation failed for %s: %s",
            element_name,
            response.text,
        )
        return None
    create_body = response.json()
    element_data = (create_body or {}).get("data") or {}
    if element_data:
        element_data, _ = await ensure_launch_resource_enabled_for_heal(
            service,
            client,
            headers,
            "data_elements",
            element_data,
        )
        create_body = {"data": element_data}
    if record_adobe_created is not None:
        record_adobe_created(
            deploy_manifest,
            "data_elements",
            str(element_data.get("id") or ""),
            element_name,
            is_global=CONST_GLOBAL in element_name,
            scenario_id=scenario_id,
        )
    return create_body


async def create_data_elements(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    client_data_id: str,
    data_elements: List[Dict[str, Any]],
    *,
    reuse_existing: bool = False,
    deploy_manifest: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Create or update data elements on a Launch property (heal deploy path)."""
    url = f"{service.base_url}/properties/{property_id}/data_elements"
    headers = service._reactor_request_headers(access_token, credentials, include_content_type=True)
    if deploy_manifest is not None:
        from core.platform.launch.manifest import record_created as record_adobe_created
        from core.platform.launch.manifest import record_required as record_adobe_required
        from core.platform.launch.manifest import record_updated as record_adobe_updated
    else:
        record_adobe_created = None
        record_adobe_updated = None
        record_adobe_required = None

    if not data_elements:
        return []

    async with httpx.AsyncClient(timeout=60.0) as client:

        async def _run(element: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            return await process_single_data_element(
                service,
                client,
                url=url,
                headers=headers,
                property_id=property_id,
                client_data_id=client_data_id,
                element=element,
                reuse_existing=reuse_existing,
                record_adobe_created=record_adobe_created,
                record_adobe_updated=record_adobe_updated,
                record_adobe_required=record_adobe_required,
                deploy_manifest=deploy_manifest,
            )

        results = await gather_with_concurrency_limit(
            [_run(element) for element in data_elements]
        )
    return [item for item in results if item is not None]
