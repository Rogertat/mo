"""Heal-aware Adobe Launch rule create/update and Send Beacon verification."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import httpx
from fastapi import HTTPException

from core.platform.launch.rule_components import (
    build_desired_rule_component_manifest,
    build_rule_component_payloads,
    collect_pageload_rules,
    components_for_deploy_manifest,
    extract_condition_source_from_components,
    extract_element_selector_from_components,
    inspect_rule_send_beacon_structure,
    match_rules_by_name,
    resolve_global_page_event_name,
    rule_component_manifests_match,
    rule_requires_send_beacon,
    validate_rule_components_from_payloads,
    validate_rule_components_have_send_beacon,
)
from core.heal.launch.deploy.manifest import (
    ensure_launch_resource_enabled_for_heal,
    launch_working_copy_is_dirty,
)

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService


logger = logging.getLogger(__name__)


def should_manage_global_page_view_for_rule_batch(
    rules: Optional[List[Dict[str, Any]]],
) -> bool:
    """True when this rule batch may create/repair/sync/co-publish Global Page View.

    Interaction-only heals (click/scroll/…) must leave page view completely
    untouched. Pageload metric batches and the legacy empty-rules Autotag path
    still may manage it.
    """
    rule_list = [r for r in (rules or []) if isinstance(r, dict)]
    if not rule_list:
        return True
    return bool(collect_pageload_rules(rule_list))


async def refresh_rule_components(
    service: AutotagService,
    client: httpx.AsyncClient,
    component_url: str,
    headers: Dict[str, str],
    rule: Dict[str, Any],
    rule_id: str,
    extension_ids: Dict[str, str],
    data_elements_map: Dict[str, str],
    domain: str,
    client_data_layer_key: str = "client-data-layer",
    *,
    global_page_beacon_exists: bool = True,
) -> None:
    """Replace rule components safely: create new chain, then delete old."""
    old_component_ids: List[str] = []
    list_response = await service._reactor_request(
        client,
        "GET",
        f"{service.base_url}/rules/{rule_id}/rule_components",
        headers=headers,
    )
    if list_response.status_code == 200:
        for component in list_response.json().get("data") or []:
            if not isinstance(component, dict):
                continue
            component_id = str(component.get("id") or "").strip()
            if component_id:
                old_component_ids.append(component_id)

    component_payloads = build_rule_component_payloads(
        rule,
        rule_id,
        extension_ids,
        data_elements_map,
        client_data_layer_key=client_data_layer_key,
        global_page_beacon_exists=global_page_beacon_exists,
    )
    validation_error = validate_rule_components_from_payloads(
        component_payloads,
        rule,
        global_page_beacon_exists=global_page_beacon_exists,
    )
    if validation_error:
        raise ValueError(validation_error)

    new_component_ids: List[str] = []
    try:
        for payload in component_payloads:
            response = await service._reactor_request(
                client, "POST", component_url, json=payload, headers=headers
            )
            if response.status_code not in (200, 201):
                component_name = (
                    (payload.get("data") or {}).get("attributes") or {}
                ).get("name", "component")
                raise ValueError(
                    f"Failed to create {component_name} for rule {rule.get('name')}: {response.text}"
                )
            created_id = str((response.json().get("data") or {}).get("id") or "").strip()
            if created_id:
                new_component_ids.append(created_id)

        for component_id in old_component_ids:
            await service._reactor_request(
                client,
                "DELETE",
                f"{service.base_url}/rule_components/{component_id}",
                headers=headers,
            )
    except Exception:
        for component_id in new_component_ids:
            await service._reactor_request(
                client,
                "DELETE",
                f"{service.base_url}/rule_components/{component_id}",
                headers=headers,
            )
        raise


async def heal_update_existing_rule(
    service: AutotagService,
    client: httpx.AsyncClient,
    component_url: str,
    headers: Dict[str, str],
    rule: Dict[str, Any],
    existing_rule: Dict[str, Any],
    extension_ids: Dict[str, str],
    data_elements_map: Dict[str, str],
    domain: str,
    *,
    client_data_layer_key: str = "client-data-layer",
    global_page_beacon_exists: bool = True,
    deploy_manifest: Optional[Dict[str, Any]] = None,
    record_rule: Optional[Any] = None,
    record_manifest_components: Optional[Any] = None,
) -> Dict[str, Any]:
    """Refresh an existing rule only when its component chain differs from heal intent."""
    existing_rule, enabled_changed = await ensure_launch_resource_enabled_for_heal(
        service,
        client,
        headers,
        "rules",
        existing_rule,
    )
    rule_id = str(existing_rule.get("id") or "").strip()
    rule_name = str(rule.get("name") or "").strip()
    desired_manifest = build_desired_rule_component_manifest(
        rule,
        rule_id,
        extension_ids,
        data_elements_map,
        client_data_layer_key=client_data_layer_key,
        global_page_beacon_exists=global_page_beacon_exists,
    )
    scenario_id = str(rule.get("scenario_id") or "").strip() or None
    list_response = await service._reactor_request(
        client,
        "GET",
        f"{service.base_url}/rules/{rule_id}/rule_components",
        headers=headers,
    )
    existing_components: List[Dict[str, Any]] = []
    if list_response.status_code == 200:
        existing_components = [
            item
            for item in (list_response.json().get("data") or [])
            if isinstance(item, dict)
        ]
    existing_manifest = components_for_deploy_manifest(existing_components)
    prior_state = {
        "attributes": dict((existing_rule.get("attributes") or {})),
        # Keep the Reactor payload needed to recreate the original chain.
        # The normalized manifest alone is sufficient for comparison but drops
        # relationships required by rollback.
        "components": list(existing_components),
        "component_manifest": list(existing_manifest),
    }
    # Phase 4: log elementSelector / condition drift before refresh (no crawl-time check).
    existing_selector = extract_element_selector_from_components(existing_components)
    desired_selector = str(rule.get("element_selector") or "").strip()
    if existing_selector or desired_selector:
        if existing_selector != desired_selector:
            logger.warning(
                "Heal selector drift on rule '%s' (%s): existing=%r desired=%r",
                rule_name,
                rule_id,
                existing_selector or None,
                desired_selector or None,
            )
    existing_condition = extract_condition_source_from_components(existing_components)
    desired_condition = str(rule.get("condition_source") or "").strip()
    if existing_condition or desired_condition:
        if existing_condition != desired_condition:
            logger.warning(
                "Heal condition drift on rule '%s' (%s): existing length=%s desired length=%s",
                rule_name,
                rule_id,
                len(existing_condition),
                len(desired_condition),
            )
    if rule_component_manifests_match(existing_manifest, desired_manifest):
        if launch_working_copy_is_dirty(existing_rule) or enabled_changed:
            if enabled_changed and not launch_working_copy_is_dirty(existing_rule):
                logger.info(
                    "Rule '%s' (%s) matches heal config; enabled for reuse and "
                    "scheduling publish.",
                    rule_name,
                    rule_id,
                )
            else:
                logger.info(
                    "Rule '%s' (%s) matches heal config but has unpublished changes; "
                    "scheduling publish without component refresh.",
                    rule_name,
                    rule_id,
                )
            if record_rule is not None:
                record_rule(
                    existing_rule,
                    updated=True,
                    prior_state=prior_state,
                    scenario_id=scenario_id,
                )
            if record_manifest_components is not None and launch_working_copy_is_dirty(
                existing_rule
            ):
                await record_manifest_components(
                    existing_rule,
                    updated=True,
                    scenario_id=scenario_id,
                )
        else:
            logger.info("Skipping unchanged rule '%s' (%s).", rule_name, rule_id)
        return existing_rule

    await refresh_rule_components(
        service,
        client,
        component_url,
        headers,
        rule,
        rule_id,
        extension_ids,
        data_elements_map,
        domain,
        client_data_layer_key,
        global_page_beacon_exists=global_page_beacon_exists,
    )
    # Component refresh can leave/restore a disabled working copy — re-assert enabled.
    existing_rule, _ = await ensure_launch_resource_enabled_for_heal(
        service,
        client,
        headers,
        "rules",
        existing_rule,
    )
    if record_rule is not None:
        record_rule(
            existing_rule,
            updated=True,
            prior_state=prior_state,
            scenario_id=scenario_id,
        )
    if record_manifest_components is not None:
        await record_manifest_components(
            existing_rule,
            updated=True,
            scenario_id=scenario_id,
        )
    return existing_rule


async def create_rules(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    extension_ids: Dict[str, str],
    rules: List[Dict[str, Any]],
    domain: str,
    data_elements_map: Dict[str, str],
    skip_global_rule_creation: bool = False,
    *,
    global_page_beacon_exists: bool = True,
    reuse_existing: bool = False,
    deploy_manifest: Optional[Dict[str, Any]] = None,
    fail_on_rule_error: bool = False,
) -> List[Dict[str, Any]]:
    """Create or update rules in Adobe Launch (heal deploy path)."""
    client_data_layer_key = "client-data-layer"
    client_data_id = extension_ids.get(client_data_layer_key)
    if not client_data_id:
        available_extensions = list(extension_ids.keys())
        logger.error("Create Rules failed: No client-data-layer extension found in extension_ids.")
        logger.error("Available extension names: %s", available_extensions)
        raise ValueError(
            "Cannot create rules without the 'client-data-layer' extension. "
            f"Available extensions: {available_extensions}"
        )

    logger.info("Found client data layer extension with ID: %s", client_data_id)

    rule_url = f"{service.base_url}/properties/{property_id}/rules"
    component_url = f"{service.base_url}/properties/{property_id}/rule_components"
    headers = {
        "Accept": "application/vnd.api+json;revision=1",
        "Content-Type": "application/vnd.api+json",
        "Authorization": f"Bearer {access_token}",
        "X-Api-Key": credentials.api_key,
        "X-Gw-Ims-Org-Id": credentials.ims_org,
    }

    created_rules: List[Dict[str, Any]] = []
    if deploy_manifest is not None:
        from core.platform.launch.manifest import record_created as record_adobe_created
        from core.platform.launch.manifest import record_required as record_adobe_required
        from core.platform.launch.manifest import record_rule_components
        from core.platform.launch.manifest import record_updated as record_adobe_updated

        async def _record_manifest_components(
            rule_data: Dict[str, Any],
            *,
            updated: bool,
            scenario_id: Optional[str] = None,
        ) -> None:
            rule_id = str((rule_data or {}).get("id") or "").strip()
            attrs = (rule_data or {}).get("attributes") or {}
            rule_name = str(attrs.get("name") or "").strip()
            if not rule_id or not rule_name:
                return
            components = await service.list_launch_rule_components(
                access_token,
                credentials,
                rule_id,
            )
            record_rule_components(
                deploy_manifest,
                rule_id,
                rule_name,
                components_for_deploy_manifest(components),
                updated=updated,
                scenario_id=scenario_id,
            )

        def _record_rule(
            rule_data: Dict[str, Any],
            *,
            updated: bool,
            prior_state: Optional[Dict[str, Any]] = None,
            scenario_id: Optional[str] = None,
        ) -> None:
            from core.platform.launch.pageload_baseline import rule_manifest_is_global_pageload

            attrs = (rule_data or {}).get("attributes") or {}
            rule_name = str(attrs.get("name") or "")
            rule_id = str((rule_data or {}).get("id") or "")
            if not rule_id or not rule_name:
                return
            is_global = rule_manifest_is_global_pageload(rule_name)
            if updated:
                record_adobe_updated(
                    deploy_manifest,
                    "rules",
                    rule_id,
                    rule_name,
                    is_global=is_global,
                    scenario_id=scenario_id,
                    prior_state=prior_state,
                )
            else:
                record_adobe_created(
                    deploy_manifest,
                    "rules",
                    rule_id,
                    rule_name,
                    is_global=is_global,
                    scenario_id=scenario_id,
                )
    else:
        _record_rule = None
        _record_manifest_components = None

    async with httpx.AsyncClient(timeout=60.0) as client:
        for rule in rules:
            rule_name = str(rule.get("name") or "").strip()
            existing_rule = None
            if reuse_existing:
                existing_rule = await service.find_property_resource_by_name(
                    client, headers, property_id, "rules", rule_name
                )
            if existing_rule:
                updated_rule = await heal_update_existing_rule(
                    service,
                    client,
                    component_url,
                    headers,
                    rule,
                    existing_rule,
                    extension_ids,
                    data_elements_map,
                    domain,
                    client_data_layer_key=client_data_layer_key,
                    global_page_beacon_exists=global_page_beacon_exists,
                    deploy_manifest=deploy_manifest,
                    record_rule=_record_rule,
                    record_manifest_components=_record_manifest_components,
                )
                created_rules.append(updated_rule)
                continue

            rule_payload = {
                "data": {
                    "attributes": {"name": rule_name, "enabled": True},
                    "relationships": {
                        "property": {"data": {"id": property_id, "type": "properties"}}
                    },
                    "type": "rules",
                }
            }
            rule_response = await service._reactor_request(
                client, "POST", rule_url, json=rule_payload, headers=headers
            )

            if rule_response.status_code not in (200, 201):
                if reuse_existing:
                    existing_rule = await service.find_property_resource_by_name(
                        client, headers, property_id, "rules", rule_name
                    )
                    if existing_rule:
                        updated_rule = await heal_update_existing_rule(
                            service,
                            client,
                            component_url,
                            headers,
                            rule,
                            existing_rule,
                            extension_ids,
                            data_elements_map,
                            domain,
                            client_data_layer_key=client_data_layer_key,
                            global_page_beacon_exists=global_page_beacon_exists,
                            deploy_manifest=deploy_manifest,
                            record_rule=_record_rule,
                            record_manifest_components=_record_manifest_components,
                        )
                        created_rules.append(updated_rule)
                        continue
                logger.error("Failed to create rule %s: %s", rule_name, rule_response.text)
                if fail_on_rule_error:
                    raise ValueError(f"Failed to create rule {rule_name}: {rule_response.text}")
                continue

            rule_data = rule_response.json()["data"]
            rule_id = rule_data["id"]
            # Adobe may ignore enabled on POST; force-enable the working copy.
            rule_data, _ = await ensure_launch_resource_enabled_for_heal(
                service,
                client,
                headers,
                "rules",
                rule_data,
            )
            await service.create_rule_components(
                client,
                component_url,
                headers,
                rule,
                rule_id,
                extension_ids,
                data_elements_map,
                domain,
                client_data_layer_key,
                global_page_beacon_exists=global_page_beacon_exists,
            )
            created_rules.append(rule_data)
            scenario_id = str(rule.get("scenario_id") or "").strip() or None
            if _record_rule is not None:
                _record_rule(
                    rule_data,
                    updated=False,
                    scenario_id=scenario_id,
                )
            if _record_manifest_components is not None:
                await _record_manifest_components(
                    rule_data,
                    updated=False,
                    scenario_id=scenario_id,
                )

        global_event_name = resolve_global_page_event_name(rules)

        pageload_rules = collect_pageload_rules(rules)
        # Pageload / infrastructure heals (or legacy Autotag with zero metric rules)
        # may create/repair Global Page View. Interaction-only heals must not —
        # Auto Heal for scroll/click/etc. was also healing adobe_page_view by default.
        manage_global_page_view = should_manage_global_page_view_for_rule_batch(rules)

        async def _include_existing_page_beacon_in_library(
            *,
            repair: bool,
        ) -> Optional[Dict[str, Any]]:
            """
            Keep the property's page Send Beacon rule in the heal library.

            A heal library that only contains metric rules replaces the development
            embed and can drop the page beacon (AppMeasurement ``s`` unset → empty
            Omnibug). Always force-enable before publish.

            When ``repair`` is True (pageload / page-view heal), also ensure Set
            Variables pageName + merged pageload eVars via
            ensure_global_page_view_send_beacon.
            """
            page_rule: Optional[Dict[str, Any]] = None
            if repair:
                page_rule = await service.ensure_global_page_view_send_beacon(
                    client,
                    component_url,
                    headers,
                    extension_ids,
                    property_id,
                    client_data_layer_key,
                    global_event_name,
                    access_token=access_token,
                    credentials=credentials,
                    data_elements_map=data_elements_map,
                    deploy_manifest=deploy_manifest,
                    pageload_rules=pageload_rules,
                )
            if page_rule is None:
                page_rule = await service.find_page_send_beacon_rule(
                    access_token,
                    credentials,
                    property_id,
                )
            if page_rule is None:
                return None
            page_rule, enabled_changed = await ensure_launch_resource_enabled_for_heal(
                service,
                client,
                headers,
                "rules",
                page_rule,
            )
            rule_attrs = page_rule.get("attributes") or {}
            rule_name = str(rule_attrs.get("name") or "").strip()
            rule_id = str(page_rule.get("id") or "").strip()
            if enabled_changed:
                logger.info(
                    "Enabled disabled page Send Beacon rule for heal publish: %s (%s)",
                    rule_name,
                    rule_id,
                )
            if deploy_manifest is not None and rule_id and rule_name:
                # Co-publish dependency only — never surgically restore/disable on rollback.
                from core.platform.launch.pageload_baseline import rule_manifest_is_global_pageload

                record_adobe_required(
                    deploy_manifest,
                    "rules",
                    rule_id,
                    rule_name,
                    is_global=rule_manifest_is_global_pageload(rule_name),
                )
            logger.info(
                "Included existing page Send Beacon rule in heal publish: %s (%s) enabled=%s repair=%s",
                rule_name,
                rule_id,
                rule_attrs.get("enabled"),
                repair,
            )
            return page_rule

        async def _co_publish_page_beacon_for_library(*, repair: bool) -> None:
            page_rule = await _include_existing_page_beacon_in_library(repair=repair)
            if page_rule:
                created_rules.append(page_rule)
                return
            message = (
                "Pageload heal found no publishable Global Page View rule with "
                "Send Beacon (type=page). Metric rules alone do not send hits."
            )
            logger.error(message)
            if fail_on_rule_error:
                raise ValueError(message)

        if manage_global_page_view:
            if skip_global_rule_creation:
                synced = await service.sync_global_page_view_rule_event(
                    access_token,
                    credentials,
                    property_id,
                    global_event_name,
                )
                if synced:
                    logger.info(
                        "Synced existing global page-view rule to eventKey '%s'.",
                        global_event_name,
                    )
                await _co_publish_page_beacon_for_library(repair=True)
            else:
                has_global = await service.property_has_global_pageload_rule(
                    access_token,
                    credentials,
                    property_id,
                )
                if has_global:
                    synced = await service.sync_global_page_view_rule_event(
                        access_token,
                        credentials,
                        property_id,
                        global_event_name,
                    )
                    if synced:
                        logger.info(
                            "Synced existing global page-view rule to eventKey '%s'.",
                            global_event_name,
                        )
                    await _co_publish_page_beacon_for_library(repair=True)
                else:
                    global_rule = await service.create_global_page_view_rule(
                        client,
                        rule_url,
                        component_url,
                        headers,
                        extension_ids,
                        property_id,
                        client_data_layer_key,
                        global_event_name,
                        data_elements_map=data_elements_map,
                        deploy_manifest=deploy_manifest,
                        pageload_rules=pageload_rules,
                    )
                    if not global_rule:
                        global_rule = await service.ensure_global_page_view_send_beacon(
                            client,
                            component_url,
                            headers,
                            extension_ids,
                            property_id,
                            client_data_layer_key,
                            global_event_name,
                            access_token=access_token,
                            credentials=credentials,
                            data_elements_map=data_elements_map,
                            deploy_manifest=deploy_manifest,
                            pageload_rules=pageload_rules,
                        )
                        if global_rule:
                            logger.info(
                                "Repaired existing global page-view rule with Send Beacon "
                                "(type=page) after create failed."
                            )
                    if global_rule:
                        created_rules.append(global_rule)
                        if _record_rule is not None:
                            _record_rule(global_rule, updated=False)
                    else:
                        message = (
                            "Failed to create or repair the Global Page View rule with "
                            "Send Beacon (type=page). Pageload metric rules alone do not "
                            "send Adobe Analytics hits — Omnibug will stay empty until "
                            "a page beacon exists."
                        )
                        logger.error(message)
                        if fail_on_rule_error:
                            raise ValueError(message)
        else:
            # Scroll/click/etc. must not touch Page View at all — co-publishing or
            # force-enabling still revises the rule in Reactor and looks like a heal.
            logger.info(
                "Interaction-only Launch heal: leaving Global Page View untouched "
                "(no create/repair/sync/enable/co-publish). Heal page view only when "
                "that scenario is selected."
            )

    return created_rules


async def verify_heal_rules_send_beacon_components(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    rule_intents: List[Dict[str, Any]],
    rule_results: List[Dict[str, Any]],
    *,
    global_page_beacon_exists: bool = True,
) -> Dict[str, Any]:
    """Confirm heal rules include Send Beacon in Reactor when required."""
    inspection_rows: List[Dict[str, Any]] = []
    for intent, result in match_rules_by_name(rule_intents, rule_results):
        rule_id = str(result.get("id") or "").strip()
        if not rule_id:
            continue
        if not rule_requires_send_beacon(
            intent,
            global_page_beacon_exists=global_page_beacon_exists,
        ):
            continue
        components = await service.list_launch_rule_components(
            access_token,
            credentials,
            rule_id,
        )
        validation_error = validate_rule_components_have_send_beacon(
            components,
            intent,
            global_page_beacon_exists=global_page_beacon_exists,
        )
        if validation_error:
            raise HTTPException(status_code=500, detail=validation_error)
        inspection_rows.append(
            {
                "rule_id": rule_id,
                "rule_name": str(intent.get("name") or ""),
                **inspect_rule_send_beacon_structure(components),
            }
        )
    return {
        "verified_rules": len(inspection_rows),
        "inspection": inspection_rows,
    }
