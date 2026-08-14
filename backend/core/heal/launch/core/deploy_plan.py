"""Build scoped Adobe Launch deploy plans from Auto-Heal context."""

from __future__ import annotations

import copy
import logging
from typing import Any, Dict, List, Optional, Set

from core.heal.launch.core.metrics_matcher import (
    collect_allowed_metric_keys,
    collect_pageload_metric_selection_keys,
    collapse_goals_for_heal_deploy,
    count_deployable_rules,
    count_heal_ready_rules,
    count_metrics_in_goals,
    find_matching_metric_for_row,
    list_metric_specs_from_goals,
    prune_goals_to_selection_keys,
    prune_metrics_conflicting_with_prescriptive_contracts,
)
from core.heal.launch.core.scenario_registry import (
    collect_heal_issue_types,
    derive_interaction_type,
    heal_rows_from_context,
    heal_selection_requires_tracking_rules,
    interaction_filter_key_for_scenario,
    launch_infrastructure_scenario_ids,
    parse_form_tracking_scenario,
    scenario_to_issue_types,
)
from core.heal.launch.core.contract_bridge import (
    enrich_scoped_project_data_with_contracts,
    resolve_contract_heal_actions,
)
from core.platform.launch.integrity import normalize_launch_publish_environment
from core.platform.launch.trigger_types import (
    normalize_goals_missing_event_trigger_types,
    validate_goals_event_trigger_types,
)

logger = logging.getLogger(__name__)


def _metric_specs_from_heal_row_contracts(
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build metric specs from heal-row expected contracts when Define Goals are empty.

    Auto Heal UI confirms publish without requiring saved goals (templates /
    blueprint / prescription contracts). Provenance + trigger-mode stamping still
    need matchable metric specs — derive them from the row contracts themselves.
    """
    from core.contract.goal_generator import generate_from_contract_dicts
    from core.heal.launch.core.contract_bridge import extract_contracts_from_heal_rows

    contracts = extract_contracts_from_heal_rows(heal_rows)
    if not contracts:
        return []
    generated = generate_from_contract_dicts(
        [contract.to_api_dict() for contract in contracts],
        dedupe=True,
    )
    return list_metric_specs_from_goals(generated.get("goals") or [])


def _resolve_define_goal_specs_for_publish(
    project_data: Dict[str, Any],
    heal_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Prefer saved/project goals; fall back to contract-derived specs."""
    specs = list_metric_specs_from_goals(
        (project_data or {}).get("goals") or []
    )
    if specs:
        return specs
    return _metric_specs_from_heal_row_contracts(heal_rows)


# Re-export registry helpers used by tests and routes.
__all__ = [
    "apply_scoped_goals_to_xdr_config",
    "build_adobe_deploy_plan",
    "collect_heal_issue_types",
    "count_deployable_rules",
    "count_heal_ready_rules",
    "count_metrics_in_goals",
    "enforce_goals_match_heal_selection",
    "filter_rules_for_heal_selection",
    "heal_selection_is_infrastructure_only",
    "heal_selection_requires_tracking_rules",
    "infrastructure_heal_requires_pageload_metric",
    "parse_form_tracking_scenario",
    "resolve_scoped_project_data_for_heal",
    "scenario_to_issue_types",
    "scope_project_data_for_heal",
    "validate_heal_deploy_project_data",
]


def resolve_scoped_project_data_for_heal(
    project_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Return scoped goals for heal deploy.

    When the client passes scoped_project_data (from Define Goals + audit row matching),
    that payload is trusted when it contains deployable metrics for the heal selection.
    Otherwise goals are scoped using heal rows and metric selection keys — not free-text
    metric name patterns.
    """
    if not isinstance(project_data, dict):
        return {}

    heal_context = heal_context or {}
    client_scoped = heal_context.get("scoped_project_data")

    goals_source = project_data
    if not (isinstance(goals_source, dict) and goals_source.get("goals")):
        if isinstance(client_scoped, dict) and client_scoped.get("goals"):
            goals_source = client_scoped

    scoped = scope_project_data_for_heal(goals_source, heal_context)
    if isinstance(client_scoped, dict):
        for meta_key in (
            "project_title",
            "project_domain",
            "project_details",
            "project_platform",
        ):
            if client_scoped.get(meta_key) and not scoped.get(meta_key):
                scoped[meta_key] = client_scoped[meta_key]
    return scoped


def scope_project_data_for_heal(
    project_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return a copy of project_data containing only metrics relevant to the heal selection."""
    if not isinstance(project_data, dict):
        return {}

    heal_context = heal_context or {}
    if heal_context.get("deploy_all_goals"):
        scoped = copy.deepcopy(project_data)
    else:
        goals = project_data.get("goals") or []
        if not isinstance(goals, list) or not goals:
            scoped = copy.deepcopy(project_data)
        else:
            heal_rows = heal_rows_from_context(heal_context)
            if not heal_rows and not (heal_context.get("scenario_ids") or heal_context.get("issue_types")):
                scoped = copy.deepcopy(project_data)
            else:
                allowed_keys = collect_allowed_metric_keys(
                    goals,
                    heal_rows,
                    deploy_all_goals=bool(heal_context.get("deploy_all_goals")),
                )
                if not heal_context.get("deploy_all_goals"):
                    allowed_keys |= _blueprint_metric_selection_keys([goals], heal_rows)
                if not allowed_keys:
                    scoped = copy.deepcopy(project_data)
                    if infrastructure_heal_requires_pageload_metric(heal_context):
                        pageload_keys = collect_pageload_metric_selection_keys(goals)
                        if pageload_keys:
                            scoped["goals"] = prune_goals_to_selection_keys(goals, pageload_keys)
                        else:
                            scoped["goals"] = []
                    else:
                        scoped["goals"] = []
                else:
                    scoped = copy.deepcopy(project_data)
                    scoped["goals"] = prune_goals_to_selection_keys(goals, allowed_keys)

    goals = scoped.get("goals")
    if isinstance(goals, list):
        normalize_goals_missing_event_trigger_types(goals)
    scoped = enrich_scoped_project_data_with_contracts(scoped, heal_context)
    heal_rows = heal_rows_from_context(heal_context)
    if heal_rows:
        scoped["goals"] = prune_metrics_conflicting_with_prescriptive_contracts(
            scoped.get("goals") or [],
            heal_rows,
        )
    if not heal_context.get("deploy_all_goals"):
        scoped["goals"] = collapse_goals_for_heal_deploy(
            scoped.get("goals") or [],
            deploy_all_goals=False,
        )
        # Final enforcement: enrich/collapse must never broaden past the heal selection
        # (e.g. observed datalayer merges re-adding CTA/Hover during a page_load-only heal).
        scoped["goals"] = enforce_goals_match_heal_selection(
            scoped.get("goals") or [],
            project_data.get("goals") or [],
            heal_context,
        )
    return scoped


def heal_selection_is_infrastructure_only(
    heal_context: Optional[Dict[str, Any]] = None,
) -> bool:
    """True when every selected scenario is an infrastructure / page_load audit row.

    Prefer explicit scenario_ids from the heal request over heal_rows, because
    heal_rows may still carry extra interaction evidence rows from the client.
    """
    heal_context = heal_context or {}
    infrastructure = launch_infrastructure_scenario_ids()
    scenario_ids = [
        str(s).strip().lower()
        for s in (heal_context.get("scenario_ids") or [])
        if str(s).strip()
    ]
    if not scenario_ids:
        rows = heal_rows_from_context(heal_context)
        scenario_ids = [
            str(row.get("scenario_id") or "").strip().lower()
            for row in rows
            if str(row.get("scenario_id") or "").strip()
        ]
    if not scenario_ids:
        return False
    return all(scenario_id in infrastructure for scenario_id in scenario_ids)


def _blueprint_metric_selection_keys(
    goals_sources: List[Any],
    heal_rows: List[Dict[str, Any]],
) -> Set[str]:
    """Keep blueprint/prescriptive metrics produced for the current heal rows."""
    from core.contract.goal_generator import SOURCE_BLUEPRINT_GENERATED
    from core.heal.launch.core.metrics_matcher import _metric_selection_key

    heal_filter_keys = {
        str(
            row.get("interaction_filter_key")
            or interaction_filter_key_for_scenario(str(row.get("scenario_id") or ""))
            or ""
        )
        .strip()
        .lower()
        for row in heal_rows
        if isinstance(row, dict)
    }
    heal_filter_keys.discard("")

    heal_scenario_ids = {
        str(row.get("scenario_id") or "").strip().lower()
        for row in heal_rows
        if isinstance(row, dict) and str(row.get("scenario_id") or "").strip()
    }

    keys: Set[str] = set()
    for goals in goals_sources:
        if not isinstance(goals, list):
            continue
        for goal in goals:
            if not isinstance(goal, dict):
                continue
            for category in goal.get("kpi_categories") or []:
                if not isinstance(category, dict):
                    continue
                for kpi in category.get("kpis") or []:
                    if not isinstance(kpi, dict):
                        continue
                    kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                    for metric in kpi.get("metrics") or []:
                        if not isinstance(metric, dict):
                            continue
                        meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
                        filter_key = str(meta.get("interaction_filter_key") or "").strip().lower()
                        scenario_id = str(meta.get("scenario_id") or "").strip().lower()
                        source = str(meta.get("source") or "").strip().lower()
                        stamped = bool(
                            meta.get("element_selector") or meta.get("heal_datalayer_push_source")
                        )
                        if filter_key and filter_key in heal_filter_keys:
                            keys.add(_metric_selection_key(metric, kpi_name))
                            continue
                        if stamped:
                            keys.add(_metric_selection_key(metric, kpi_name))
                            continue
                        if (
                            source == SOURCE_BLUEPRINT_GENERATED
                            and scenario_id
                            and scenario_id in heal_scenario_ids
                        ):
                            keys.add(_metric_selection_key(metric, kpi_name))
    return keys


def enforce_goals_match_heal_selection(
    scoped_goals: List[Any],
    source_goals: List[Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Keep only metrics that belong to the current heal selection.

    Uses selection keys from the original project goals so enrich/collapse cannot
    reintroduce out-of-scope interactions (CTA, hover, etc.) into a page_load heal.
    Blueprint metrics stamped for phone/WhatsApp/etc. are preserved even when
    Define Goals only had a catch-all CTA Clicks metric.
    """
    heal_context = heal_context or {}
    if heal_context.get("deploy_all_goals"):
        return scoped_goals if isinstance(scoped_goals, list) else []

    goals_for_keys = source_goals if isinstance(source_goals, list) and source_goals else scoped_goals
    heal_rows = heal_rows_from_context(heal_context)
    allowed_keys = collect_allowed_metric_keys(
        goals_for_keys,
        heal_rows,
        deploy_all_goals=False,
    )
    allowed_keys |= _blueprint_metric_selection_keys([source_goals, scoped_goals], heal_rows)
    if heal_selection_is_infrastructure_only(heal_context):
        pageload_keys = collect_pageload_metric_selection_keys(goals_for_keys)
        if not pageload_keys:
            pageload_keys = collect_pageload_metric_selection_keys(scoped_goals)
        allowed_keys = pageload_keys if pageload_keys else allowed_keys
    elif not allowed_keys and infrastructure_heal_requires_pageload_metric(heal_context):
        allowed_keys = collect_pageload_metric_selection_keys(goals_for_keys)

    if not allowed_keys:
        return []
    return prune_goals_to_selection_keys(scoped_goals, allowed_keys)


def _allowed_triggers_for_heal_selection(
    heal_context: Optional[Dict[str, Any]] = None,
) -> Set[str]:
    """Canonical Launch trigger types allowed for the current heal selection."""
    heal_context = heal_context or {}
    if heal_selection_is_infrastructure_only(heal_context):
        return {"pageload"}

    auth_click_keys = {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
    input_change_keys = {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
    selection_click_keys = {"tabs", "filters", "category_selection"}
    selection_change_keys = {"sort_selection", "multi_select_dropdown"}
    navigation_click_keys = {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
    popup_click_keys = {"tooltip", "side_drawer", "fullscreen_overlay"}
    media_click_keys = {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
    feedback_click_keys = {
        "confirmation_dialogs",
    }
    feedback_impression_keys = {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
    }
    gesture_click_keys = {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
    allowed_triggers: Set[str] = set()
    for row in heal_rows_from_context(heal_context):
        filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
        if filter_key in {"page_load", "page load", "pageload"}:
            allowed_triggers.add("pageload")
        elif filter_key in {
            "button_click",
            "text_link",
            "logo_home",
            "cta",
            "card_click",
            "hero_banner",
            "popup",
            "click_phone",
            "click_whatsapp",
            "click_to_top",
            "dropdown",
            "location",
        } | auth_click_keys | selection_click_keys | navigation_click_keys | popup_click_keys | media_click_keys | feedback_click_keys:
            allowed_triggers.add("click")
        elif filter_key in gesture_click_keys:
            # Keep click so a prior Core Click swipe rule is selected and replaced.
            allowed_triggers.update({"click", "gesture", "swipe"})
        elif filter_key in feedback_impression_keys:
            allowed_triggers.update({"viewport", "enters-viewport", "impression", "click"})
        elif filter_key in input_change_keys | selection_change_keys:
            allowed_triggers.add("change")
        elif filter_key in {
            "hover",
            "hover_dropdown",
            "hover_tooltip",
            "hover_zoom",
            "hover_animation",
        }:
            allowed_triggers.update({"mouseover", "hover"})
        elif filter_key in {"form", "form_tracking"} or filter_key.startswith("form"):
            allowed_triggers.update({"focus", "submit", "blur", "change", "form_field"})
        elif filter_key in {
            "scroll",
            "scroll_depth",
            "horizontal_scroll",
            "infinite_scroll",
            "sticky_scroll",
            "scroll_reveal_animation",
            "parallax_scroll",
        } or "scroll" in filter_key:
            allowed_triggers.add("scroll")

        interaction = derive_interaction_type(row)
        if interaction == "Page Load":
            allowed_triggers.add("pageload")
        elif interaction in {"Click", "Video"}:
            allowed_triggers.add("click")
        elif interaction == "Hover":
            allowed_triggers.update({"mouseover", "hover"})
        elif interaction == "Form":
            # Auth family is click-inject (submit/toggle), not focus/submit form listening.
            if filter_key in auth_click_keys | selection_click_keys | navigation_click_keys | popup_click_keys | media_click_keys | feedback_click_keys:
                allowed_triggers.add("click")
            elif filter_key in gesture_click_keys:
                allowed_triggers.update({"click", "gesture", "swipe"})
            elif filter_key in input_change_keys | selection_change_keys:
                allowed_triggers.add("change")
            else:
                allowed_triggers.update({"focus", "submit", "blur", "change", "form_field"})
        elif interaction == "Scroll":
            allowed_triggers.add("scroll")

    return allowed_triggers


def filter_rules_for_heal_selection(
    rules: List[Dict[str, Any]],
    heal_context: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Drop extracted Launch rules that are outside the selected heal interactions."""
    heal_context = heal_context or {}
    if heal_context.get("deploy_all_goals") or not rules:
        return rules

    from core.platform.launch.trigger_types import (
        canonicalize_trigger_type,
        is_pageload_trigger,
    )

    allowed_triggers = _allowed_triggers_for_heal_selection(heal_context)
    if not allowed_triggers:
        return rules

    filtered = []
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        trigger = str(rule.get("trigger_type") or "").strip().lower()
        canonical = canonicalize_trigger_type(trigger) or trigger
        if canonical in allowed_triggers or (
            "pageload" in allowed_triggers and is_pageload_trigger(trigger)
        ):
            filtered.append(rule)
    if len(filtered) != len(rules):
        logger.info(
            "Heal rule filter: kept %s of %s rules for triggers=%s",
            len(filtered),
            len(rules),
            sorted(allowed_triggers),
        )
    return filtered


def infrastructure_heal_requires_pageload_metric(
    heal_context: Optional[Dict[str, Any]] = None,
) -> bool:
    """True when any selected scenario is an infrastructure / page_load audit row."""
    heal_context = heal_context or {}
    infrastructure = launch_infrastructure_scenario_ids()
    rows = heal_rows_from_context(heal_context)
    if rows:
        for row in rows:
            scenario_id = str(row.get("scenario_id") or "").strip().lower()
            if scenario_id in infrastructure:
                return True
        return False
    scenario_ids = [
        str(s).strip().lower()
        for s in (heal_context.get("scenario_ids") or [])
        if str(s).strip()
    ]
    return any(scenario_id in infrastructure for scenario_id in scenario_ids)


def _goals_have_pageload_metric(goals: List[Any]) -> bool:
    """Return True when scoped goals include at least one pageload metric with an event."""
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    for event in metric.get("events") or []:
                        if not isinstance(event, dict):
                            continue
                        trigger = str(event.get("event_trigger_type") or "").strip().lower()
                        if trigger in {"pageload", "page load", "page_load"}:
                            if str(event.get("datalayer_event_name") or "").strip():
                                return True
    return False


def _goals_have_dimensions_without_metrics(goals: List[Any]) -> bool:
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                dimensions = [d for d in (kpi.get("dimensions") or []) if isinstance(d, dict)]
                metrics = [m for m in (kpi.get("metrics") or []) if isinstance(m, dict)]
                if dimensions and not metrics:
                    return True
    return False


def validate_heal_deploy_project_data(
    project_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Return an error message when heal deploy cannot create tracking rules."""
    heal_context = heal_context or {}
    goals = project_data.get("goals") or []
    if not isinstance(goals, list) or not goals:
        return (
            "No deployable Adobe Launch metrics found for the selected heal issues. "
            "Complete Define Goals with metrics, events, and datalayer_event_name for the selected scenarios."
        )

    if count_metrics_in_goals(goals) == 0:
        if _goals_have_dimensions_without_metrics(goals):
            return (
                "Define Goals has dimensions but no metric events for the selected issues. "
                "Data elements alone do not create tracking rules — add metrics with events."
            )
        return (
            "No deployable Adobe Launch metrics match the selected heal issues. "
            "Map KPI metrics in Define Goals to these audit scenarios, including datalayer_event_name."
        )

    if not heal_selection_requires_tracking_rules(heal_context):
        if infrastructure_heal_requires_pageload_metric(heal_context):
            if not _goals_have_pageload_metric(goals):
                return (
                    "No pageload metric found for infrastructure heal. "
                    "Add a Page View (or similar) metric with Pageload trigger and "
                    "datalayer_event_name in Define Goals before healing page_load issues."
                )
            if count_deployable_rules(goals) == 0:
                return (
                    "Define Goals has dimensions but no pageload metric events for the selected "
                    "infrastructure issues. Add a pageload metric with datalayer_event_name."
                )
            if count_heal_ready_rules(goals) == 0:
                return (
                    "Selected pageload metrics are missing datalayer_event_name on their events. "
                    "Open Define Goals and save explicit event names before Auto Heal."
                )
            if isinstance(goals, list):
                normalize_goals_missing_event_trigger_types(goals)
            trigger_error = validate_goals_event_trigger_types(goals)
            if trigger_error:
                return trigger_error
        return None

    if count_deployable_rules(goals) == 0:
        return (
            "Define Goals has dimensions but no metric events for the selected issues. "
            "Data elements alone do not create tracking rules — add metrics with events."
        )

    if count_heal_ready_rules(goals) == 0:
        return (
            "Selected metrics are missing datalayer_event_name on their events. "
            "Open Define Goals and save explicit event names before Auto Heal."
        )

    if isinstance(goals, list):
        normalize_goals_missing_event_trigger_types(goals)

    trigger_error = validate_goals_event_trigger_types(goals)
    if trigger_error:
        return trigger_error

    return None


def apply_scoped_goals_to_xdr_config(
    xdr_config: Dict[str, Any],
    scoped_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Merge scoped goals back into the xdr_config shape used by core.deploy.orchestrator."""
    result = copy.deepcopy(xdr_config)
    scoped_goals = scoped_data.get("goals")
    if isinstance(scoped_goals, list):
        result["goals"] = copy.deepcopy(scoped_goals)
    if isinstance(result.get("details"), dict):
        # Force details.goals to the scoped list. Nested autotag project_details often
        # still holds the full Define Goals tree; _get_config_data prefers details.goals.
        details = {**result["details"]}
        for key, value in scoped_data.items():
            if key == "details":
                continue
            details[key] = copy.deepcopy(value) if key == "goals" else value
        if isinstance(scoped_goals, list):
            details["goals"] = copy.deepcopy(scoped_goals)
        result["details"] = details
    else:
        for key, value in scoped_data.items():
            if key == "details":
                continue
            result[key] = value
        if isinstance(scoped_goals, list):
            result["goals"] = copy.deepcopy(scoped_goals)
    return result


def _collect_dimension_paths_from_scoped(scoped_data: Dict[str, Any]) -> List[str]:
    paths: List[str] = []
    for goal in scoped_data.get("goals") or []:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for dimension in kpi.get("dimensions") or []:
                    if not isinstance(dimension, dict):
                        continue
                    for evar in dimension.get("evars") or []:
                        if not isinstance(evar, dict):
                            continue
                        for key in ("data_layer_path", "datalayer_path"):
                            raw = evar.get(key)
                            if isinstance(raw, list):
                                paths.extend(str(p).strip() for p in raw if str(p).strip())
    return list(dict.fromkeys(paths))


def build_adobe_deploy_plan(
    project_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a dynamic heal plan from audit selection + Define Goals data."""
    heal_context = heal_context or {}
    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
    row_keys = [str(k).strip() for k in (heal_context.get("row_keys") or []) if str(k).strip()]
    issue_types = collect_heal_issue_types(heal_context)
    urls = [str(u).strip() for u in (heal_context.get("urls") or []) if str(u).strip()]

    raw_heal_rows = heal_rows_from_context(heal_context)
    if raw_heal_rows:
        # Invent blueprint contracts before provenance so Auto Heal without saved
        # Define Goals is not blocked on expected_contract_missing / legacy rows.
        from core.contract.provenance import validate_heal_rows_for_publish
        from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform
        from env_defaults import env_adobe_heal_legacy_contract_publish_enabled

        platform = str(
            heal_context.get("platform")
            or heal_context.get("heal_platform")
            or heal_context.get("deploy_platform")
            or "adobe_launch"
        ).strip()
        raw_heal_rows = stamp_heal_rows_for_platform(
            raw_heal_rows,
            platform=platform or "adobe_launch",
        )

        define_goal_specs = _resolve_define_goal_specs_for_publish(
            project_data if isinstance(project_data, dict) else {},
            raw_heal_rows,
        )
        confirmed_flag = bool(heal_context.get("define_goals_contract_confirmed"))
        matched_all = bool(define_goal_specs) and all(
            find_matching_metric_for_row(define_goal_specs, row)
            for row in raw_heal_rows
        )
        # Auto Heal UI confirms publish without saved Define Goals. CDP selection /
        # dropdown rows often carry legacy prescription contracts whose scenario id
        # does not metric-match (e.g. cdp_launch_dropdown_* → Hover vs Click). Treat
        # confirmation + a row contract with an event name as authorized publish.
        rows_have_confirmable_contracts = all(
            isinstance((row or {}).get("expected_contract"), dict)
            and str(
                ((row or {}).get("expected_contract") or {}).get("datalayer_event_name")
                or ""
            ).strip()
            for row in raw_heal_rows
        )
        define_goals_confirmed = confirmed_flag and (
            matched_all or rows_have_confirmable_contracts
        )

        legacy_exception_enabled = (
            env_adobe_heal_legacy_contract_publish_enabled()
        )
        enriched_rows, provenance_validation = validate_heal_rows_for_publish(
            raw_heal_rows,
            audit_id=heal_context.get("original_audit_id"),
            audit_session_id=str(heal_context.get("audit_session_id") or ""),
            allow_legacy_exception=legacy_exception_enabled,
            define_goals_confirmed=define_goals_confirmed,
            define_goal_specs=define_goal_specs,
            platform=platform or None,
        )
        # Bridge Define Goals confirmation into trigger-mode inject inputs.
        # Without this, legacy prescription rows stay ``event_name_not_approved``
        # even when provenance already authorized via define_goals_confirmed.
        from core.heal.launch.core.trigger_mode import (
            stamp_trigger_mode_approvals_on_heal_rows,
        )

        enriched_rows = stamp_trigger_mode_approvals_on_heal_rows(
            enriched_rows,
            define_goal_specs,
            define_goals_contract_confirmed=confirmed_flag,
        )
        provenance_validation["compatibility_exception"] = {
            "feature_flag": "ADOBE_HEAL_ALLOW_LEGACY_CONTRACT_PUBLISH",
            "enabled": legacy_exception_enabled,
            "used": any(
                decision.get("authorization_basis")
                == "legacy_feature_flag_exception"
                for decision in provenance_validation.get("decisions") or []
            ),
        }
        heal_context = dict(heal_context)
        heal_context["heal_rows"] = enriched_rows
    else:
        provenance_validation = {
            "publish_authorized": True,
            "decisions": [],
            "blockers": [],
            "not_applicable": True,
        }

    # Phase 2 — duplicate-risk preflight must run before trigger-mode decisions
    # so inject candidates see observed pushes, existing rules, and batch overlap.
    from core.heal.launch.core.duplicate_preflight import (
        collect_trigger_mode_decisions,
        run_duplicate_risk_preflight,
    )

    preflight_rows = heal_rows_from_context(heal_context)
    if preflight_rows:
        duplicate_preflight = run_duplicate_risk_preflight(
            preflight_rows,
            existing_rules=heal_context.get("existing_launch_rules"),
            high_risk_override=bool(heal_context.get("duplicate_risk_override")),
        )
        heal_context = dict(heal_context)
        heal_context["heal_rows"] = duplicate_preflight["stamped_rows"]
    else:
        duplicate_preflight = {
            "passed": True,
            "rows": {},
            "not_applicable": True,
        }

    scoped_data = resolve_scoped_project_data_for_heal(project_data, heal_context)
    heal_rows = heal_rows_from_context(heal_context)
    contract_actions = resolve_contract_heal_actions(heal_rows)
    metric_specs = list_metric_specs_from_goals(scoped_data.get("goals") or [])

    form_contexts: List[Dict[str, Any]] = []
    actions: List[Dict[str, Any]] = []

    for scenario_id in scenario_ids:
        parsed = parse_form_tracking_scenario(scenario_id)
        if not parsed:
            continue

        row = next(
            (item for item in heal_rows if str(item.get("scenario_id") or "") == scenario_id),
            {"scenario_id": scenario_id, "category": "", "scenario_title": ""},
        )
        matched_spec = find_matching_metric_for_row(metric_specs, row)
        matched_metric = (matched_spec or {}).get("metric") if matched_spec else None

        event_name = str((matched_spec or {}).get("event_name") or "")
        event_paths = list((matched_spec or {}).get("event_paths") or [])
        dimension_paths = _collect_dimension_paths_from_scoped(scoped_data)
        data_layer_paths = list(dict.fromkeys(event_paths + dimension_paths))

        form_contexts.append(
            {
                "scenario_id": scenario_id,
                "form_index": parsed["form_index"],
                "phase": parsed["phase"],
                "matched_metric": str((matched_metric or {}).get("metric_name") or ""),
                "datalayer_event_name": event_name,
                "data_layer_paths": data_layer_paths,
            }
        )
        for path in data_layer_paths:
            actions.append({"type": "data_element", "path": path})
        if event_name:
            phase_key = str(parsed["phase_key"])
            trigger = "focus" if phase_key == "formstart" else "click"
            if phase_key in {"formsubmit", "fielderror"}:
                trigger = "submit"
            actions.append(
                {
                    "type": "rule",
                    "trigger": trigger,
                    "event": event_name,
                    "scope": f"form_index_{parsed['form_index']}",
                }
            )

    for goal in scoped_data.get("goals") or []:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    for event in metric.get("events") or []:
                        if not isinstance(event, dict):
                            continue
                        event_name = str(event.get("datalayer_event_name") or "").strip()
                        if event_name:
                            actions.append(
                                {
                                    "type": "rule",
                                    "trigger": str(event.get("event_trigger_type") or "Pageload"),
                                    "event": event_name,
                                    "metric": str(metric.get("metric_name") or ""),
                                }
                            )

    actions.append(
        {
            "type": "library_build",
            "environment": normalize_launch_publish_environment(
                (heal_context or {}).get("publish_environment")
            ),
        }
    )

    from core.heal.launch.core.launch_rule_scope import collect_heal_selector_warnings

    selector_warnings = collect_heal_selector_warnings(heal_rows)
    trigger_mode_validation = collect_trigger_mode_decisions(
        scoped_data.get("goals") or [],
        heal_rows=heal_rows,
    )

    return {
        "urls": urls,
        "scenario_ids": scenario_ids,
        "row_keys": row_keys,
        "issue_types": issue_types,
        "form_contexts": form_contexts,
        "actions": actions,
        "contract_actions": contract_actions,
        "scoped_project_data": scoped_data,
        "heal_rows": heal_rows,
        "heal_context": heal_context,
        "deployable_rule_count": count_deployable_rules(scoped_data.get("goals") or []),
        "heal_ready_rule_count": count_heal_ready_rules(scoped_data.get("goals") or []),
        "warnings": selector_warnings,
        "provenance_validation": provenance_validation,
        "duplicate_risk_preflight": duplicate_preflight,
        "trigger_mode_validation": trigger_mode_validation,
    }
