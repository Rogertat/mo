"""Adobe Launch send-beacon heal preview (Phase 3.6 — extracted from controller).

Builds scoped heal plan + rule component chains without calling Reactor.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from core.heal.launch.core.deploy_plan import (
    build_adobe_deploy_plan,
    resolve_scoped_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from core.heal.launch.core.launch_rule_scope import rule_deploy_action_summary
from core.platform.launch.rule_components import (
    build_rule_component_payloads,
    build_send_beacon_settings,
    data_element_map_key,
    rule_requires_send_beacon,
    summarize_heal_send_beacon_plan,
    validate_analytics_mapping_completeness,
    validate_data_element_dependencies,
    validate_rules_send_beacon_readiness,
)


def preview_adobe_send_beacon_heal(
    *,
    project_data: Optional[Dict[str, Any]],
    issue_types: Optional[List[str]] = None,
    categories: Optional[List[str]] = None,
    scenario_ids: Optional[List[str]] = None,
    deploy_all_goals: bool = False,
    row_keys: Optional[List[str]] = None,
    heal_rows: Optional[List[Any]] = None,
    scoped_project_data: Any = None,
    extract_rules,
    extract_data_elements,
) -> Dict[str, Any]:
    """Return the same JSON shape as ``POST /adobe/heal/send-beacon-preview``."""
    heal_context = {
        "issue_types": list(issue_types or []),
        "categories": list(categories or []),
        "scenario_ids": list(scenario_ids or []),
        "deploy_all_goals": bool(deploy_all_goals),
        "row_keys": list(row_keys or []),
        "heal_rows": list(heal_rows or []),
        "scoped_project_data": scoped_project_data,
    }
    project = project_data if isinstance(project_data, dict) else {}
    heal_plan = build_adobe_deploy_plan(project, heal_context)
    scoped = heal_plan.get("scoped_project_data") or resolve_scoped_project_data_for_heal(
        project,
        heal_context,
    )
    validation_error = validate_heal_deploy_project_data(scoped, heal_context)
    deploy_xdr_config = {**scoped}
    rules = extract_rules(deploy_xdr_config)
    data_elements = extract_data_elements(deploy_xdr_config)
    data_elements_map: Dict[str, str] = {}
    for item in data_elements:
        de_name = str(item.get("name") or "").strip()
        if not de_name:
            continue
        kpi_name = str(item.get("kpi_name") or "").strip()
        for key_field in ("evar_name", "prop_name"):
            var_name = str(item.get(key_field) or "").strip()
            if not var_name:
                continue
            composite_key = data_element_map_key(kpi_name, var_name)
            data_elements_map[composite_key] = de_name
            if composite_key != var_name:
                data_elements_map.setdefault(var_name, de_name)
    send_beacon_readiness_error = validate_rules_send_beacon_readiness(
        rules,
        global_page_beacon_exists=True,
    )
    de_dependency_error = validate_data_element_dependencies(
        rules,
        data_elements_map,
        known_data_element_names={
            str(item.get("name") or "").strip()
            for item in data_elements
            if str(item.get("name") or "").strip()
        },
    )
    mapping_error = validate_analytics_mapping_completeness(
        rules,
        data_elements_map,
        global_page_beacon_exists=True,
    )
    validation_errors = [
        error
        for error in (
            validation_error,
            send_beacon_readiness_error,
            de_dependency_error,
            mapping_error,
        )
        if error
    ]
    combined_validation_error = validation_errors[0] if validation_errors else None
    preview_extension_ids = {
        "client-data-layer": "EX_PREVIEW_CDL",
        "adobe-analytics": "EX_PREVIEW_AA",
        "common-analytics-plugins": "EX_PREVIEW_CAP",
    }
    rule_previews: List[Dict[str, Any]] = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        component_payloads = build_rule_component_payloads(
            rule,
            "RL_PREVIEW",
            preview_extension_ids,
            data_elements_map,
            global_page_beacon_exists=True,
        )
        components = []
        send_beacon_settings: Dict[str, Any] = {}
        for payload in component_payloads:
            attrs = (payload.get("data") or {}).get("attributes") or {}
            delegate_id = str(attrs.get("delegate_descriptor_id") or "")
            settings_raw = attrs.get("settings")
            try:
                settings = (
                    json.loads(settings_raw)
                    if isinstance(settings_raw, str)
                    else settings_raw
                )
            except json.JSONDecodeError:
                settings = {}
            if not isinstance(settings, dict):
                settings = {}
            components.append(
                {
                    "delegate_descriptor_id": delegate_id,
                    "name": attrs.get("name"),
                    "order": attrs.get("order"),
                    "settings": settings,
                }
            )
            if delegate_id.endswith("::actions::send-beacon"):
                send_beacon_settings = settings
        rule_previews.append(
            {
                "rule_name": rule.get("name"),
                "trigger_type": rule.get("trigger_type"),
                "beacon_type": rule.get("beacon_type"),
                "datalayer_event_name": rule.get("event_datalayer_name"),
                "requires_send_beacon": rule_requires_send_beacon(
                    rule,
                    global_page_beacon_exists=True,
                ),
                "send_beacon_settings": send_beacon_settings
                or (
                    build_send_beacon_settings(rule)
                    if rule_requires_send_beacon(
                        rule,
                        global_page_beacon_exists=True,
                    )
                    else {}
                ),
                "components": components,
                **rule_deploy_action_summary(str(rule.get("name") or "")),
                "element_selector": str(rule.get("element_selector") or "").strip() or None,
                "selector_unique": rule.get("selector_unique"),
                "heal_selector_weak": bool(rule.get("heal_selector_weak")),
                "heal_selector_warning": str(rule.get("heal_selector_warning") or "").strip()
                or None,
            }
        )
    return {
        "ready": combined_validation_error is None,
        "validation_error": combined_validation_error,
        "send_beacon_readiness_error": send_beacon_readiness_error,
        "data_element_dependency_error": de_dependency_error,
        "analytics_mapping_error": mapping_error,
        "send_beacon_plan": summarize_heal_send_beacon_plan(
            rules,
            global_page_beacon_exists=True,
        ),
        "heal_plan": {
            "scenario_ids": heal_plan.get("scenario_ids"),
            "form_contexts": heal_plan.get("form_contexts"),
            "actions": heal_plan.get("actions"),
            "warnings": heal_plan.get("warnings") or [],
        },
        "warnings": heal_plan.get("warnings") or [],
        "rules": rule_previews,
    }
