"""Instance-agnostic Define Goals metric specs and heal row matching."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Set

from services.launch_auto_heal.core.scenario_registry import (
    _path_roots_match_interaction,
    derive_interaction_type,
    derive_metric_interaction_type,
    form_phase_trigger_types_map,
    interaction_filter_key_for_scenario,
    interaction_trigger_types_map,
    is_form_tracking_scenario_id,
    launch_infrastructure_scenario_ids,
    parse_form_tracking_scenario,
)
from services.adobe_trigger_types import (
    PAGELOAD_CANONICAL,
    canonicalize_trigger_type,
)

EVENT_NAME_KEYS = ("datalayer_event_name", "event_datalayer_event_name")

# Path-root hints for infrastructure audit scenarios (instance-agnostic).
INFRASTRUCTURE_SCENARIO_PREFERRED_PATH_ROOTS: Dict[str, Set[str]] = {
    "pagename_detection": {"page"},
    "adobe_analytics_beacons": {"page"},
    "aep_page_view": {"page"},
    "adobe_analytics_js": {"page"},
}
INFRASTRUCTURE_SCENARIO_DISFAVORED_PATH_ROOTS: Dict[str, Set[str]] = {
    "pagename_detection": {"form"},
    "rsid_detection": {"form"},
    "adobe_analytics_js": {"form"},
}

DATA_LAYER_PATH_KEYS = (
    "datalayer_path",
    "data_layer_path",
    "datalayer_paths",
    "data_layer_paths",
)


def _read_data_layer_paths(node: Any) -> List[str]:
    if not isinstance(node, dict):
        return []
    paths: List[str] = []
    for key in DATA_LAYER_PATH_KEYS:
        raw = node.get(key)
        if isinstance(raw, str):
            trimmed = raw.strip()
            if trimmed:
                paths.append(trimmed)
            continue
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, str):
                    trimmed = entry.strip()
                    if trimmed:
                        paths.append(trimmed)
    return paths


def _read_datalayer_event_name(*nodes: Any) -> str:
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for key in EVENT_NAME_KEYS:
            value = node.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _normalize_trigger_type(value: Any) -> Optional[str]:
    return canonicalize_trigger_type(value)


def _metric_events(metric: Dict[str, Any]) -> List[Dict[str, Any]]:
    events = metric.get("events") or []
    return [event for event in events if isinstance(event, dict)]


def build_metric_spec(
    metric: Dict[str, Any],
    *,
    goal_name: str = "",
    kpi_category_name: str = "",
    kpi_name: str = "",
    dimension_specs: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    metric_name = str(metric.get("metric_name") or metric.get("name") or "").strip()
    if not metric_name:
        return None

    events = _metric_events(metric)
    event_paths: List[str] = []
    trigger_types: Set[str] = set()
    for event in events:
        event_paths.extend(_read_data_layer_paths(event))
        canonical = _normalize_trigger_type(event.get("event_trigger_type"))
        if canonical:
            trigger_types.add(canonical)

    dimension_paths: List[str] = []
    if dimension_specs:
        for dimension in dimension_specs:
            dimension_paths.extend(dimension.get("datalayer_paths") or [])

    event_name = _read_datalayer_event_name(metric, *events)
    metric_id = int(metric.get("metric_id") or 0)
    selection_key = (
        f"id:{metric_id}"
        if metric_id > 0
        else f"name:{kpi_name}::{metric_name}"
    )

    return {
        "goal_name": goal_name,
        "kpi_category_name": kpi_category_name,
        "kpi_name": kpi_name,
        "metric_id": metric_id,
        "metric_name": metric_name,
        "selection_key": selection_key,
        "event_name": event_name,
        "event_paths": event_paths + dimension_paths,
        "trigger_types": trigger_types,
        "has_pageload_trigger": PAGELOAD_CANONICAL in trigger_types,
        "metric": metric,
    }


def list_metric_specs_from_goals(goals: List[Any]) -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = []
    if not isinstance(goals, list):
        return specs

    for goal in goals:
        if not isinstance(goal, dict):
            continue
        goal_name = str(goal.get("goal_name") or goal.get("name") or "")
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            kpi_category_name = str(
                category.get("kpi_category_name") or category.get("name") or ""
            )
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                dimension_specs: List[Dict[str, Any]] = []
                for dimension in kpi.get("dimensions") or []:
                    if not isinstance(dimension, dict):
                        continue
                    dim_name = str(
                        dimension.get("dimension_name") or dimension.get("name") or ""
                    ).strip()
                    paths: List[str] = []
                    for evar in dimension.get("evars") or []:
                        if isinstance(evar, dict):
                            paths.extend(_read_data_layer_paths(evar))
                    dimension_specs.append({"name": dim_name, "datalayer_paths": paths})

                for metric in kpi.get("metrics") or []:
                    if not isinstance(metric, dict):
                        continue
                    spec = build_metric_spec(
                        metric,
                        goal_name=goal_name,
                        kpi_category_name=kpi_category_name,
                        kpi_name=kpi_name,
                        dimension_specs=dimension_specs,
                    )
                    if spec:
                        specs.append(spec)
    return specs


def _metric_matches_form_phase(spec: Dict[str, Any], phase_key: str) -> bool:
    allowed = form_phase_trigger_types_map().get(phase_key)
    if not allowed:
        return True
    return bool(spec.get("trigger_types") and spec["trigger_types"].intersection(allowed))


def heal_row_matches_metric(spec: Dict[str, Any], row: Dict[str, Any]) -> bool:
    """Match audit heal rows to Define Goals metrics using scenario + trigger metadata."""
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    if not scenario_id:
        return False

    if scenario_id in launch_infrastructure_scenario_ids():
        return bool(spec.get("has_pageload_trigger"))

    if is_form_tracking_scenario_id(scenario_id):
        parsed = parse_form_tracking_scenario(scenario_id)
        if not parsed:
            return False
        return _metric_matches_form_phase(spec, str(parsed["phase_key"]))

    interaction = derive_interaction_type(row)
    metric_interaction = derive_metric_interaction_type(spec)
    if interaction != metric_interaction:
        return False

    roots = _collect_path_roots_from_spec(spec)
    if roots and _path_roots_match_interaction(roots, interaction):
        return True

    allowed_triggers = interaction_trigger_types_map().get(interaction, set())
    if not allowed_triggers:
        return False
    trigger_types = spec.get("trigger_types") or set()
    return bool(trigger_types.intersection(allowed_triggers))


def _collect_path_roots_from_spec(spec: Dict[str, Any]) -> Set[str]:
    roots: Set[str] = set()
    for path in spec.get("event_paths") or []:
        root = str(path).split(".", 1)[0].strip().lower()
        if root:
            roots.add(root)
    return roots


def _collect_metric_event_path_roots(spec: Dict[str, Any]) -> Set[str]:
    """Path roots from metric events only (exclude KPI-wide dimension paths)."""
    metric = spec.get("metric") or {}
    roots: Set[str] = set()
    for event in _metric_events(metric):
        for path in _read_data_layer_paths(event):
            root = str(path).split(".", 1)[0].strip().lower()
            if root:
                roots.add(root)
    return roots


def _expected_labels_for_heal_row(row: Dict[str, Any]) -> Set[str]:
    """Labels from interaction_filter_key / scenario registry (e.g. Click to Phone)."""
    from services.goal_generator import FILTER_KEY_LABELS

    labels: Set[str] = set()
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    if not filter_key:
        filter_key = interaction_filter_key_for_scenario(str(row.get("scenario_id") or ""))
    if filter_key:
        label = FILTER_KEY_LABELS.get(filter_key)
        if label:
            labels.add(label)
    return labels


def _heal_metric_match_score(spec: Dict[str, Any], row: Dict[str, Any]) -> Optional[int]:
    """Rank heal metric candidates; higher score wins. None means not a candidate."""
    if not heal_row_matches_metric(spec, row):
        return None

    score = 0
    row_interaction = derive_interaction_type(row)
    metric_interaction = derive_metric_interaction_type(spec)

    if str(spec.get("event_name") or "").strip():
        score += 10

    if row_interaction == metric_interaction:
        score += 100

    roots = _collect_metric_event_path_roots(spec)
    if roots and _path_roots_match_interaction(roots, row_interaction):
        score += 50

    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    expected_labels = _expected_labels_for_heal_row(row)
    kpi_name = str(spec.get("kpi_name") or "").strip()
    metric_name = str(spec.get("metric_name") or "").strip()
    if expected_labels:
        if kpi_name in expected_labels or metric_name in expected_labels:
            score += 500
        elif metric_name == "CTA Clicks" or kpi_name == "Internal Campaign Click":
            score -= 600

    if scenario_id in launch_infrastructure_scenario_ids():
        if row_interaction == metric_interaction:
            score += 200

    roots = _collect_metric_event_path_roots(spec)
    preferred = INFRASTRUCTURE_SCENARIO_PREFERRED_PATH_ROOTS.get(scenario_id)
    if preferred and roots.intersection(preferred):
        score += 300
    disfavored = INFRASTRUCTURE_SCENARIO_DISFAVORED_PATH_ROOTS.get(scenario_id)
    if disfavored and roots.intersection(disfavored) and not (preferred and roots.intersection(preferred)):
        score -= 400

    return score


def find_matching_metric_for_row(
    specs: List[Dict[str, Any]],
    row: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    ranked: List[tuple[int, int, Dict[str, Any]]] = []
    for spec in specs:
        score = _heal_metric_match_score(spec, row)
        if score is None:
            continue
        metric_id = int(spec.get("metric_id") or 0)
        ranked.append((score, metric_id, spec))

    if not ranked:
        return None

    ranked.sort(key=lambda item: (-item[0], item[1]))
    return ranked[0][2]


def collect_allowed_metric_keys(
    goals: List[Any],
    heal_rows: List[Dict[str, Any]],
    *,
    deploy_all_goals: bool = False,
) -> Set[str]:
    """Return stable keys for metrics allowed in this heal selection."""
    specs = list_metric_specs_from_goals(goals)
    if deploy_all_goals:
        return {str(spec.get("selection_key") or "") for spec in specs if spec.get("selection_key")}

    if not heal_rows:
        return set()

    allowed: Set[str] = set()
    seen_metric_names: Set[str] = set()
    for row in heal_rows:
        matched = find_matching_metric_for_row(specs, row)
        key = str((matched or {}).get("selection_key") or "")
        metric_name = str((matched or {}).get("metric_name") or "").strip().lower()
        if not key:
            continue
        if metric_name and metric_name in seen_metric_names:
            continue
        allowed.add(key)
        if metric_name:
            seen_metric_names.add(metric_name)
    return allowed


def collect_pageload_metric_selection_keys(goals: List[Any]) -> Set[str]:
    """Return selection keys for pageload metrics that can drive infrastructure heals."""
    keys: Set[str] = set()
    for spec in list_metric_specs_from_goals(goals):
        if not spec.get("has_pageload_trigger"):
            continue
        if not str(spec.get("event_name") or "").strip():
            continue
        key = str(spec.get("selection_key") or "")
        if key:
            keys.add(key)
    return keys


def collect_allowed_metric_ids(
    goals: List[Any],
    heal_rows: List[Dict[str, Any]],
    *,
    deploy_all_goals: bool = False,
) -> Set[int]:
    keys = collect_allowed_metric_keys(goals, heal_rows, deploy_all_goals=deploy_all_goals)
    ids: Set[int] = set()
    for spec in list_metric_specs_from_goals(goals):
        if str(spec.get("selection_key") or "") in keys:
            metric_id = int(spec.get("metric_id") or 0)
            if metric_id > 0:
                ids.add(metric_id)
    return ids


def prune_goals_to_metric_ids(goals: List[Any], allowed_metric_ids: Set[int]) -> List[Dict[str, Any]]:
    return prune_goals_to_selection_keys(
        goals,
        {f"id:{metric_id}" for metric_id in allowed_metric_ids if metric_id > 0},
    )


def _metric_selection_key(metric: Dict[str, Any], kpi_name: str) -> str:
    metric_id = int(metric.get("metric_id") or 0)
    metric_name = str(metric.get("metric_name") or metric.get("name") or "").strip()
    if metric_id > 0:
        return f"id:{metric_id}"
    return f"name:{kpi_name}::{metric_name}"


def _collect_paths_from_metrics(metrics: List[Dict[str, Any]]) -> Set[str]:
    paths: Set[str] = set()
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        for event in _metric_events(metric):
            for path in _read_data_layer_paths(event):
                paths.add(path)
    return paths


def _dimension_paths(dimension: Dict[str, Any]) -> Set[str]:
    paths: Set[str] = set()
    if not isinstance(dimension, dict):
        return paths
    for evar in dimension.get("evars") or []:
        if isinstance(evar, dict):
            paths.update(_read_data_layer_paths(evar))
    return paths


def prune_dimensions_for_metrics(
    kpi: Dict[str, Any],
    metrics: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Keep only dimensions whose eVar paths are referenced by the selected metrics."""
    needed_paths = _collect_paths_from_metrics(metrics)
    dimensions = [d for d in (kpi.get("dimensions") or []) if isinstance(d, dict)]
    if not needed_paths:
        return dimensions

    pruned: List[Dict[str, Any]] = []
    for dimension in dimensions:
        if _dimension_paths(dimension).intersection(needed_paths):
            pruned.append(dimension)
    return pruned


def prune_goals_to_selection_keys(
    goals: List[Any],
    allowed_keys: Set[str],
) -> List[Dict[str, Any]]:
    if not allowed_keys:
        return []

    pruned_goals: List[Dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        kpi_categories: List[Dict[str, Any]] = []
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            kpis: List[Dict[str, Any]] = []
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                kpi_name = str(kpi.get("kpi_name") or kpi.get("name") or "")
                metrics = [
                    metric
                    for metric in (kpi.get("metrics") or [])
                    if isinstance(metric, dict)
                    and _metric_selection_key(metric, kpi_name) in allowed_keys
                ]
                if not metrics:
                    continue
                pruned_dimensions = prune_dimensions_for_metrics(kpi, metrics)
                kpis.append({**kpi, "metrics": metrics, "dimensions": pruned_dimensions})
            if not kpis:
                continue
            kpi_categories.append({**category, "kpis": kpis})
        if not kpi_categories:
            continue
        pruned_goals.append({**goal, "kpi_categories": kpi_categories})
    return pruned_goals


def count_metrics_in_goals(goals: List[Any]) -> int:
    count = 0
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                count += len([m for m in (kpi.get("metrics") or []) if isinstance(m, dict)])
    return count


def count_deployable_rules(goals: List[Any]) -> int:
    """Count Launch rules that extract_rules would create (one per metric event)."""
    count = 0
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
                    count += len(_metric_events(metric))
    return count


def count_heal_ready_rules(goals: List[Any]) -> int:
    """Count rules that have an explicit datalayer_event_name (required to fire)."""
    count = 0
    for spec in list_metric_specs_from_goals(goals if isinstance(goals, list) else []):
        if not str(spec.get("event_name") or "").strip():
            continue
        metric = spec.get("metric") or {}
        count += len(_metric_events(metric))
    return count


def _metric_interaction_filter_key(metric: Dict[str, Any]) -> str:
    meta = metric.get("metadata") if isinstance(metric.get("metadata"), dict) else {}
    return str(meta.get("interaction_filter_key") or "").strip().lower()


def _metric_contract_dedupe_key(metric: Dict[str, Any]) -> tuple[str, str]:
    event_name = _read_datalayer_event_name(metric, *_metric_events(metric)).lower()
    return _metric_interaction_filter_key(metric), event_name


def collapse_metric_to_primary_event(metric: Dict[str, Any]) -> Dict[str, Any]:
    """Keep a single deployable event per metric (heal creates one Launch rule per metric)."""
    events = _metric_events(metric)
    if len(events) <= 1:
        return metric

    result = copy.deepcopy(metric)
    preferred_name = _read_datalayer_event_name(metric, *events)
    chosen = next(
        (
            event
            for event in events
            if str(event.get("datalayer_event_name") or "").strip() == preferred_name
        ),
        events[0],
    )
    result["events"] = [copy.deepcopy(chosen)]
    return result


def dedupe_metrics_by_contract_key(metrics: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Collapse duplicate metrics that share interaction_filter_key + datalayer event."""
    deduped: List[Dict[str, Any]] = []
    seen: Set[tuple[str, str]] = set()
    for metric in metrics:
        if not isinstance(metric, dict):
            continue
        key = _metric_contract_dedupe_key(metric)
        if key != ("", "") and key in seen:
            continue
        if key != ("", ""):
            seen.add(key)
        deduped.append(metric)
    return deduped


def collapse_goals_for_heal_deploy(
    goals: List[Any],
    *,
    deploy_all_goals: bool = False,
) -> List[Dict[str, Any]]:
    """
    One Launch rule per heal metric: collapse multi-event metrics and dedupe
    metrics that share the same contract key (e.g. duplicate Click to Phone rows).
    """
    if deploy_all_goals or not isinstance(goals, list):
        return goals if isinstance(goals, list) else []

    collapsed_goals: List[Dict[str, Any]] = []
    for goal in goals:
        if not isinstance(goal, dict):
            continue
        kpi_categories: List[Dict[str, Any]] = []
        for category in goal.get("kpi_categories") or []:
            if not isinstance(category, dict):
                continue
            kpis: List[Dict[str, Any]] = []
            for kpi in category.get("kpis") or []:
                if not isinstance(kpi, dict):
                    continue
                raw_metrics = [
                    metric
                    for metric in (kpi.get("metrics") or [])
                    if isinstance(metric, dict)
                ]
                metrics = dedupe_metrics_by_contract_key(
                    [collapse_metric_to_primary_event(metric) for metric in raw_metrics]
                )
                if not metrics:
                    continue
                kpis.append({**kpi, "metrics": metrics})
            if not kpis:
                continue
            kpi_categories.append({**category, "kpis": kpis})
        if not kpi_categories:
            continue
        collapsed_goals.append({**goal, "kpi_categories": kpi_categories})
    return collapsed_goals
