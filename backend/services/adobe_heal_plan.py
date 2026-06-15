"""Build scoped Adobe Launch deploy plans from Auto-Heal context."""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Set, Tuple

FORM_TRACKING_SCENARIO_RE = re.compile(r"^form_tracking_(\d+)_(.+)$", re.I)

ISSUE_TYPE_METRIC_PATTERNS: Dict[str, List[str]] = {
    "Button / CTA": ["internal campaign click", "internal campaign", "button", "cta", "click"],
    "Form": [
        "form start",
        "form submit",
        "form complete",
        "form abandon",
        "form validation",
        "form load",
        "form error",
        "form interact",
    ],
    "Scroll depth": ["scroll depth", "scroll"],
    "Internal search": [
        "search with result",
        "search without result",
        "search result click",
        "internal search",
        "search",
    ],
    "Error page": ["error page", "404", "page not found"],
    "Tag presence": ["tag presence", "presence", "page load", "page view"],
    "Library validation": ["library validation", "library", "pagename", "rsid", "report suite"],
    "Tracking stability": ["tracking stability", "stability"],
    "Tag firing behavior": ["tag firing", "duplicate", "firing behavior", "server call"],
}

PHASE_METRIC_PATTERNS: Dict[str, List[str]] = {
    "formstart": ["form start", "form interact"],
    "formsubmit": ["form submit", "form complete"],
    "fielderror": ["form validation", "form error"],
    "formload": ["form load"],
    "formabandon": ["form abandon", "form abandonment"],
}

SCENARIO_ISSUE_TYPES: Dict[str, List[str]] = {
    "adobe_launch": ["Tag presence"],
    "adobe_analytics_beacons": ["Tag presence"],
    "adobe_analytics_js": ["Library validation"],
    "rsid_detection": ["Library validation"],
    "pagename_detection": ["Library validation"],
    "multiple_report_suite": ["Tag firing behavior"],
    "multiple_server_calls": ["Tag firing behavior"],
    "button_click_tracking": ["Button / CTA"],
    "scroll_depth_tracking": ["Scroll depth"],
    "page404_error_tagging": ["Error page"],
}


def parse_form_tracking_scenario(scenario_id: str) -> Optional[Dict[str, Any]]:
    match = FORM_TRACKING_SCENARIO_RE.match(str(scenario_id or "").strip())
    if not match:
        return None
    return {
        "form_index": int(match.group(1)),
        "phase": match.group(2),
        "phase_key": match.group(2).lower().replace("_", ""),
    }


def scenario_to_issue_types(scenario_id: str) -> List[str]:
    sid = str(scenario_id or "").strip().lower()
    if sid in SCENARIO_ISSUE_TYPES:
        return list(SCENARIO_ISSUE_TYPES[sid])
    if FORM_TRACKING_SCENARIO_RE.match(sid):
        return ["Form"]
    return []


def _name_matches_patterns(name: str, patterns: List[str]) -> bool:
    lower = str(name or "").strip().lower()
    if not lower:
        return False
    return any(p in lower for p in patterns)


def metric_matches_issue_types(metric_name: str, issue_types: List[str]) -> bool:
    if not issue_types:
        return True
    for issue_type in issue_types:
        patterns = ISSUE_TYPE_METRIC_PATTERNS.get(issue_type, [])
        if patterns and _name_matches_patterns(metric_name, patterns):
            return True
        if issue_type.lower() in str(metric_name or "").lower():
            return True
    return False


def metric_matches_form_phase(metric_name: str, phase_key: str) -> bool:
    patterns = PHASE_METRIC_PATTERNS.get(phase_key, [])
    if not patterns:
        return True
    return _name_matches_patterns(metric_name, patterns)


def collect_heal_issue_types(heal_context: Dict[str, Any]) -> List[str]:
    explicit = [str(t).strip() for t in (heal_context.get("issue_types") or []) if str(t).strip()]
    derived: List[str] = []
    for scenario_id in heal_context.get("scenario_ids") or []:
        derived.extend(scenario_to_issue_types(str(scenario_id)))
    merged = list(dict.fromkeys(explicit + derived))
    return merged


def _form_phases_from_scenarios(scenario_ids: List[str]) -> Set[str]:
    phases: Set[str] = set()
    for scenario_id in scenario_ids:
        parsed = parse_form_tracking_scenario(scenario_id)
        if parsed:
            phases.add(str(parsed["phase_key"]))
    return phases


def _metric_allowed_for_heal(
    metric_name: str,
    issue_types: List[str],
    form_phases: Set[str],
) -> bool:
    if not metric_matches_issue_types(metric_name, issue_types):
        return False
    if not form_phases:
        return True
    return any(metric_matches_form_phase(metric_name, phase) for phase in form_phases)


def scope_project_data_for_heal(
    project_data: Dict[str, Any],
    heal_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return a copy of project_data containing only metrics relevant to the heal selection."""
    if not isinstance(project_data, dict):
        return {}

    heal_context = heal_context or {}
    if heal_context.get("deploy_all_goals"):
        return copy.deepcopy(project_data)

    scenario_ids = [str(s).strip() for s in (heal_context.get("scenario_ids") or []) if str(s).strip()]
    issue_types = collect_heal_issue_types(heal_context)
    if not scenario_ids and not issue_types:
        return copy.deepcopy(project_data)

    form_phases = _form_phases_from_scenarios(scenario_ids)
    scoped = copy.deepcopy(project_data)
    goals = scoped.get("goals") or []
    if not isinstance(goals, list):
        return scoped

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                metrics = kpi.get("metrics") or []
                if not isinstance(metrics, list):
                    continue
                kpi["metrics"] = [
                    m
                    for m in metrics
                    if isinstance(m, dict)
                    and _metric_allowed_for_heal(
                        str(m.get("metric_name") or ""),
                        issue_types,
                        form_phases,
                    )
                ]

    return scoped


def apply_scoped_goals_to_xdr_config(
    xdr_config: Dict[str, Any],
    scoped_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Merge scoped goals back into the xdr_config shape used by autotag_main."""
    result = copy.deepcopy(xdr_config)
    if isinstance(result.get("details"), dict):
        result["details"] = {**result["details"], **scoped_data}
    else:
        for key, value in scoped_data.items():
            result[key] = value
    return result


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

    scoped_data = scope_project_data_for_heal(project_data, heal_context)
    form_contexts: List[Dict[str, Any]] = []
    actions: List[Dict[str, Any]] = []

    for scenario_id in scenario_ids:
        parsed = parse_form_tracking_scenario(scenario_id)
        if not parsed:
            continue
        matched_metric: Optional[Dict[str, Any]] = None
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
                        metric_name = str(metric.get("metric_name") or "")
                        if not metric_matches_form_phase(metric_name, parsed["phase_key"]):
                            continue
                        matched_metric = metric
                        break
                    if matched_metric:
                        break
                if matched_metric:
                    break
            if matched_metric:
                break

        event_name = ""
        event_paths: List[str] = []
        for event in matched_metric.get("events") or [] if matched_metric else []:
            if not isinstance(event, dict):
                continue
            event_name = str(event.get("datalayer_event_name") or event.get("event_name") or "")
            paths = event.get("datalayer_path") or []
            if isinstance(paths, list):
                event_paths.extend(str(p).strip() for p in paths if str(p).strip())
            break

        dimension_paths: List[str] = []
        if matched_metric and isinstance(matched_metric, dict):
            for kpi in scoped_data.get("goals") or []:
                for category in (kpi.get("kpi_categories") or [] if isinstance(kpi, dict) else []):
                    for k in (category.get("kpis") or [] if isinstance(category, dict) else []):
                        for dim in (k.get("dimensions") or [] if isinstance(k, dict) else []):
                            for evar in (dim.get("evars") or [] if isinstance(dim, dict) else []):
                                paths = evar.get("data_layer_path") or evar.get("datalayer_path") or []
                                if isinstance(paths, list):
                                    dimension_paths.extend(str(p).strip() for p in paths if str(p).strip())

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
            trigger = "focus" if parsed["phase_key"] == "formstart" else "click"
            if parsed["phase_key"] == "formsubmit":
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

    actions.append({"type": "library_build", "environment": "staging"})

    return {
        "urls": urls,
        "scenario_ids": scenario_ids,
        "row_keys": row_keys,
        "issue_types": issue_types,
        "form_contexts": form_contexts,
        "actions": actions,
        "scoped_project_data": scoped_data,
    }
